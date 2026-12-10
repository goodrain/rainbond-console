"""Own and reap the web/VM worker processes; no shell or process-name kills."""
import os
import signal
import subprocess
import sys
import time
import uuid

from console.services.vm_job_activation import VMJobActivation


def _adopt_orphaned_descendants():
    # Non-PID1 Linux supervisors must adopt grandchildren before their leaders
    # exit, otherwise container PID1 may retain zombies outside our waitpid scope.
    if not sys.platform.startswith('linux') or os.getpid() == 1:
        return None
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    original = ctypes.c_int()
    if libc.prctl(37, ctypes.byref(original), 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'cannot inspect child subreaper')
    if original.value:
        return None
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'cannot enable child subreaper')
    return lambda: libc.prctl(36, 0, 0, 0, 0)


def supervise(web_command, worker_command, grace=20, worker_enabled=None):
    children = []
    stopping = [None]
    previous = {}
    restore_adoption = None

    def requested(signum, _frame):
        if stopping[0] is None:
            stopping[0] = signum

    def send(signum, owned):
        for child in owned:
            # start_new_session pins our group ID to this PID. The group can
            # outlive its leader; poll() is not proof that its descendants died.
            try:
                os.killpg(child.pid, signum)
            except ProcessLookupError:
                pass
            except PermissionError:
                # Some hosts report EPERM while a terminating group is being
                # reaped. This never proves absence; the bounded group check
                # below must still observe cleanup before reporting success.
                pass

    def owned_groups_exist(owned):
        for child in owned:
            child.poll()
        for child in owned:
            try:
                os.killpg(child.pid, 0)
                return True
            except ProcessLookupError:
                pass
            except PermissionError:
                return True
        return False

    def wait_direct_children(owned):
        deadline = time.monotonic() + max(.5, min(grace, 2))
        for child in owned:
            try:
                child.wait(timeout=max(.01, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                print('vm_supervisor_owned_child_cleanup_pending', file=sys.stderr)
                return False
        return True

    def reap_owned_descendants(owned):
        # When this process is PID1 (or a subreaper), orphaned descendants are
        # ours to reap. Negative PGID restricts waitpid to our two owned groups.
        deadline = time.monotonic() + max(.5, min(grace, 2))
        while True:
            for child in owned:
                try:
                    while os.waitpid(-child.pid, os.WNOHANG)[0] > 0:
                        pass
                except ChildProcessError:
                    pass
            if not owned_groups_exist(owned):
                return True
            if time.monotonic() >= deadline:
                print('vm_supervisor_owned_group_cleanup_pending', file=sys.stderr)
                return False
            time.sleep(.01)

    def shutdown(owned, signum=signal.SIGTERM):
        send(signum, owned)
        deadline = time.monotonic() + max(0, grace)
        while owned_groups_exist(owned) and time.monotonic() < deadline:
            time.sleep(.02)
        send(signal.SIGKILL, owned)
        waited = wait_direct_children(owned)
        reaped = reap_owned_descendants(owned)
        return waited and reaped

    try:
        restore_adoption = _adopt_orphaned_descendants()
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous[signum] = signal.signal(signum, requested)
        environment = dict(os.environ, VM_JOB_INSTANCE_ID=uuid.uuid4().hex)
        children.append(subprocess.Popen(web_command, env=environment, start_new_session=True))
        next_worker_start = time.monotonic()
        unexpected = False
        while stopping[0] is None:
            if children[0].poll() is not None:
                unexpected = True
                break
            enabled = worker_enabled is None or worker_enabled()
            if (len(children) > 1 and (children[1].poll() is not None or not enabled)
                    and time.monotonic() >= next_worker_start):
                print('vm_supervisor_worker_exited' if enabled else 'vm_supervisor_worker_disabled', file=sys.stderr)
                # Never start another worker until the previous process group
                # has been reaped, including descendants of an exited leader.
                if shutdown([children[1]]):
                    children.pop()
                next_worker_start = time.monotonic() + 1
            if enabled and len(children) == 1 and stopping[0] is None and time.monotonic() >= next_worker_start:
                try:
                    children.append(subprocess.Popen(worker_command, env=environment, start_new_session=True))
                except OSError:
                    print('vm_supervisor_worker_start_failed', file=sys.stderr)
                next_worker_start = time.monotonic() + 1
            time.sleep(.05)
        if not shutdown(children, stopping[0] or signal.SIGTERM):
            return 1
        return 1 if unexpected else 128 + (stopping[0] or signal.SIGTERM)
    except OSError:
        print('vm_supervisor_child_start_failed', file=sys.stderr)
        shutdown(children)
        return 1
    finally:
        if restore_adoption:
            restore_adoption()
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def main():
    web = sys.argv[1:]
    if web[:1] == ['--']:
        web = web[1:]
    if not web:
        return 2
    worker = [sys.executable, 'manage.py', 'run_vm_restore_jobs']
    return supervise(web, worker, worker_enabled=VMJobActivation())


if __name__ == '__main__':
    sys.exit(main())

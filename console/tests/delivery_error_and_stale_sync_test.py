import importlib.util
import os
import sys
import time
import types
from contextlib import nullcontext
from datetime import datetime, timedelta
from unittest import TestCase
from unittest import mock


def _load_delivery_service_class():
    """Load DeliveryService in isolation without requiring full Django DB setup."""
    saved = {}
    fake_modules = {}

    def _register(name, mod):
        saved[name] = sys.modules.get(name)
        sys.modules[name] = mod
        fake_modules[name] = mod

    django_mod = types.ModuleType("django")
    django_db = types.ModuleType("django.db")
    django_db.transaction = types.SimpleNamespace(atomic=lambda: nullcontext())
    django_db_models = types.ModuleType("django.db.models")
    django_db_models.Q = lambda *args, **kwargs: (args, kwargs)
    django_utils = types.ModuleType("django.utils")
    django_utils.timezone = types.SimpleNamespace(now=datetime.now)

    repo_mod = types.ModuleType("console.repositories.delivery_template_repo")

    class _FakeRepo:
        def __init__(self, models=None):
            self.models = models

    repo_mod.DeliveryRepository = _FakeRepo

    manifest_mod = types.ModuleType("console.services.delivery_manifest")

    class DeliveryError(Exception):
        def __init__(self, message, status=400):
            super().__init__(message)
            self.message = message
            self.status = status

    manifest_mod.DeliveryError = DeliveryError
    for attr in ("baseline", "compare", "digest", "prepare", "public_manifest",
                 "freeze_manifest", "template_metadata", "retain_artifacts"):
        setattr(manifest_mod, attr, lambda *args, **kwargs: {})

    _register("django", django_mod)
    _register("django.db", django_db)
    _register("django.db.models", django_db_models)
    _register("django.utils", django_utils)
    _register("console.repositories.delivery_template_repo", repo_mod)
    _register("console.services.delivery_manifest", manifest_mod)

    try:
        spec = importlib.util.spec_from_file_location(
            "_isolated_delivery_templates",
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "delivery_templates.py")),
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.DeliveryService, DeliveryError
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


class _FakeQuerySet:
    def __init__(self, items):
        self._items = list(items)

    def filter(self, **kwargs):
        matched = [
            item for item in self._items
            if all(getattr(item, k, None) == v for k, v in kwargs.items() if hasattr(item, k))
        ]
        return _FakeQuerySet(matched)

    def exists(self):
        return bool(self._items)

    def first(self):
        return self._items[0] if self._items else None

    def get(self, **kwargs):
        return self._items[0]

    def select_for_update(self):
        return self

    def select_related(self, *args):
        return self

    def order_by(self, *args):
        return self._items

    def values_list(self, field, flat=False):
        return [getattr(item, field) for item in self._items]

    def update(self, **kwargs):
        self.updated = kwargs
        return len(self._items)


class _FakeTaskItem:
    def __init__(self, key, status="queued", result=None, remote_id="", event_id=""):
        self.key = key
        self.status = status
        self.result = result or {}
        self.remote_id = remote_id
        self.event_id = event_id
        self.error = ""
        self.saved = False

    def save(self, *args, **kwargs):
        self.saved = True


class _FakeTask:
    def __init__(self, kind, status="queued", items=None, created_at=None):
        self.id = "task-1"
        self.kind = kind
        self.status = status
        self.version_id = None
        self.payload = {}
        self.result = {}
        self.error = ""
        self.created_at = created_at or datetime.now()
        self.items = _FakeQuerySet(items or [])
        self.saved = False

    def save(self, *args, **kwargs):
        self.saved = True


class DeliveryErrorAndStaleSyncTests(TestCase):
    def setUp(self):
        self.DeliveryService, self.DeliveryError = _load_delivery_service_class()

    def _models_for(self, task, listing_qs=None):
        task_qs = _FakeQuerySet([task])
        return types.SimpleNamespace(
            DeliveryTask=types.SimpleNamespace(objects=task_qs),
            DeliveryTemplateVersion=types.SimpleNamespace(objects=_FakeQuerySet([])),
            DeliveryTaskItem=types.SimpleNamespace(objects=task.items),
            DeliveryListingRequest=types.SimpleNamespace(objects=listing_qs or _FakeQuerySet([])),
        )

    def test_advance_surfaces_service_handle_exception_msg_show(self):
        class FakeServiceHandleException(Exception):
            def __init__(self, msg_show, status_code=400):
                super().__init__(msg_show)
                self.msg_show = msg_show
                self.status_code = status_code

        task = _FakeTask("delivery", status="queued")
        gateway = mock.Mock()
        gateway.install.side_effect = FakeServiceHandleException("应用名称已存在", status_code=400)
        service = self.DeliveryService(models=self._models_for(task), gateway=gateway)

        service.advance(task.id)

        self.assertEqual(task.status, "failed")
        self.assertEqual(task.error, "应用名称已存在")

    def test_advance_hides_raw_unstructured_exception(self):
        task = _FakeTask("delivery", status="queued")
        gateway = mock.Mock()
        gateway.install.side_effect = RuntimeError("https://user:secret@registry.local/v2/ failed")
        service = self.DeliveryService(models=self._models_for(task), gateway=gateway)

        service.advance(task.id)

        self.assertEqual(task.status, "failed")
        self.assertEqual(task.error, "任务执行失败，请检查组件事件或重试任务")

    def test_advance_sync_marks_stale_empty_status_item_failed(self):
        stale_item = _FakeTaskItem(
            key="svc-1",
            status="syncing",
            remote_id="share-1",
            result={"share_id": "share-1", "dispatched_at": int(time.time()) - 3600},
        )
        ok_item = _FakeTaskItem(key="svc-2", status="success")
        task = _FakeTask("catalog_publish", status="running", items=[stale_item, ok_item])
        listing_rec = types.SimpleNamespace(publication_task=task, publication_status="publishing")
        listing_qs = _FakeQuerySet([listing_rec])
        updated_calls = []

        orig_filter = listing_qs.filter

        def _tracking_filter(**kwargs):
            sub = orig_filter(**kwargs)
            orig_update = sub.update

            def _track_update(**ukwargs):
                updated_calls.append(ukwargs)
                return orig_update(**ukwargs)

            sub.update = _track_update
            return sub

        listing_qs.filter = _tracking_filter
        gateway = mock.Mock()
        gateway.prepare_catalog.return_value = None
        gateway.status.return_value = {"share_id": "share-1"}
        service = self.DeliveryService(models=self._models_for(task, listing_qs), gateway=gateway)

        service.advance(task.id)

        self.assertEqual(stale_item.status, "failed")
        self.assertIn("超时", stale_item.error)
        self.assertEqual(task.status, "failed")
        self.assertEqual(updated_calls, [{"publication_status": "failed"}])

    def test_advance_sync_keeps_recent_empty_status_item_syncing(self):
        fresh_item = _FakeTaskItem(
            key="svc-1",
            status="syncing",
            remote_id="share-1",
            result={"share_id": "share-1", "dispatched_at": int(time.time()) - 30},
        )
        task = _FakeTask("catalog_publish", status="running", items=[fresh_item])
        gateway = mock.Mock()
        gateway.prepare_catalog.return_value = None
        gateway.status.return_value = {"share_id": "share-1"}
        service = self.DeliveryService(models=self._models_for(task), gateway=gateway)

        service.advance(task.id)

        self.assertEqual(fresh_item.status, "syncing")
        self.assertEqual(task.status, "running")

    def test_advance_sync_uses_task_created_at_for_legacy_items_without_dispatched_at(self):
        legacy_item = _FakeTaskItem(
            key="svc-legacy",
            status="syncing",
            remote_id="share-legacy",
            result={"share_id": "share-legacy"},
        )
        task = _FakeTask(
            "catalog_publish",
            status="running",
            items=[legacy_item],
            created_at=datetime.now() - timedelta(hours=2),
        )
        gateway = mock.Mock()
        gateway.prepare_catalog.return_value = None
        gateway.status.return_value = {"share_id": "share-legacy"}
        service = self.DeliveryService(models=self._models_for(task), gateway=gateway)

        service.advance(task.id)

        self.assertEqual(legacy_item.status, "failed")
        self.assertEqual(task.status, "failed")

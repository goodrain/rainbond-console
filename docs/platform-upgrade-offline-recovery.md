# Rainbond 平台升级失败离线恢复手册（控制台 / API 不可用时）

当 `rbd-app-ui`（控制台）或 `rbd-api` 在线升级后启动失败、网页无法打开时，不依赖 Web 页面，直接通过集群 `kubectl` 和持久化卷上的升级前记录执行恢复。

## 1. 先取出现场记录（只读）

升级前 Console 会在数据目录备份路径（默认 `/app/data/backups/`，位于 `rbd-app-ui-data` PVC）写入两类文件：

- `platform-upgrade-record-*.json` / `platform-upgrade-pre-*.json`：首次修改镜像前固定下来的各集群原镜像，重试不会被覆盖。
- `db.sqlite3.backup-state.json` 与 `db.sqlite3.baseline-pre-*.sqlite3`：单机 SQLite 首次迁移前的干净基线快照（带 `integrity_check` 和 SHA-256 校验，CrashLoopBackOff 重启不会被轮换覆盖）。

如果 `rbd-app-ui` Pod 还能 `exec`，可直接只读检查：

```bash
kubectl -n rbd-system exec deploy/rbd-app-ui -- \
  python scripts/recover_platform_upgrade.py inspect
```

如果 `rbd-app-ui` 已经 `CrashLoopBackOff` 无法 `exec`，先拉起一个挂载同一 PVC 的临时只读维护 Pod，或将 `/app/data/backups/` 拷到运维机：

```bash
kubectl -n rbd-system run rbd-recovery --rm -it --restart=Never \
  --image=<旧版本 rbd-app-ui 镜像> \
  --overrides='{
    "spec": {
      "containers": [{
        "name": "rbd-recovery",
        "image": "<旧版本 rbd-app-ui 镜像>",
        "command": ["bash"],
        "volumeMounts": [{"name": "data", "mountPath": "/app/data"}]
      }],
      "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": "rbd-app-ui-data"}}]
    }
  }'
```

在维护 Pod 内执行只读检查：

```bash
python scripts/recover_platform_upgrade.py inspect
```

## 2. 判断恢复路径

1. **库结构向后兼容（未发生破坏性表变更）**：优先只回退组件镜像，保留升级后产生的数据。
2. **迁移已破坏兼容（旧镜像连当前库报错或迁移中途失败）**：先停写、保留故障现场库副本，再还原 SQLite 基线并回退镜像。

> 注意：执行 SQLite 数据库还原时，`recover_platform_upgrade.py restore-sqlite` 会先将当前故障库（含 `-wal`/`-shm` 与升级后可能产生的新增写入）完整归档到 `/app/data/backups/forensic/db.sqlite3.failed-<时间戳>.sqlite3`，再原子替换为升级前基线快照。升级后新增的数据留在 `forensic/` 归档中，不会自动合并回旧库，需事后按需人工核对补录。

## 3. 路径 A：仅回退组件镜像（库结构兼容时）

先预览将要执行的 `kubectl patch` 计划（绝不触碰 `rbd-mq`）：

```bash
python scripts/recover_platform_upgrade.py rollback-k8s \
  --namespace rbd-system \
  --region <集群名> \
  --record /path/to/platform-upgrade-record-<eid>.json
```

核对无误后加 `--apply` 执行：

```bash
python scripts/recover_platform_upgrade.py rollback-k8s \
  --namespace rbd-system \
  --region <集群名> \
  --record /path/to/platform-upgrade-record-<eid>.json \
  --apply
```

## 4. 路径 B：停写 + 还原单机 SQLite 基线 + 回退镜像

1. 停止控制台写入：

```bash
kubectl -n rbd-system scale deployment/rbd-app-ui --replicas=0
kubectl -n rbd-system wait --for=delete pod -l name=rbd-app-ui --timeout=120s
```

2. 用挂载 `rbd-app-ui-data` PVC 的临时维护 Pod 执行基线校验与原子还原（先 `--dry-run`，再正式执行）：

```bash
python scripts/recover_platform_upgrade.py restore-sqlite --dry-run
python scripts/recover_platform_upgrade.py restore-sqlite --writers-stopped
```

3. 回退 `RbdComponent` 镜像并恢复 `rbd-app-ui` 副本：

```bash
python scripts/recover_platform_upgrade.py rollback-k8s \
  --namespace rbd-system \
  --region <集群名> \
  --record /path/to/platform-upgrade-record-<eid>.json \
  --apply
kubectl -n rbd-system scale deployment/rbd-app-ui --replicas=1
kubectl -n rbd-system rollout status deployment/rbd-app-ui --timeout=300s
```

4. 验收：登录控制台核对版本号、原有团队/应用/组件状态、数据库读写与业务域名访问；确认恢复稳定后再决定是否清理 `/app/data/backups/forensic/` 现场归档。

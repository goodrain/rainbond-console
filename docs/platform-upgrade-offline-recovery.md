# Rainbond 平台升级自动处理边界与离线恢复手册

平台升级失败绝不应把手工运维甩给普通用户。下面是按风险分层的**在线自动处理边界**与**无需登录控制台的集群侧恢复路径**：

## 0. 在线自动处理边界与责任分工

| 故障层级 | 常见场景 | 执行方 | 系统/流程动作 | 验收方式 |
|---|---|---|---|---|
| **L1：短暂故障（全自动）** | `rbd-app-ui` 自身滚动重启、网络抖动、提交后立即切页/刷新、版本源临时离线、提交中 Console 重启导致回执丢失 | **平台全自动**（普通用户零操作） | UI 自动重连；服务端保留升级记录，重启后自动只读核实集群真实状态（区分已应用/部分应用/未应用，绝不无限轮询或盲目重发）；全部就绪后自动清记录并刷新版本 | 页面自动恢复进度直至“升级成功”，版本号同步刷新，不产生重复升级 |
| **L2：前置可预见问题（自动拦截）** | 节点 NotReady / `DiskPressure`、单机 SQLite 磁盘空间不足、试图在线替换 `rbd-mq`、多集群中任一集群预检不通过、升级前记录持久化失败 | **平台自动拦截**（集群零变更） | 在修改任何集群镜像前统一在只读规划阶段返回明确中文原因并中止，A/B 集群均保持原样 | 确认所有集群镜像与 Pod 均未发生变更，按提示处理后重新点击升级 |
| **L3：在线局部失败（受控恢复）** | 多集群中 A 成功而 B 拉镜像失败/网络超时，且控制台仍可访问 | **平台管理员（通过受控接口）** | 优先使用 `retry_failed_only=true` **只重试失败集群 B（绝不重启 A）**；若确认 `rbd-app-ui` 未变更且库未迁移（`recovery_policy.image_only_rollback_safe == true`），可安全仅回退镜像 | 仅 B 集群补齐到目标版本或安全退回原镜像，A 集群与业务不受影响 |
| **L4：控制台或 API 不可用（最后救援）** | `rbd-app-ui` 迁移失败 CrashLoopBackOff，或 `rbd-api` 启动失败导致无法登录 Web 控制台 | **集群运维**（通过 `kubectl` 执行本手册脚本） | 不依赖 Console 登录，直接从持久化卷读取不可变升级前记录与 SQLite 基线快照；**库兼容时仅退镜像**；**库不兼容时先停写、归档当前故障库至 `forensic/`（保留升级后新增数据线索）、校验 SHA-256 后原子恢复基线、回退 `RbdComponent`（绝不碰 `rbd-mq`）** | 登录控制台核对版本、团队/应用/组件状态、数据库读写、业务域名访问；`forensic/` 中保留升级后数据以便人工核对 |

> **禁止盲目自动覆盖数据库原则**：一旦新版 `rbd-app-ui` 已经完成迁移并可能产生新写入，任何自动逻辑都不得未经运维确认直接覆盖数据库；只有能证明库未变更/兼容的场景才允许安全回退镜像。

---

## 1. 先取出现场记录（只读）

升级前 Console 会在数据目录备份路径（默认 `/app/data/backups/`，位于 `rbd-app-ui-data` PVC）写入两类文件：

- `platform-upgrade-record-*.json` / `platform-upgrade-pre-*.json`：首次修改镜像前固定下来的各集群原镜像，重试不会被覆盖。
- `db.sqlite3.backup-state.json` 与 `db.sqlite3.baseline-pre-*.sqlite3`：单机 SQLite 首次迁移前的干净基线快照（带 `integrity_check` 和 SHA-256 校验，CrashLoopBackOff 重启不会被轮换覆盖）。

如果 `rbd-app-ui` Pod 还能 `exec`，可直接只读检查：

```bash
kubectl -n rbd-system exec deploy/rbd-app-ui -- \
  python scripts/recover_platform_upgrade.py inspect
```

如果 `rbd-app-ui` 已经 `CrashLoopBackOff` 无法 `exec`，先拉起一个挂载同一 PVC（注意必须对齐 Operator 的 `subPath`：`data` -> `/app/data`、`console/migrations` -> `/app/ui/console/migrations`、`www/migrations` -> `/app/ui/www/migrations`）的维护 Pod。

> 注意：**旧版镜像中不包含新版 `scripts/recover_platform_upgrade.py` 脚本**。拉起维护 Pod 时应优先使用已包含该脚本的候选镜像（或通过只读 ConfigMap / 运维机 `kubectl cp` 注入该零依赖单文件脚本），严禁直接假设旧版镜像内已有该脚本。

```bash
kubectl -n rbd-system run rbd-recovery --rm -it --restart=Never \
  --image=<含 recover_platform_upgrade.py 的候选 rbd-app-ui 镜像> \
  --overrides='{
    "spec": {
      "containers": [{
        "name": "rbd-recovery",
        "image": "<含 recover_platform_upgrade.py 的候选 rbd-app-ui 镜像>",
        "command": ["bash"],
        "volumeMounts": [
          {"name": "data", "mountPath": "/app/data", "subPath": "data"},
          {"name": "data", "mountPath": "/app/ui/console/migrations", "subPath": "console/migrations"},
          {"name": "data", "mountPath": "/app/ui/www/migrations", "subPath": "www/migrations"}
        ]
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

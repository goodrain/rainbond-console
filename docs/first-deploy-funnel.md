# 首次部署引导漏斗数据口径

本文说明如何将 PostHog 中的首次部署引导事件与 `log.rainbond.com` 的企业记录关联，并提供可复用的首次部署漏斗查询。

## 适用范围

`first_app_deploy_success` 和 `first_app_deploy_failed` 从 `v6.13.0` 起才会产生数据。分析 2026-11-25 发布的 `v6.12.0-release` 或更早版本时，这两个事件为零属于预期现象，不能据此判断部署链路缺失。

引导事件由前端产生，部署结果由 Console 后端产生。事件上报受外部遥测开关控制；关闭遥测的测试或 CI 环境不会向 PostHog 发送事件。

## 关联键

| 位置 | 字段或键 | 口径 |
| --- | --- | --- |
| PostHog 事件属性 | `instance_id` | 安装实例的匿名稳定 ID。用于按实例分析漏斗。 |
| PostHog 事件属性 | `enterprise_id_hash` | `md5(eid)` 的 32 位小写十六进制值。`eid` 不会上报。 |
| PostHog enterprise 分组 | `enterprise_<md5(eid)>` | enterprise group 的 group key。前缀仅用于区分分组类型；去掉 `enterprise_` 后的部分等于 `enterprise_id_hash`。RAIN-146 的企业安装和部署标记也写入此分组。 |
| `log.rainbond.com` | `eid` | 原始企业 ID，仅在日志系统的受控查询中使用。 |

关联步骤：在受控环境取得 `log.rainbond.com` 的 `eid` 后，按 UTF-8 字节计算 `MD5(eid)`，将结果与 PostHog 的 `enterprise_id_hash` 比较；如使用 enterprise 分组，则比较 `enterprise_` 加该 MD5 值。不要将原始 `eid`、主机名、IP、联系方式或其他可识别信息写入 PostHog 查询结果、导出文件或工单。

示例（仅在受控终端本地计算）：

```bash
printf %s "$EID" | md5sum | awk '{print $1}'
```

前端在登录并获得企业信息后，会把 `enterprise_id_hash` 注册为公共事件属性。因此全新安装中页面早于企业创建加载时，登录后的引导事件也应携带该字段。后端事件同时会在可取得企业 ID 时附带该字段。

## 事件定义

| 事件 | 产生端 | 关键属性 | 去重与含义 |
| --- | --- | --- | --- |
| `first_deploy_guide_viewed` | 前端 | `instance_id`、`enterprise_id_hash` | 用户看到首次部署引导卡片。 |
| `first_deploy_guide_clicked` | 前端 | `instance_id`、`enterprise_id_hash` | 用户点击引导卡片；可按卡片属性细分。 |
| `first_app_deploy_success` | Console 后端 | `attempt_id`、`deploy_type`、`language`、`attempt_id_source` | 首次应用部署运行成功；实例已有首次成功记录时不再上报。 |
| `first_app_deploy_failed` | Console 后端 | `attempt_id`、`deploy_type`、`failure_stage`、`failure_category`、`language`、`attempt_id_source` | 首次成功前的部署失败。每个 `attempt_id` 最多上报一次，首次成功后不再上报。 |

`deploy_type` 的规范值包括 `source_code`、`app_market`、`image`、`database`、`virtual_machine`、`k8s_resource`、`yaml`、`helm`、`docker_compose` 和 `other`。失败事件的 `failure_stage` 为 `preflight`、`source_check`、`build`、`runtime` 或 `unknown`；`failure_category` 为受控错误分类，不包含原始报错、仓库地址、镜像地址或其他敏感内容。

## 标准 HogQL 查询

在 PostHog 的 HogQL 页面设置查询时间范围后，优先使用 RAIN-146 写入 enterprise 分组的 `is_sandbox` 和 `is_internal` 标记。该标记来自 `install_started`、`install_finished` 和 `first_deploy_finished`；它们尚未可用的企业才退回到哈希清单。

维护两份受控排除清单：

- `excluded_enterprise_hashes`：内部企业的 `md5(eid)`，只保存哈希值。
- `excluded_instance_ids`：没有 RAIN-146 标记时，沙箱和自有环境的 `instance_id`。本遥测不发送主机名，因此用实例 ID 排除自有 host，不能以原始 host 作为查询或导出字段。

以下查询返回每个实例在选定时间范围内的首次引导和部署结果时间，并汇总漏斗人数。它按 `instance_id` 聚合，避免旧版前端事件缺少 `enterprise_id_hash` 时把同一实例拆分为多行；企业哈希通过非空事件属性回填。将示例数组替换为受控维护的值。

```sql
WITH
    ['internal-enterprise-md5'] AS excluded_enterprise_hashes,
    ['sandbox-or-company-instance-id'] AS excluded_instance_ids,
    enterprise_markers AS (
        SELECT
            JSONExtractString(properties, '$group_0') AS enterprise_group_key,
            max(JSONExtractBool(properties, 'is_sandbox')) AS is_sandbox,
            max(JSONExtractBool(properties, 'is_internal')) AS is_internal
        FROM events
        WHERE event IN ('install_started', 'install_finished', 'first_deploy_finished')
          AND JSONExtractString(properties, '$group_0') LIKE 'enterprise_%'
        GROUP BY enterprise_group_key
    ),
    funnel_events AS (
        SELECT
            timestamp,
            event,
            JSONExtractString(properties, 'instance_id') AS instance_id,
            JSONExtractString(properties, 'enterprise_id_hash') AS enterprise_id_hash,
            JSONExtractString(properties, 'deploy_type') AS deploy_type,
            JSONExtractString(properties, 'failure_stage') AS failure_stage,
            JSONExtractString(properties, 'failure_category') AS failure_category
        FROM events
        WHERE event IN (
            'first_deploy_guide_viewed',
            'first_deploy_guide_clicked',
            'first_app_deploy_success',
            'first_app_deploy_failed'
        )
          AND JSONExtractString(properties, 'rainbond_version') NOT LIKE '%-dev%'
    ),
    per_instance AS (
        SELECT
            instance_id,
            anyIf(enterprise_id_hash, enterprise_id_hash != '') AS enterprise_id_hash,
            minIfOrNull(timestamp, event = 'first_deploy_guide_viewed') AS viewed_at,
            minIfOrNull(timestamp, event = 'first_deploy_guide_clicked') AS clicked_at,
            minIfOrNull(timestamp, event = 'first_app_deploy_success') AS success_at,
            minIfOrNull(timestamp, event = 'first_app_deploy_failed') AS failed_at,
            anyIf(deploy_type, event IN ('first_app_deploy_success', 'first_app_deploy_failed')) AS deploy_type,
            anyIf(failure_stage, event = 'first_app_deploy_failed') AS failure_stage,
            anyIf(failure_category, event = 'first_app_deploy_failed') AS failure_category
        FROM funnel_events
        WHERE instance_id != ''
        GROUP BY instance_id
    )
SELECT
    countIf(viewed_at IS NOT NULL) AS guide_viewed_instances,
    countIf(
        viewed_at IS NOT NULL
        AND clicked_at IS NOT NULL
        AND clicked_at >= viewed_at
    ) AS guide_clicked_instances,
    countIf(
        viewed_at IS NOT NULL
        AND clicked_at IS NOT NULL
        AND success_at IS NOT NULL
        AND clicked_at >= viewed_at
        AND success_at >= clicked_at
    ) AS first_deploy_success_instances,
    countIf(
        viewed_at IS NOT NULL
        AND clicked_at IS NOT NULL
        AND failed_at IS NOT NULL
        AND clicked_at >= viewed_at
        AND failed_at >= clicked_at
    ) AS first_deploy_failed_instances
FROM per_instance AS funnel
LEFT JOIN enterprise_markers AS marker
    ON marker.enterprise_group_key = concat('enterprise_', funnel.enterprise_id_hash)
WHERE funnel.instance_id NOT IN excluded_instance_ids
  AND (
      marker.enterprise_group_key = ''
      AND funnel.enterprise_id_hash NOT IN excluded_enterprise_hashes
      OR marker.enterprise_group_key != ''
      AND NOT marker.is_sandbox
      AND NOT marker.is_internal
  )
```

若要查看失败归因，将最后一个 `SELECT` 替换为下列查询；它只统计点击引导之后的失败：

```sql
SELECT
    deploy_type,
    failure_stage,
    failure_category,
    count() AS failed_instances
FROM per_instance
AS funnel
LEFT JOIN enterprise_markers AS marker
    ON marker.enterprise_group_key = concat('enterprise_', funnel.enterprise_id_hash)
WHERE funnel.instance_id NOT IN excluded_instance_ids
  AND (
      marker.enterprise_group_key = ''
      AND funnel.enterprise_id_hash NOT IN excluded_enterprise_hashes
      OR marker.enterprise_group_key != ''
      AND NOT marker.is_sandbox
      AND NOT marker.is_internal
  )
  AND viewed_at IS NOT NULL
  AND clicked_at IS NOT NULL
  AND failed_at IS NOT NULL
  AND clicked_at >= viewed_at
  AND failed_at >= clicked_at
GROUP BY deploy_type, failure_stage, failure_category
ORDER BY failed_instances DESC
```

## 排除规则与检查

标准漏斗必须排除：`rainbond_version` 含 `-dev` 的版本，以及由 RAIN-146 企业分组标记为 `is_sandbox` 或 `is_internal` 的实例。RAIN-146 标记尚不可用时，退回到内部 `eid` 哈希清单和沙箱/自有 host 的匿名 `instance_id` 清单。排除清单由有权限访问原始标识的维护者生成；分析者只使用哈希或匿名实例 ID。

查询前检查四类事件的 `instance_id` 和 `enterprise_id_hash` 是否非空。若引导事件缺少企业哈希，优先检查登录是否完成及前端公共属性注册；若后端部署事件缺少企业哈希，检查企业信息是否可获取。不要用用户 ID、团队名或原始企业 ID 替代关联键。

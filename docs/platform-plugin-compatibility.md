# 平台插件最低 Rainbond 版本

平台插件每个发布版本可以设置可选的最低 Rainbond 版本，例如 `6.11.0`。

发布表单和模板交付表单均提供“最低 Rainbond 版本”。未填写的历史插件不新增版本限制；已有插件继续运行。限制针对待安装或待升级的目标版本。

## 元数据

模板及离线包中的要求保存在该版本的 `platform_plugin` 内：

```json
{
  "platform_plugin": {
    "is_platform_plugin": true,
    "plugin_id": "rainbond-example",
    "min_rainbond_version": "6.11.0"
  }
}
```

旧发布 API 使用 `app_version_info.min_rainbond_version`；模板交付 API 使用 `plugin.min_rainbond_version`，均转换到上述模板结构。

应用市场插件目录为最新版本透传 `min_rainbond_version`。Console 插件目录返回 `platform_compatibility`，其中包含 `compatible`、最低要求、控制台版本、目标集群版本以及不兼容原因；同时返回 `can_install` 和 `can_upgrade`。`upgradeable` 继续表示存在新版本，便于展示存在更新但平台版本不足的状态。

## 校验规则

- 比较控制台 `RELEASE_DESC` 与目标集群已有 `/v2/show` 接口返回的 `raw` 版本，两者都要达到最低版本。
- 采用语义版本顺序，支持可选 `v` 前缀；数字按数值比较，开发/预发布版本低于对应正式版，构建元数据不影响顺序。参见 [SemVer](https://semver.org/)。
- 识别 Rainbond 的 `-release` 正式版标识和发行流水线附加的提交 ID、构建日期，例如 `v6.11.0-release-abc1234-2026-12-02-11` 按正式的 `6.11.0` 比较；`dev` 等预发布标识仍保留。
- 格式错误的要求在发布时拒绝；导入的受限模板若要求格式错误或当前版本未知，也拒绝安装、升级。
- 缺少最低要求的旧模板保持原有行为，不要求额外查询版本。
- 页面禁用不满足要求的安装、升级按钮；后端重新检查存储模板中的要求，不采用客户端提交的兼容结论。
- 后端安装和升级共用的 `AppUpgrade` 入口强制校验。市场安装、功能扩展安装及模板交付也提前检查，避免创建组件前才失败。测试部署不会通过删除插件元数据绕过检查。
- 版本约束不受资源预检 warning 模式影响。受限操作返回 HTTP 412、`platform_plugin_version_incompatible` 及结构化原因。

本能力需要更新后的 Console/UI 执行；应用市场同步更新后可在插件目录直接展示目标版本要求。未升级、不会识别此字段的历史客户端不由新 Console 代码控制，不能把新字段当成对所有旧客户端的强制拦截。

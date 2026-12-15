# Auth0 与飞书控制台登录接入

本文适用于包含 Auth0 / 飞书登录功能的 Console 与 UI 配套版本。功能范围为控制台登录、已有账号显式绑定和可选的首次登录建号。部门同步、团队角色映射、SCIM、离职同步停用及第三方全局登出不在本次范围。

## 接入前准备

- 使用已初始化的 Rainbond 企业及当前企业管理员账号。
- 通过固定的 HTTPS 控制台地址访问，前端与 `/console/*` 使用同一源地址。本文将该地址记为 `$CONSOLE_ORIGIN`，不包含路径、查询参数或结尾斜线。控制台支持内网 HTTPS 域名或内网 HTTPS IP（无需暴露到公网）；若原控制台仅通过 `http://<IP>:7070` 访问，建议通过现有 443 网关/Nginx 反代至 7070（不新增端口）或新增独立 HTTPS 入口，且浏览器须通过该 HTTPS 地址完成登录与绑定。
- Console 服务器能够直接解析并访问认证服务的公网 HTTPS 地址。认证请求不使用环境代理，不跟随 HTTP 跳转；服务器信任库须能校验服务证书。
- 在企业视图进入 **设置 → 基础设置 → Oauth 第三方服务集成**，开启总开关，再点 **查看配置**。新身份源由企业管理员维护，不能作为个人私有 Git 服务添加。

两种身份源的回调地址均为：

```text
$CONSOLE_ORIGIN/console/oauth/identity/callback
```

在 Rainbond 表单的“回调地址”字段填写源地址部分 `$CONSOLE_ORIGIN`，页面会通过固定后缀拼接完整回调路径。提供商登记的回调必须与完整地址一致；不要使用旧 Git 登录的 `/console/oauth/redirect`，也不要添加 URL fragment。

## 配置 Auth0

1. 在 Auth0 为控制台创建 **Regular Web Application**，使用 Authorization Code 流程。当前接入使用 S256 PKCE。
2. 将上面的完整回调地址加入应用的 Allowed Callback URLs。
3. 在 Rainbond 添加第三方服务，类型选 **Auth0**，填写名称、Auth0 域名、客户端 ID 和客户端密钥。密钥仅在配置界面输入，不写入文档、代码或聊天记录。
4. Auth0 域名填写完整 HTTPS 源地址，使用公共域名和标准 HTTPS 端口，不带路径。可填写租户域名，或已经在 Auth0 启用的自定义域名；本接入不是任意 OIDC 发现地址配置。
5. 按需开启“首次登录自动创建账号”，保存并启用服务。首次接入建议先完成已有账号绑定及登录验证，再启用自动登录。

当前请求 `openid profile email` 权限。只有 Auth0 返回已验证、格式有效且未被占用的邮箱时，未绑定身份才可自动创建普通账号；未验证或缺少邮箱时走显式绑定流程。

## 配置飞书

1. 在飞书开放平台创建企业自建应用，启用网页登录相关能力；在安全设置中登记相同的完整回调地址。
2. 开通 `contact:user.base:readonly`（基本用户信息），发布应用，并将需要登录的成员加入应用可见范围。
3. 若开启首次登录建号，还需开通并发布 `contact:user.employee:readonly`（员工信息）权限，使接口能返回企业邮箱 `enterprise_email`；企业本身也须有可返回的有效企业邮箱。
4. 在 Rainbond 添加第三方服务，类型选 **Feishu**，填写名称、App ID 对应的客户端 ID、App Secret 对应的客户端密钥，以及允许登录企业的 **tenant_key**。企业标识不是 App ID；应由飞书应用管理员确认正确值。
5. 按需开启首次登录建号，保存并启用服务。服务仅接受与已配置 tenant_key 完全一致的成员身份。

飞书端点由平台固定，无需手工填写：

| 用途 | 地址 |
|---|---|
| 授权 | `https://accounts.feishu.cn/open-apis/authen/v1/authorize` |
| 授权码换取用户凭据 | `https://accounts.feishu.cn/oauth/v3/token` |
| 用户信息 | `https://open.feishu.cn/open-apis/authen/v1/user_info` |

只有匹配企业的有效 `enterprise_email` 会用于自动建号。普通联系邮箱即使存在，也不视为经过所有权验证；普通邮箱或无邮箱的成员仍可显式绑定已有 Rainbond 账号。

## 用户登录、绑定与访问权限

已有 Rainbond 账号的用户先通过原有方式登录，点击右上角头像进入 **我的工作区 → OAuth 账号绑定**（`/account/center/binding`），选择新身份源的 **绑定账号**，完成第三方授权。绑定成功后，登录页点击对应服务即可登录该账号。

相同邮箱不会自动合并或登录已有 Rainbond 账号。开启自动建号后，符合邮箱条件且未绑定的身份会获得普通账号，不自动获得管理员或团队权限，也不会设置可用的本地密码；管理员需按原有成员管理流程授予团队访问权限。

绑定过程中保持原 Rainbond 账号登录，使用同一个浏览器完成授权和返回。绑定失败不会清除已有平台登录。平台退出仅结束本地登录，不会强制退出 Auth0 或飞书中的其他会话。

## 修改、停用与恢复入口

- 这两类服务的密钥列只显示“已配置 / 未配置”。编辑时留空会保留现有值，输入新值用于轮换；轮换后正在进行的授权需重新发起。
- 已有绑定时不能直接更换 Auth0 域名、客户端 ID 或飞书 tenant_key。需要更换身份域时新建服务，并按用户实际账号重新绑定。
- 在服务列表可禁用单个服务；总开关会停用全部第三方认证。禁用会阻止尚未完成的登录或绑定流程。
- 自动登录配置错误时，可通过本地登录入口临时跳过自动跳转，再由管理员修正配置：默认 hash 路由使用 `$CONSOLE_ORIGIN/#/user/login?disable_auto_login=true`；history 路由使用 `$CONSOLE_ORIGIN/user/login?disable_auto_login=true`。此参数不绕过账号验证。

## 常见结果与处理

| 结果码 | 处理方式 |
|---|---|
| `binding_required` | 登录已有 Rainbond 账号后，进入右上角「我的工作区 → OAuth 账号绑定」完成绑定；如期望自动建号，确认已开启自动建号开关，且返回已验证、未被占用的邮箱。 |
| `identity_conflict` | 当前身份或本地账号存在其他/重复绑定，请管理员核对账号归属。 |
| `identity_unavailable` | 检查总开关、服务启用状态、企业标识及本地账号是否活跃。 |
| `invalid_flow` | 用同一浏览器重新发起；不要重复使用回调地址。授权请求有效期 10 分钟，回调结果需在 60 秒内完成。配置变更也会使进行中的流程失效。 |
| `authentication_failed` | 核对应用配置、完整回调、权限发布和成员可见范围；由管理员检查服务器 DNS、出站访问及证书信任。 |

界面只显示平台固定错误提示，不展示第三方原始响应。排障记录中不要粘贴授权码、平台登录凭据或应用密钥。

## 部署与验证

先升级 Console 并完成数据库升级，再发布配套 UI。现有启动脚本在 Django 迁移与 OAuth 名称升级后执行幂等的 `migrate_oauth_identity_schema`，随后运行结构检查；应确认这些步骤成功后再开放新身份源。

需要单独预览升级状态时，在使用当前 Console 配置的运行环境中执行：

```bash
python manage.py migrate_oauth_identity_schema --plan
```

数据库升级已完成真实 MySQL 8.0.46 的旧数据保留、扩容和重复执行验证；新身份账号流程另通过了真实数据库并发建号检查。不要用孤立的新迁移文件替代现有启动升级链路。

交付前已通过相关后端回归、MySQL 实测、前端构建和本地模拟接口的浏览器交互验证。真实 Auth0 / 飞书租户互通尚待目标环境配置后验证：至少分别确认已有账号绑定与再次登录、自动建号条件、错误企业/停用账号拒绝，以及原有 Git 登录兼容。此文档不代表已经部署到生产环境。

参考：[Auth0 授权码接入](https://auth0.com/docs/get-started/authentication-and-authorization-flow/authorization-code-flow/add-login-auth-code-flow)、[飞书授权码](https://open.feishu.cn/document/authentication-management/access-token/obtain-oauth-code)、[飞书用户信息](https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/get)。

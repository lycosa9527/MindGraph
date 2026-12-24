# MindMate — Dify 人设输入

**中文** · [English](../../architecture/mindmate_dify_persona_inputs.md)

学校人设存放在组织行上。每一次聊天，同一条共享 Dify chatflow 都会收到人设 Start 变量和输出语言对。对话重映射和 API 密钥切换仍搁置。

MindGraph 发送的 Dify Start 节点变量：`mg_agent_name`、`mg_agent_alias`、`mg_school_name`，以及下面的输出语言对。不要发送 `mg_school_blurb`。两个学校克隆（`远二启慧星`、`八一思行者`）只在 `env.name`（正式名称加 小名）和 `env.school` 上不同。`env.strategictools` 和 `env.visualizationtools` 留在工作流上。没有 Start 变量的克隆应用会忽略额外的 `inputs` 键。

## 我们发送什么

| Dify Start 变量 | 来源 | 体验版 | 付费学校版本 |
|---------------------|--------|------------------------------------------|------------|
| `mg_agent_name` | `mindmate_agent_name` | `"MindMate"` | 已保存的名称 |
| `mg_agent_alias` | `mindmate_agent_alias` | `"MindMate"` | 已保存的别名，否则用智能体名称 |
| `mg_school_name` | `display_name` 或 `name` | 始终为学校名称 | 相同 |

门禁：[`organization_is_privatized`](../../../utils/auth/org_privatization.py) 只读取有效的学校版本。体验版（包括已过期的订阅）发送 `MindMate`。基础教研版、标准教研版和 校本共建版 发送已保存的名称和别名。智能体名称、头像和 Dify 凭据不决定该门禁。

保留现有的 `mg_dify_user` / `mg_conversation_id`。在 MindBot `dify_inputs_json` 之后、以及任何浏览器 `inputs` 之后，覆盖人设键和输出语言名称。

## 输出语言

| Dify Start 变量 | 值 |
|---------------------|--------|
| `mg_output_language_name` | 注册表中的英文名称（`English`、`Traditional Chinese`，…） |

来源是已登录用户：`prompt_language`，或当 `match_prompt_to_ui` 打开时使用界面语言（`zh-tw` 映射为 `zh-hant`）。海外账号永远不会收到简体中文；`zh` 以 `Traditional Chinese` 发送。网页聊天、画布面板（包括 讲给学生）以及研讨（发送者）发送账号的语言名称；没有用户的调用方会丢掉该键，使 chatflow 跟随问题。MindBot 服务大陆钉钉学校，无论是否已绑定，始终发送 `Simplified Chinese`。注册表代码 `mg_output_language` 已停用且从不发送；Start 节点不应声明它。回复文本原样流式通过：chatflow 必须在其系统提示中读取 `mg_output_language_name`。逐块转换流式块会破坏跨块边界的词语。chatflow 的 HTTP Request 节点把同一名称作为 `language` 传给 `/api/generate_dingtalk`；该端点把英文名称映射为注册表代码，并把空白视为 `zh`。Dify 用 API 密钥调用它，因此该端点加载已解析的账号，并把其海外规则应用到图示文本和已保存的标题。

画布 MindMate 仅在侧栏 **图示信息** 控件为 **包括** 时再发送一个 Start 变量 `mg_diagram`。该值是带类型的图示简报，上限 48,000 个字符，并在整行处截断。聊天 `query` 仍是教师的那句话。整页 MindMate 和 **不包括** 会省略该键。chatflow Start 节点需要一个名为 `mg_diagram` 的可选段落变量，系统提示读取 `{{#mg_diagram#}}`。必填变量会使这些省略的轮次失败。在该变量存在之前，Dify 会忽略这个额外键。

```mermaid
flowchart LR
  Admin[Admin MindMate tab] --> Org[(organizations)]
  Org --> Helper[org_dify_inputs]
  Helper --> Web[sse_streaming]
  Helper --> Bot[MindBot callback]
  Helper --> Collab[collab dify_stream]
```

## Schema + 管理端

Alembic [`rev_0137`](../../../alembic/versions/rev_0137_organization_mindmate_agent_alias.py)：

- `organizations.mindmate_agent_alias` — `String(10)`，可空

挂在 [`Organization`](../../../models/domain/auth.py) 上。通过 [`organization_mindmate_branding.py`](../../../routers/auth/admin/organization_mindmate_branding.py) 保存/列出。[`organizations.py`](../../../routers/auth/admin/organizations.py) 中的更新门禁包含该别名。

组织管理 → 编辑 → MindMate鉴权（[`AdminSchoolDifySettings.vue`](../../../frontend/src/components/admin/AdminSchoolDifySettings.vue)）设置 智能体名称、智能体别名、学校名称（`display_name`）以及头像。学校名称与 常规 标签页「更改组织名字」是同一列。i18n 键位于 [`zh/admin.ts`](../../../frontend/src/locales/messages/zh/admin.ts) 和 [`en/admin.ts`](../../../frontend/src/locales/messages/en/admin.ts)；其他语言从英文填充。

聊天路径加载组织行。Redis 组织缓存（[`redis_org_cache.py`](../../../services/redis/cache/redis_org_cache.py)）也存储别名和头像，以免后续缓存读取丢掉它们。在该字段存在之前写入的哈希视为缓存未命中并重新加载。人设注入直接加载组织行。

## 注入辅助函数

[`services/dify/org_dify_inputs.py`](../../../services/dify/org_dify_inputs.py)：`persona_inputs_for_org`、`apply_persona_inputs`、`apply_persona_inputs_for_organization_id`。

在以下位置于 `mg_dify_user` / `mg_conversation_id` 之后合并：

- [`routers/api/sse_streaming.py`](../../../routers/api/sse_streaming.py)
- [`services/mindbot/pipeline/callback.py`](../../../services/mindbot/pipeline/callback.py)
- [`services/features/mindmate_seminar/dify_stream.py`](../../../services/features/mindmate_seminar/dify_stream.py)

关联组织的 MindBot 轮次用 [`resolve_mindmate_dify_client`](../../../services/dify/org_mindmate_client.py) 打开 Dify 客户端，与网页聊天使用同一套实时解析（活动服务器、故障切换、组织超时）。设为自定义 Dify 的机器人保留自己的 URL 和密钥，仍会收到人设键，并且在已关联 MindGraph 用户时收到输出语言对。

登录和 `/me` 对 体验版 省略已保存的名称和头像，因此侧栏、MindMate 页面和功能区显示 MindMate。聊天输入仍来自服务器，而不是浏览器。

## 清单

- [x] Alembic 0137 + `Organization.mindmate_agent_alias`（≤10）。没有简介列。
- [x] 保存/列出/i18n + MindMate鉴权 字段：智能体名称、别名、学校名称、头像
- [x] `org_dify_inputs` 辅助函数；注入 sse_streaming、MindBot 回调、协作流
- [x] 默认值（MindMate 与私有化）以及 inputs 合并的单元测试

## 搁置（不在本切片）

- Dify Docker 对话重映射（在任何大规模密钥切换**之前**，把旧的 `conversation_id` 映射到统一应用）
- 大规模 `DIFY_API_KEY` / 组织密钥切换
- 在本仓库中编辑 Dify YAML

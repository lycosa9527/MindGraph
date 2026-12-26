# 图示编辑工具

**中文** · [English](../../architecture/diagram_edit_tool.md)

由 agent 驱动的结构性图示编辑走同一套经过验证的工具面。**`applied` 表示所属画布证明了该效果** — 不是“WebSocket 已发送”，也不是“LLM 这么说”。

思维导图 `node.id` 是稳定 UUID。位置是派生的。见
[`mindmap_node_identity.md`](mindmap_node_identity.md)。

## 包

`services/diagram_edit/`

| 模块 | 作用 |
|--------|------|
| `schema.py` | OpenAI 兼容的工具定义（`diagram.add_node`，…） |
| `types.py` | `DiagramEditCommand`、`ExpectedEffect`、`ToolResult`、`ErrorCode` |
| `executor.py` | 授权 → 分发 → 等待已验证 ack → 修订 |
| `pending.py` | `mutation_id` → `asyncio.Future`；超时；幂等缓存 |
| `verify.py` | 对 `{nodes, connections}` 的纯后置条件 |
| `effects.py` | 从命令 + 之前快照构建 `ExpectedEffect` |
| `registry.py` | 工具名 → 处理器 |
| `handlers/mindmap.py` | v1 思维导图分发（在 Kitty `diagram_execute` 上的绞杀者） |
| `transport/` | `CanvasTransport` 协议 + `KittyWsTransport`（把 executor 与 `voice_sessions` 解耦） |

## DiagramCommandBus（`services/agent_hub/diagram_spine/`）

agent 图示变更的单一前门：

| 模块 | 作用 |
|--------|------|
| `types.py` | `DiagramCommandRequest`、`DiagramCommandResult` |
| `policy.py` | 范围访问、修订、写锁、所有者检查（Kitty 实现） |
| `bus.py` | `DiagramCommandBus.apply()` → policy → `execute_diagram_edit` |
| `origins.py` | `DiagramCommandOrigin`、`register_channel_adapter()` |

Kitty 通过 `services/kitty/adapters/diagram_command.py` → Bus 路由已验证的思维导图编辑。
旧的未验证语音图示意图使用同一 Bus，并带 `verify_required=false`。

前端应用路径：Kitty WS `diagram_update` 发出 `kitty:diagram_mutation_requested`；
`registerKittyDiagramMutationBus` 负责 Pinia 应用 + Hub 持久化（入站不会直接变更 Pinia）。
所属标签页跳过没有 `mutation_id` 的旧 SSE 扇出（`ownsKittySession`）；观察者通过 Hub `live_context` 恢复。

Kitty 语音 I/O（文本优先）：Fun-ASR 实时麦克风（浏览器 PCM，手表 Opus）+ CosyVoice 实时 TTS，走共享 MaaS
推理 WebSocket（`build_dashscope_inference_ws_url`）。Kitty 命令不使用 Omni 双工。

## v1 范围

- 图示类型：`mindmap` / `mind_map`
- 工具：`diagram.update_center`、`diagram.add_node`、`diagram.update_node`、`diagram.delete_node`
- Kitty 一句话 **edit** 阶段适配器（强制结构解析；没有 `action:none` → 聊天）
- 前端验证 + `diagram_mutation_ack` + executor 等待（默认 **3 秒**）
- 写锁 vs LLM `generate_graph`
- 当 `spec.nodes[]` 存在时使用规范思维导图 `loadFromSpec`

## 错误码

`not_parsed` | `unsupported_tool` | `unsupported_diagram_type` | `no_owner` | `stale_revision` | `apply_noop` | `verify_failed` | `ack_timeout` | `compensate_failed` | `access_denied` | `busy_llm_generating` | `hub_persist_failed`

## 命令信封

```json
{
  "tool": "diagram.add_node",
  "args": { "text": "DIY", "parent_ref": null, "side": "right" },
  "scope": "<diagram_scope>",
  "diagram_type": "mindmap",
  "expected_revision": 12,
  "idempotency_key": "...",
  "source_agent": "kitty"
}
```

## 结果信封

```json
{
  "status": "applied",
  "revision": 13,
  "mutation_id": "...",
  "applied_ops": [{ "op": "add_branch", "text": "DIY" }],
  "verification": { "ok": true, "checks": ["node_exists", "text_matches", "parent_edge_exists"] },
  "error_code": null
}
```

## 线路协议

出站 `diagram_update`（Kitty WS）包含：

- `mutation_id`
- `expected_effect`
- `before_fingerprint`

入站 `diagram_mutation_ack`（合并 — 验证 + hub 持久化）：

```json
{
  "type": "diagram_mutation_ack",
  "mutation_id": "...",
  "verified": true,
  "hub_persist_ok": true,
  "hub_revision": 13,
  "revision": 13,
  "evidence": { "nodes": [...], "connections": [...] }
}
```

当 `verify_required=true` 时，服务器 `applied` 需要 `hub_persist_ok: true`。Hub 保存是**客户端驱动**的（`context_update` → `context_mutation_ack`）— 不是服务器猜测 `children[]`。

**所属客户端规则：** 只有持有活动 Kitty WebSocket 的标签页应用、验证、持久化到 Hub 并 ack。桌面 SSE 观察者跳过携带 `mutation_id` 的更新；它们在 Hub 持久化之后通过 `live_context` 轮询恢复（`kitty:hub_diagram_persisted` 且没有 `source: owning_tab`）。所属标签页发出 `source: owning_tab`，并且**不得**从 `live_context` 重新加载 Pinia（Pinia 已经是 SoT）。Hub `diagram_data` 包含来自 Pinia 的规范 `nodes`/`connections`；恢复优先使用它们，而不是扁平的 `children[]`。

## 验证流程

1. Executor 构建 `ExpectedEffect` + `before_fingerprint`。
2. 画布通过 `diagramEditApply` 应用（Pinia `mindMapOps`）。
3. 前端 `diagramEditVerify` 运行后置条件。
4. 验证通过：`diagramEditHubPersist` 通过 `context_update` 发送 Pinia 快照，等待 `context_mutation_ack`。
5. 验证或 Hub 失败：通过重新加载 `before_fingerprint` 补偿；ack `verified: false` / `hub_persist_ok: false`。
6. 仅在验证 + Hub ack 之后发送合并的 `diagram_mutation_ack`。
7. Executor 等待 ack；后端 `verify.py` 重新检查 ack 的 `evidence`。

### 思维导图后置条件（v1）

| 工具 | 必须证明 |
|------|------------|
| `add_node`（分支） | 新节点；文本匹配（trim+NFKC）；父节点 `topic`；边 `topic→node`；\|nodes\| +1；一个 `topic` |
| `add_node`（子节点） | 分支下的新节点；父边；\|nodes\| +1 |
| `update_node` | 目标存在；文本匹配；节点数不变 |
| `update_center` | `topic` 文本匹配；恰好一个 `topic` |
| `delete_node` | 目标不存在；没有悬空边；树以 `topic` 为根 |

## 写锁

上下文字段 `diagram_write_lock: { holder: "llm" | "tool" | null }`。当 `holder === "llm"` 时，Executor 以 `busy_llm_generating` 拒绝。锁定期间 `syncDiagramStoreFromVoiceContext` 被阻止。

## Kitty 适配器

- 客户端在 `context_update` 中发送 `one_sentence_phase: "edit"`。
- 编辑自然语言：`run_typed_agent_loop`，使用来自 `node_action_library.py` 的 `build_node_action_tools()`
  （结构性 `diagram.*` 加上 `auto_complete_branch`、`auto_complete`、`clarify_options`）。
  `one_sentence_edit_heuristics.py` 中的正则启发式在 LLM 之前运行，用于明显的
  单意图短语。
- Agent 从会话上下文读取完整图示 JSON 快照（节点、id、嵌套 children）—
  这是匹配标签和稳定 ``node_id`` 目标的事实来源。
- 类型化循环：思维导图编辑先说话，然后 `apply_kitty_legacy_diagram_command`（Bus）；
  `clarify_options` → 聊天 ack + 芯片。
- 已验证路径：在 `mutation_id` extras 被暂存期间没有 `try_sync_voice_diagram_to_hub` —
  Hub 修订只在客户端 `context_update` 之后递增（Pinia SoT）。旧语音仍会同步。
- 前端 hub-persist 等待为 3 秒；后端 `wait_for_ack` 默认是 **8 秒**，以便客户端能完成 Hub
  持久化并仍然 ack。客户端报告的失败（`verify_failed`、`hub_persist_failed`，…）
  在前端以 toast+聊天呈现；后端对这些代码跳过重复的通用 `execute_failed` text_chunk。

## 幂等

相同的 `idempotency_key` 返回缓存的 `ToolResult`；不得应用第二次变更。

## P2

思维图现在与思维导图共享已验证的 DiagramCommandBus
（`should_use_verified_diagram_edit` + `VERIFIED_DIAGRAM_TYPES`）。
更新/删除后置条件以实时 UUID 为键；残留槽位 id 从不作为
验证键。概念图仍不在已验证编辑范围内。

可选的 `POST /api/diagram_edit/execute` 仍不在范围内。

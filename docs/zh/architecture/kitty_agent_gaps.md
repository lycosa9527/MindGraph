# Kitty agent 缺口关闭计划

**中文** · [English](../../architecture/kitty_agent_gaps.md)

状态：**已实现**（2026-09-09）。类型化循环是 Kitty 唯一的编辑大脑。Qwen-Omni 实时双工已去掉。

分阶段计划：在不采用 pi、LangGraph 或托管 DashScope agent 的前提下，关闭 Kitty 剩余的 agent 行为缺口。已交付工作：类型化路径纪律（更少工具、更短提示、紧凑记忆、澄清优于启发式）、诚实的自动补全观察，以及 thinking-edit FAB UX。

## 规则

**不要**嵌入 pi、LangGraph 或 DashScope 托管 agent。保留 [`services/kitty/agent_loop/`](../../../services/kitty/agent_loop/) 中现有的 OpenAI 兼容循环，以及已验证的 DiagramCommandBus。借鉴 pi 的纪律：少量工具、短提示、模型能看到刚刚发生了什么。

键盘和 Fun-ASR 提交的 `{type:"text"}` 都通过 [`_handle_text_inbound`](../../../services/kitty/session/event_handlers.py) 进入 [`run_typed_agent_loop`](../../../services/kitty/agent_loop/loop.py)。没有 Omni `function_call` 事件路径。

```mermaid
flowchart TD
  userText[Typed or Fun-ASR text] --> loop[run_typed_agent_loop]
  loop --> tools{Mode tools}
  tools -->|edit| editSet[read_diagram diagram.* clarify fill]
  tools -->|general| allSet[editSet plus UI tools]
  editSet --> bus[DiagramCommandBus]
  allSet --> bus
  bus --> obs[role=tool ToolResult]
  obs --> loop
  loop --> stop[text stop / clarify / cap]
```

## 阶段 1 — 类型化核心

行为价值最高。留在 `agent_loop/` + 记忆之内。

### 1a. 按模式拆分工具 schema

[`loop_tool_schemas(mode)`](../../../services/kitty/agent_loop/tools.py)：

- **edit：** `read_diagram`、结构性 `diagram.*`、`node_action.clarify_options`、`node_action.auto_complete_branch`，以及整图 `auto_complete`（为“改主题再补完整图” / 五种图保留）。
- **general：** edit 集合 + 残留 UI 工具（`select_node`、面板、`open_desktop_canvas`，…）。

### 1b. 缩短系统提示

[`build_system_prompt`](../../../services/kitty/agent_loop/messages.py) 只保留短身份。“何时使用 X”写在每个工具的 JSON `description` 上。画布在 `add_node` 之后的填充仍是**服务器行为**。

[`render_library_prompt`](../../../services/kitty/routing/node_action_library.py) 仅留给残留的一次性节点动作解析器。

### 1c. 把紧凑记忆送入下一轮

[`KittySessionMemory.compact_for_loop`](../../../services/kitty/session/memory.py) 发送上一次工具观察 + 上一句用户话。20 轮 deque 留给调试 / 一句话持久化。

### 1d. 澄清优于启发式

- **edit** 中工具为空 / 达到步数上限且没有成功变更 → 默认 `clarify_options` 菜单（2–3 条短建议）。没有正则猜测。
- 启发式仅用于 LLM **超时 / 提供商错误**，并且仅用于明显的单意图短语。
- 思维币保持失败即关闭。

## 阶段 2 — 提示/工具跟进

库转储不注入类型化循环。残留的 `render_library_prompt` 是给一次性解析器的短目录。

## 阶段 3 — 诚实的自动补全观察

`auto_complete` / `auto_complete_branch` 返回 `{status: started}` 并武装一次待观察。画布生成完成发送 `{type:"auto_complete_done"}` 作为第二次观察（`finished` / `failed`）。没有伪造的 `applied`。其他思维图类型在前端后置条件存在之前保持 `verify_required=false`。

## 阶段 4 — 语音

1. Fun-ASR 提交 → 同一 `run_typed_agent_loop`。
2. Omni 双工文件已移除（`event_loop.py`、`context_refresh.py`、`omni_client_access.py`）。
3. 循环运行期间的 Thinking FAB 阶段（`thinking` → `active`）。
4. 测试覆盖 ASR 提交 → 循环，而不是 Omni 多轮。

## 范围之外（所有阶段）

- pi / OpenClaw / `@mariozechner/pi-agent-core`
- LangGraph / Qwen-Agent / DashScope 托管 Agent
- Bash、浏览器、MCP、会话树编码扩展
- 在首次交付中扩展已验证图示类型

## 清单

- [x] 阶段 1：按 edit/general 拆分 `loop_tool_schemas`；缩短 `build_system_prompt`；停止注入 `render_library_prompt`
- [x] 阶段 1：把紧凑记忆送入初始消息；除超时 + 明显短语外，澄清/失败优于启发式
- [x] 阶段 1：扩展 `test_kitty_agent_loop*.py`，覆盖 schema 拆分、提示大小、紧凑记忆、启发式降级
- [x] 阶段 2：修剪残留库提示转储；从类型化循环去掉执行顺序措辞
- [x] 阶段 3：诚实的自动补全观察（`started` / `finished`）；没有新的验证类型
- [x] 阶段 4：退役 Omni `function_call` 作为编辑大脑；加入 thinking-edit UX

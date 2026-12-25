# WorkBuddy 连接器

**中文** · [English](../../architecture/workbuddy_connector.md)

WorkBuddy 语音填入聊天框。MindGraph 控制通过技能包加上 `/api/mcp` 上的 MCP 连接器。

## 启用

```bash
FEATURE_MCP_HTTP=True
```

默认是 `False`。连接器超时必须至少 180 秒。

## 鉴权

与技能 zip 相同：`Authorization: Bearer mgat_…`、`X-MG-Account`、`X-MG-Client: workbuddy`。

从 **账户信息 → WorkBuddy技能包** 下载的 zip 写入已填好的 `account.json`、`.env` 和 `mcp.json`。把 `mcp.json` 粘贴到 WorkBuddy 自定义连接器，然后开始新任务。

## 打开画布

`open_diagram` / `create_diagram` 签发 60 秒嵌入交接：

`/api/auth/embed/complete?handoff=…&next=/canvas?diagramId=…&embed=workbuddy`

Complete 保留 `diagramId` 和 `type`，允许列表包含 `/my-library`、`/l/` 和 `/c/`，并设置 `embed=workbuddy`，使应用内浏览器保持桌面布局。`open_share` 签发到 `/l/:token` 的交接。`save_course_resource` 把互动 HTML 页面存入 我的成果库，并返回与 **复制链接** 相同的 `/c/{token}` 分享链接。未传入有效期或查看人数上限时，`share_course_resource` 保留剩余有效期和上限。用户要互动图示而不是图片时，WorkBuddy 以 `mindgraph-teacher.html` 为底稿。服务器已构建时，技能包带上 `examples/mindgraph-canvas.html`（已去掉图库的同一画布）和 `mindgraph-teacher.html`。WorkBuddy 替换启动 spec，可去掉剩余无用外壳，再保存。示例缺失时由 `save_interactive_diagram` 写出同一页。

## 实时编辑

工具按 `user_id` + 成果库范围解析桌面画布所有者。所有者 WebSocket 可以在另一个 Uvicorn worker 上：Redis 在线标记即可。每次只向所有者标签页发一条 `workbuddy_canvas_command`（本 worker 走 Kitty WS，否则走 desktop-wake SSE），标签页立刻应用，旁边打开的画布马上能看到变化。打开的画布标签页自己保持 wake 流，因此即使另一个桌面标签页是 poll leader，命令仍会画上画布。画上之后所有者把 live_spec 刷到 Hub。Kitty 校验编辑走同一条先画布路径，Hub 持久化失败时仍保留已画出的修改。ack 写入 Redis，并经 Kitty 控制通道回传。标签页按 `command_id` 去重，重试不会应用两次。练习等锁由标签页执行。

`read_diagram` 向所有者标签页请求实时快照：内容 `rev`（ETag）、每个节点的 `id`、按图示类型标注的角色（如 `similarity`、`left_difference`、`cause`、`leaf`、`substep`）、有上级时的 `parent_id`、各类思维图 / 思维导图 / 概念图的 `groups`、`connections`、类型、能力、选区、拖拽练习空白/芯片、学习单状态、生成来源和保存状态。修改类工具会带回同一份实时快照，便于 WorkBuddy 在每次编辑后继续按 id 定位。传入上次快照的 `expected_rev`（If-Match）。画布若已变化，标签页拒绝写入并返回 `stale_snapshot` 与新快照。`add_node` / `insert_action` 需要传入该类型的 `insert`（`similarity`、`difference`、`left_difference`、`cause`、`leaf` 等）；插到分类、部分、步骤或分支下时应传 `parent_id`。标签重复时返回 `node_ambiguous` 和候选 id。拖拽练习、演示、作业、写锁或外来协作锁处于活动时，节点编辑会被拒绝。协作访客不能启动 AI。讲解等到节点文本确认之后。

后端日志对所有者等待、画布命令结果、画布 ack 超时、REST 失败和交接签发错误使用 `[WorkBuddy]` 前缀。令牌和账号手机号不会被记录。所有者标签页对 WorkBuddy 命令弹出原生成功和锁失败 toast。保存、导出和格式刷保留其现有画布 toast。

画布已关闭 → `no_owner`。重新签发交接链接。不要在声称打开的画布已变化时 PATCH 成果库。

## 范围之外

管理端、培训构建器、智绘、公开 `/library` 图书、MindMate 聊天、文件选择器、MindGraph 麦克风、打印机。

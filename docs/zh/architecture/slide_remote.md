# 演讲模式手表遥控

**中文** · [English](../../architecture/slide_remote.md)

桌面 放映 → **演讲模式** 遍历思维导图（一级分支 或 深度遍历）。1.85C Super 磁贴 **演讲模式**（`com.mindgraph.slides`）是该 HUD 的翻页器。鉴权与 Kitty 相同：刷机时的 `mgat_` + `X-MG-Account`。没有功能开关。

## 会话

每个账号一个 Redis 房间。桌面画布在 演讲模式 开始时打开它，并且只在 HUD 变化时 `PUT`。TTL（120 秒）由桌面 WebSocket 刷新（该套接字保持打开时 `EXPIRE`）。离开幻灯片或离开画布会 `POST` `/end`。手表从不主持房间，也不刷新 TTL；滑回主页不会退出桌面放映。

手表可以开始放映：从账号 图库 选择一张图示（与 Kitty 相同的 `GET /api/diagrams` 列表），然后绿色 **开始**。桌面始终排空命令。`start` 在 `/canvas` 打开该图示并进入 演讲模式。红色 **退出** 关闭 放映 栏。

## 传输

与手表上的 Kitty 相同的推送路径：演讲模式 表盘打开时一条 WebSocket（`kitty_ws` + `/api/ws/slides-remote`）。表盘隐藏时关闭套接字，以便 Kitty 复用该客户端。没有 2 秒 `sessions/active` 轮询。

1. 手表 `POST /command` 写入 Redis 并 `PUBLISH` `slides_command_pending`
2. 桌面应用，然后在 HUD 变化时 `PUT /sessions`
3. 每个应用 worker 有**一个**模式订阅（`slide_remote:user:*:wake`）— O(workers)，不是 O(users)
4. 本地套接字收到一帧：`slides_command_pending`（桌面 LPOP）或 `slides_snapshot`（手表 HUD）
5. 连接时也会推送当前快照，手表无需 GET 即可水合

- `PUT /api/slides/remote/sessions` — 仅在 HUD 变化时的桌面快照；仅当 HUD 字段变化时扇出快照
- `GET /api/slides/remote/sessions/active` — 手表套接字断开时的回退水合
- `POST /api/slides/remote/command` — 手表点击（`next` / `prev` / `autoplay` / `traversal` / `quit` / 带 `diagram_id` 的 `start`）
- `WS /api/ws/slides-remote` — 桌面 + 1.85C 手表（cookie 或 `mgat_`）。仅事件帧。桌面套接字对 Redis 房间 `EXPIRE`；手表套接字不会
- `GET /api/slides/remote/commands` — 桌面排空（WS 唤醒后或套接字打开时立即 LPOP）
- `POST /api/slides/remote/end` — 桌面离开幻灯片；空闲快照推送到手表

`start` 可以在空闲时入队。其他动作仍需要一个进行中的房间。

## 360 表盘

内嵌控制板：滑动 **一级分支 / 深度遍历** 胶囊、**上一页 | 下一页**、全宽 **自动轮播**。底行与 Kitty / 校本培训 一致：石板色 **图库**（`54,260`，`136×44`）以及主持胶囊（`206,260`，`100×44`），在选中后为绿色 **开始**（启用），进行中为红色 **退出**。状态使用与 Kitty 相同的绿 / 橙圆盘：**请选图库** / **点开始放映** / `n / m`。预览：[`esp32/firmware/1.85c/round_ui/preview/slides_lvgl_face.html`](../../../esp32/firmware/1.85c/round_ui/preview/slides_lvgl_face.html)。

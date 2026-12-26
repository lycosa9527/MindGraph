# 组织培训跟随

**中文** · [English](../../architecture/training_follow.md)

到访讲师（superadmin、`platform_bd`、带受邀组织的 expert）把学校组织里的每位教师引导到同一画布页面。教师各自独立生成。Redis 保存会话；SSE 只轻声通知 `{seq}`；客户端通过 `GET /api/training/command` 拉取快照。

## 开关

`FEATURE_TRAINING`（默认关闭）。管理端 → 功能。开关关闭时，`/api/training` 下的路由返回 404。

## 会话

多所学校可以同时培训：Redis 键和 SSE 通道按 `org_id` 划分。每个组织最多一场进行中或已暂停的会话，每位讲师最多一场主持中的会话。新会话始终从 `seq` 1 开始；客户端按 `session_id` 而不是进程级 seq 记录跟随状态。状态：`live`、`paused`、`ended`。硬 TTL 为 4 小时。讲师在线状态是连接租约：SSE keepalive（约 20 秒）以及手表培训遥控套接字在这些套接字保持打开时刷新 `instructor_seen_at`。当主持标签页变为可见时，仍会执行一次 POST `/heartbeat`。

**过期房间。** `GET` 从不写入 Redis。快照是观众视角：3 分钟没有心跳看起来像 `paused`；超过 `expires_at` 看起来像 `ended`。第一个注意到的读取方拿到 30 秒 SET NX 门闩，并只持久化一次该暂停或 60 秒结束墓碑（CAS / `end_session`），然后 SSE 门铃通知其他标签页重新拉取。未抢到门闩的读取方仍立即返回同一视图。ETag 为 `"{session_id}:{seq}:{state}"`，因此虚拟暂停不会相对 live 标签返回 304。Claim 把已过期的 live/paused 文档视为空闲，以免消失的 4 小时房间挡住 Start。Resume（或 takeover）是讲师回来的方式；仅心跳不会取消暂停。

**先 Start 再 play。** 选择学校并点击 Start 会武装房间：刷新教师 / 在线人数，丢掉过期的跟随 ETag，并以 `pull_users: false` 打开一场 live Redis 会话（不强制导航，不显示教师横幅）。一条 toast 说明模块已就绪。点击课程才会拉取每位在线教师并开始幻灯片（`pull_users: true`）。仅 Start 会停在目录页。

## 传输

- `GET /api/training/events` — SSE（`X-Accel-Buffering: no`，注释 keepalive 约 20 秒）。Cookie 鉴权，同源 EventSource。有组织的教师和负责人订阅组织通道。尚未选定学校的平台负责人订阅 `training_remote:user:{id}:wake`，以便桌面 Start 门铃通知手机。
- `GET /api/training/command` — 快照 + ETag（`"{session_id}:{seq}:{state}"`，因此 seq 为 1 的新会话不会返回 304）。
- EventSource 错误会拉取一次 command，并保持套接字打开以便浏览器重连。没有 HTTP 轮询回退。

不要把令牌放在 SSE 查询字符串上。访问令牌刷新后重新创建 EventSource。

## 前端引擎

实时控制台是 Pinia + 事件总线，形态与 思维讲堂 相同。UI 发出 `training:*_requested`（`frontend/src/composables/training/trainingCommands.ts`）。`App.vue` 中的 `useTrainingSessionEngine` 把它们映射到 `useTrainingStore` 动作（start/play/step/free、目录、名单）。跟随仍是 SSE + ETag GET（`useTrainingFollow`）。课题应用和目录弹窗是总线事件（`training:topic_apply_requested`、`training:modal_open_requested`），不是模块级注册表。Course Builder 草稿存放在 `useTrainingBuilderStore`。种子课程 双气泡图教程 可编辑（不可删除）。API 上的 COS I/O 是 `asyncio.to_thread`。

## 课程与 COS

编写的课程存放在 Postgres（`training_courses`、`training_course_steps`、`training_course_assets`）。每门课程拥有一个 COS 文件夹 `{COS_TRAINING_PREFIX}/courses/{course_id}/`（封面、幻灯片、视频、媒体）。打包的 Course Builder 角色 WebP 作为发布源留在 git 的 `frontend/public/training/roles/`。Course Builder 和实时播放加载 `/api/training/assets/roles/{id}.webp`（发布到 `dev/training/roles/` 和 `test/training/roles/`），以及 `/api/training/assets/courses/{id}/…` 上的课程媒体。`COURSE_BUILDER_LOAD_FROM_COS=true` 会把 GET 302 到 COS，并返回预签名 PUT；`false` 由 API 提供字节（git WebP / 本地磁盘 / 服务端 COS 拉取），以便浏览器无法到达 COS 时 localhost 仍可用。源绿幕静帧位于 `scripts/cat_emoji/stills/black/`（`fullbody-still-noptr-1.png` / `-2.png`）。Wan I2V 工具包是 `python -m scripts.training_roles.generate --ids 08`。前缀默认来自 `ENVIRONMENT`（`dev/training`、`test/training`、`production/training`），因此本地 / 测试 / 生产不会在同一个桶里冲突。JSON 从不存储持久 COS 主机 — 只存 `/api/training/assets/...`。每一步可以设置 `page_key`（MindGraph 落地页、画布、MindMate，…）和 `pull_users`。种子课程 双气泡图教程 是第一门系统课程。到访人员可以编辑并保存它；它不能被删除。非系统草稿可由其所有者，或由 superadmin / platform BD 删除。任何到访负责人都可以编辑共享目录。

Course Builder 位于 `/training/builder`。每张幻灯片从封闭目录中选择一个面向教师的应用页面（`/auth` 登录/注册、MindGraph 落地页、带真实顶栏 + 编辑工具栏 + 缩放的画布、MindMate、智绘、图书馆、知识库、案例广场、语音笔记、思维币升级）。**弹窗** 列表限定在该页面：落地页（`mindgraph`）拥有 账户 / 语言设置 / 思维币 / 更新日志；画布拥有 协同；外壳页面拥有登录弹窗；`/auth` 没有额外弹窗（登录/注册是页面按钮）。更换页面会清除不属于该页的弹窗。选中的舞台以完整尺寸挂载该页面（`scale(1)` 包含块加上禁用的 `Teleport` 把登录/注册留在舞台内）。叠加的文字/表情/箭头绘制在该弹窗之上。画布是一个实时隔离编辑器，使用作者当前的 Classic/New 画布外观（该偏好打开时使用 New 画布功能区）。页头 **预览** 按钮用当前幻灯片的教师视图盖住编辑器（媒体叠加或实时页面、课题芯片，没有讲者备注）。构建器工具栏分三行：跟随（页面 / 弹窗 / 按钮 / 拉取）、画布（图示 / Classic–New / 主题备选），以及标记（文字气泡 / 箭头 / 表情 / 角色 / 图片）。文字气泡在叠加 JSON 上存储可选的 `w` / `h` / `size` / `bold` / `italic` / `align` / `ink` / `stroke`。**主题备选** 为该幻灯片编写 `topic_options`（双气泡图 两个字段，其他每种图示一个字段）。播放时把它们复制到 Redis 快照，教师可以点选芯片并立即生成。舞台下方的备注条把 `notes` 存在步骤上，仅供讲师使用。教师在 command 快照上永远收不到 `notes`；除非观看者是会话讲师，否则实时备注栏隐藏。胶片条 **添加图片** 按钮在当前胶片条索引插入一张或多张 PPT 图片（`type: slide`，`pull_users` 打开），并把后续幻灯片下移。当会话在该步骤 live 时，教师以全屏叠加看到该图片。胶片条缩略图只是静图（舞台快照或已上传幻灯片），从不是实时动画页面。快照通过 API 上传到课程 COS 文件夹（`thumbs/{id}.png`），并作为步骤上的 `thumb_id` 持久化；已上传的 PPT 幻灯片复用该文件作为预览。幻灯片有快照之后，离开它会让实时页面休眠，因此切回来时显示静图，直到作者点击舞台或更改页面/弹窗/焦点/画布。点击落地页图示卡片会把该幻灯片切换到对应画布。其他已编目控件绑定 `focus_key` 而不离开构建器；auth 登录/注册点击也会切换实时标签页。构建器舞台上的文字气泡、表情、角色和箭头可拖动。文字气泡是可内联编辑的对话气泡（无弹窗），带缩放以及浮动的加粗 / 字号 / 对齐栏。跟随到 `/auth` 使用 `?training=1`，以免已登录教师被 `guestOnly` 弹走。在 `/training` 上 Start + play 会把 `course_id` / `step` 绑到 Redis 快照；当设置了 `pull_users` 时，教师被路由到该页面，若设置了 `modal_key` 则打开弹窗，并用红圈高亮 `[data-training-target=…]`。幻灯片/视频步骤始终使用全屏叠加，而不是页面路由。页面和画布步骤让教师留在真实应用页面上，并以透明视口叠加绘制相同标记（文字气泡、来自 COS 的角色、箭头、表情、聚光灯、课题），使他们看到作者放置的内容。

**主题备选** 芯片可以拖到构建器舞台上，作为单个 `topics` 叠加（放下会替换任何已有的课题卡片）。点击某个选项会把标签写入隔离的构建器画布（双气泡图 上的 `left-topic` / `right-topic`，否则是 `topic` 节点）。

## 实时讲师控制板

`TrainingInstructorPad` 挂载在 `App.vue`（在 `/training/builder` 上隐藏）。Start+play 之后，讲师被路由到教师看到的同一页面。当他们主持且课程正在播放时，右下角控制板（在课程叠加之上）显示 上一页 / 下一页 / 停止 以及 **自由 / 拉取** 分段控件。控制板跟随可视视口（并向好友栏左侧偏移），使四个控件都留在屏幕上；矮窗口切换为两行布局。

- 上一页/下一页先走完当前幻灯片上剩余的标记点击，再切换幻灯片。下一张幻灯片从标记 1 开始；上一张幻灯片停在其最后一个标记（`services/features/training/play_advance.py`）。
- 停止 结束 Redis 会话。客户端留在当前页面；跟随不会导航或打开/关闭弹窗，并跳过画布未保存离开提示。
- **自由** 以 `pull_users: false` 保持会话 live，教师留在原地并可工作。**拉取** 设置 `pull_users: true` 并强制把所有人导航到当前幻灯片（下一页 / play 也使用）。再次点按 拉取 会再次拉取。
- 构建器预览在本地使用同一控制板（`advancePlayCursor`），不访问 Redis。备注栏向左偏移（`training-notes--pad`），以免被控制板挡住。

## 手机讲师遥控

`/m/training` 是会话主持人的横屏翻页器。平台负责人在 `/m` 上看到 校本培训 卡片。手机不会开始或播放课程 — 桌面 `/training` 仍负责武装房间并点击课程。

遥控在挂载、`pageshow` 以及标签页变为可见时，通过 `GET /api/training/sessions/active`（讲师指针，无 `org_id`）水合，然后设置 `leadingOrgId`，使 SSE / command 使用所主持的学校。平台负责人立即打开 `/events`：在知道学校之前，流是用户唤醒通道，因此桌面 Start 无需轮询即可门铃通知手机。设置 `leadingOrgId` 之后，客户端切换到组织通道。所有者在线状态是 SSE/watch 租约；页面在变为可见时 POST 一次 `/heartbeat`。教师活动心跳不从 `/m/training` 发出。标签页再次可见时会重新请求 Wake Lock。

当主持人位于 `/m/training`（或任何 `/m/*` 页面）时，跟随会应用快照，但不会导航手机。教师仍会被强制导航。桌面控制板、好友栏、备注、课程叠加和焦点环在每条移动路由上都关闭（`shouldHideTrainingDesktopChrome`）。好友栏在隐藏时仍发送所有者心跳，因此离开遥控去 `/m` 不会丢掉房间。移动外壳保留其页头（首页 + 校本培训）。三列分别是控件（堆叠的播放控制板）、在线列表（不可跳转），以及作为提词器的讲者备注（在 seq / step 时滚动复位）。竖屏显示旋转提示。停止使用页内确认。不是主持人的另一位负责人看到等待 / 他人消息，而不是操控按钮。停止之后，遥控回到等待。

## ESP32 讲师遥控

1.85C Super 磁贴 **校本培训**（`com.mindgraph.training`）是主持 + 翻页器。它不使用 SSE。鉴权与 Kitty 相同：刷机时的 `mgat_` + `X-MG-Account`。

应用在前台时持有 `/api/ws/training-remote`。在 `training_remote:user:{id}:wake` / `training_remote:org:{id}:wake` 上的 Redis PUBLISH 推送 HUD 快照；`GET /sessions/active` 仅用于重连水合。打开的套接字刷新所有者租约（没有 15 秒 POST 心跳）。播放控制板 POST `/step`（`delta` ±1）和 `/free`（`锁定` 是 `{"free":false}`，`自由` 是 `{"free":true}`）。停止（控制板或红色主持块）先确认，然后 `POST .../end`。360 表盘是圆形拼图：上一 | 下一 共享一条带，停止 是完整一段，锁定 | 自由 共享下带，底部月牙是学校 + 绿色 **开始** / 红色 **停止**。状态使用与 Kitty 相同的绿 / 橙圆盘。绿色 **开始** 是带 `/orgs/{id}/ready` 的 `confirm_teacher_total` 的 `POST /sessions`（仅武装）；房间武装之后选择课程是 `POST .../play`。首页列表是 `GET /orgs` 然后 `GET /courses`。只有一所可主持学校时会自动选中。暂停、恢复、接管、名单和备注不出现在 360 表盘上。滑回主页（Super 暂停/停止）会在遥控线程上用 `POST .../end` 结束自己拥有的房间，然后断开套接字，以便 Kitty 保留 RAM。只是在观看的学校保持不动。重新打开磁贴会开始新的遥控循环；它不会恢复已结束的房间。

## 代理

[production_security_deploy.md](production_security_deploy.md) 中现有的 `/api` `proxy_read_timeout 300s` 和 `proxy_buffering off` 覆盖此流，只要 keepalive 持续即可。

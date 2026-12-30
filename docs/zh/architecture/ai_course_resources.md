# 互动网页

**中文** · [English](../../architecture/ai_course_resources.md)

WorkBuddy 做好 HTML 后，`save_course_resource` 一步写入 **我的作品库 → 互动网页**。教师也可以用资料库的 **上传** 控件手动上传 zip、文件夹或 HTML，写入同一行。MindGraph 将文件解包到私有 COS（COS 关闭时则到本地磁盘），并在教师正在使用的主机上给出分享链接，例如 `https://yannan.mindspringedu.com/c/{token}` 或 `https://test.mindspringedu.com/c/{token}`。公开分享链接省略进程绑定端口 `:9527`。WorkBuddy 返回的 `share_url` 就是这条链接。

持有该链接的任意已登录 MindGraph 账号都可以打开。应用主机要求登录，然后将查看者交给专用课程主机，使上传的 JavaScript 无法读取 MindGraph 登录 Cookie。生产使用 `course.mindspringedu.com`。测试服务器（`ENVIRONMENT=test`，`https://test.mindspringedu.com`）使用 `course-test.mindspringedu.com`。本地开发使用 `course.localhost` 并保留 `:9527`。

## 上传格式

- 根目录或一个顶层文件夹中包含 `index.html` 的 `.zip`，以及相对路径的 CSS、JS、图片、字体、`wasm`，以及可选的 `.sqlite` / `.db`
- 或具有相同布局的文件夹。资料库会在浏览器中打包该文件夹
- 或单个 `.html` / `.htm`，存储为仅含 `index.html` 的单文件站点

一个 **上传** 控件接受这三种形态。Zip 与文件夹包会跳过笔记、隐藏文件以及其他未使用的类型。SQLite 是该站点内的一个文件。浏览器页面会获取它。MindGraph 不会在服务器上打开或查询该数据库。

限制：zip 50 MB，解包后 80 MB，400 个文件。Zip-slip 路径、嵌套 zip，以及可执行文件或服务器脚本会被拒绝。

解包后的 HTML、CSS、JS 和资源计入学校的 **资源空间**。总量取已保存的解包大小，若 COS 对象更大则取 COS 大小。

## 访问

- 上传、重命名、替换、删除、复制链接：所有者，在我的作品库中
- WorkBuddy：`save_course_resource` 写入与 **上传** 相同的资料库行。返回的 `share_url` 就是 **复制链接**。`share_expire` 和 `share_max_viewers` 使用该弹窗的同一组选项。未传入这些字段时，`share_course_resource` 保留剩余有效期和查看人数上限。`open_url` 只在 WorkBuddy 浏览器里打开页面。用户要互动图示而不是图片时，WorkBuddy 复制已去掉图库的教师版画布页，替换启动 spec，再保存。
- 新上传默认 1 天分享有效期。复制链接会打开有效期与独立查看者上限的弹窗。有效期为 1 天、7 天、30 天或永不。不改这些控件直接复制会保留剩余有效期。查看者上限默认为不限制。查看者上限统计所有者以外的已登录账号
- 打开：持有该链接的任意已登录 MindGraph 账号，直到链接过期或查看者上限已满
- 未登录访客会看到全页门禁：页面背景透明，浅色 50% 遮罩，以及一条持续到他们登录为止的 toast。toast 会上下跳动，边框上有一圈流动高亮。文案跟随应用写入的 `mg_ui_language` Cookie，默认简体中文。登录后回到 `/c/{token}`，然后走同一交接
- 过期链接或已满的查看者上限会显示同样的门禁和对应 toast
- 课程主机 Cookie `mg_course` 不是 MindGraph 的 `access_token`
- 打开 `/c/{token}` 会检查有效期和查看者上限。课程主机首次为该账号提供文件时，会记录该独立查看者
- 已登录打开会向课程主机 POST 一次性票据。票据不会放进 URL
- `/c/{token}` 交接使用 `Referrer-Policy: strict-origin-when-cross-origin`，使该表单 POST 保留真实 `Origin`。`no-referrer` 会发送 `Origin: null`，`/enter` 会拒绝该票据
- 登录后，`/c/{token}` 是一次完整文档加载，以便后端交接运行
- 课程主机 `POST /enter` 仅接受来自允许的 MindGraph、学校或本地应用源的该票据
- 登录与返回 URL 只接受 MindGraph、学校或本地应用主机
- 课程主机页面不能使用麦克风
- MindGraph 登出会撤销课程主机会话
- COS 桶保持私有。课程主机流式传输每个文件。浏览器不需要公开的 COS URL

`FEATURE_AI_COURSE_RESOURCE` 默认关闭。资料库页签、`/api/my-library/course-resources` 和 `/c/{token}` 在打开之前保持隐藏。

## 运维说明

- 将 `course.mindspringedu.com` 指向与 `www` 相同的 MindGraph 进程（CNAME 或现有的 `*.mindspringedu.com` 代理）。传递 `Host $host`。
- 在测试服务器上，将 `course-test.mindspringedu.com` 指向测试进程。公开重定向和分享链接留在这些主机上，并省略 `:9527`。
- 通配符证书 `*.mindspringedu.com` 已经覆盖 `course` 和 `course-test`。
- `course`、`course-test` 和 `course-staging` 是保留的学校 slug，不能成为学校站点。
- 若设置了 `ALLOWED_HOSTS`，`*.mindspringedu.com` 已经接受课程主机。本地默认主机是 `course.localhost`。
- 在测试和生产上设置 `ALLOWED_HOSTS`，使伪造的 `Host` 不能成为登录或返回 URL。
- 保持 COS 桶私有。不要启用 COS 网站托管或公开读 ACL。
- 每个课程共享 `course.mindspringedu.com` 源，因此 IndexedDB 和 `localStorage` 是源级范围。页面应对键做命名空间。
- 仅画布教师页由 `frontend/` 下的 `npm run build:teacher-canvas-html` 生成（`dist-teacher-canvas/mindgraph-canvas.html`）。完整教师版用 `npm run build:teacher-html`。这两次构建会把 `examples/mindgraph-canvas.html` 和 `mindgraph-teacher.html` 复制进 `openclaw/skills/mindgraph/`。技能包打包该文件夹。这些 HTML 副本不入库。

Schema：Alembic `0214`（`library_course_resources`），`0215`（分享有效期、查看者上限、`library_course_resource_viewers`）。

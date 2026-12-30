# Interactive pages

**English** · [中文](../zh/architecture/ai_course_resources.md)

WorkBuddy makes the HTML and `save_course_resource` uploads it into **我的作品库 → 互动网页** in one step. The library **上传** control writes the same row when the teacher uploads a zip, folder, or HTML file by hand. MindGraph unpacks the files onto private COS (or local disk when COS is off) and gives a share link on the host the teacher is using, such as `https://yannan.mindspringedu.com/c/{token}` or `https://test.mindspringedu.com/c/{token}`. Public share links omit the process bind port `:9527`. `share_url` from WorkBuddy is that same link.

Any signed-in MindGraph account that has the link can open it. The app host requires login, then hands the viewer to the dedicated course host so uploaded JavaScript cannot read MindGraph login cookies. Production uses `course.mindspringedu.com`. The test server (`ENVIRONMENT=test`, `https://test.mindspringedu.com`) uses `course-test.mindspringedu.com`. Local development uses `course.localhost` and keeps `:9527`.

## Upload format

- A `.zip` whose root, or one top-level folder, contains `index.html`, plus relative CSS, JS, images, fonts, `wasm`, and optional `.sqlite` / `.db`
- Or a folder with the same layout. The library packs that folder in the browser
- Or a single `.html` / `.htm`, stored as a one-file site with `index.html`

One **上传** control accepts those three shapes. Zip and folder packages skip notes, hidden files, and other unused types. SQLite is a file inside that site. The browser page fetches it. MindGraph does not open or query the database on the server.

Limits: 50 MB zip, 80 MB unpacked, 400 files. Zip-slip paths, nested zips, and executables or server scripts are rejected.

Unpacked HTML, CSS, JS, and assets count toward the school's 资源空间. The total uses the stored unpacked size, or the COS object sizes when those are larger.

## Access

- Upload, rename, replace, delete, copy link: the owner, in 我的作品库
- WorkBuddy: `save_course_resource` writes the same library row as 上传. The returned `share_url` is the 复制链接. `share_expire` and `share_max_viewers` use the same presets as that dialog. `share_course_resource` keeps the remaining expiry and viewer cap unless those fields are passed. `open_url` only opens the page in the WorkBuddy browser. For an interactive diagram instead of a PNG, WorkBuddy copies the canvas-only teacher handout, replaces the boot spec, and saves the page.
- New uploads start with a 1-day share expiry. Copy link opens a modal for expiry and a unique-viewer cap. Expiry is 1 day, 7 days, 30 days, or never. Copying without changing those controls keeps the remaining expiry. The viewer cap defaults to no limit. The viewer cap counts signed-in accounts other than the owner
- Open: any signed-in MindGraph account that has the link, until the link expires or the viewer cap is full
- Unsigned visitors see a full-page gate with a transparent page background, a light 50% overlay, and a toast that stays until they sign in. The toast jumps and a highlight travels around its border. Copy follows the `mg_ui_language` cookie from the app, and defaults to Simplified Chinese. Login returns to `/c/{token}`, then the same handoff
- An expired link or a full viewer cap shows the same gate with a matching toast
- The course-host cookie `mg_course` is not the MindGraph `access_token`
- Opening `/c/{token}` checks expiry and the viewer cap. The unique viewer is recorded when the course host first serves a file for that account
- A signed-in open POSTs a one-time ticket to the course host. The ticket is not placed in the URL
- The `/c/{token}` handoff uses `Referrer-Policy: strict-origin-when-cross-origin` so that form POST keeps a real `Origin`. `no-referrer` would send `Origin: null` and `/enter` would reject the ticket
- After login, `/c/{token}` is a full document load so the backend handoff runs
- Course-host `POST /enter` accepts that ticket only from an allowed MindGraph, school, or local app origin
- Login and return URLs accept only MindGraph, school, or local app hosts
- Course-host pages cannot use the microphone
- MindGraph logout revokes the course-host session
- The COS bucket stays private. The course host streams each file. Browsers do not need a public COS URL

`FEATURE_AI_COURSE_RESOURCE` defaults off. The library tab, `/api/my-library/course-resources`, and `/c/{token}` stay hidden until it is on.

## Operator notes

- Point `course.mindspringedu.com` at the same MindGraph process as `www` (CNAME or the existing `*.mindspringedu.com` proxy). Pass `Host $host`.
- On the test server, point `course-test.mindspringedu.com` at the test process. Public redirects and share links stay on those hosts and omit `:9527`.
- The wildcard certificate `*.mindspringedu.com` already covers `course` and `course-test`.
- `course`, `course-test`, and `course-staging` are reserved school slugs and cannot become a school site.
- If `ALLOWED_HOSTS` is set, `*.mindspringedu.com` already accepts the course host. Local default host is `course.localhost`.
- Set `ALLOWED_HOSTS` on test and production so a forged `Host` cannot become a login or return URL.
- Keep the COS bucket private. Do not enable COS website hosting or a public-read ACL.
- Every course shares the `course.mindspringedu.com` origin, so IndexedDB and `localStorage` are origin-wide. Pages should namespace keys.
- Canvas-only teacher HTML comes from `npm run build:teacher-canvas-html` in `frontend/` (`dist-teacher-canvas/mindgraph-canvas.html`). The full handout is `npm run build:teacher-html`. Those builds copy `examples/mindgraph-canvas.html` and `mindgraph-teacher.html` into `openclaw/skills/mindgraph/`. The skill zip packs that folder. The HTML copies are not committed.

Schema: Alembic `0214` (`library_course_resources`), `0215` (share expiry, viewer cap, `library_course_resource_viewers`).

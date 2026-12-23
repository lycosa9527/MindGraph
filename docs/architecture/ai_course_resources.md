# AI course resources

Teachers upload a WorkBuddy site into **我的成果库 → AI课程资源**. MindGraph unpacks the files onto private COS (or local disk when COS is off) and gives a share link on the host the teacher is using, such as `https://yannan.mindspringedu.com/c/{token}`.

Any signed-in MindGraph account that has the link can open it. The app host requires login, then hands the viewer to `course.mindspringedu.com` so uploaded JavaScript cannot read MindGraph login cookies.

## Upload format

- A `.zip` whose root, or one top-level folder, contains `index.html`, plus relative CSS, JS, images, fonts, `wasm`, and optional `.sqlite` / `.db`
- Or a single `.html` / `.htm`, stored as a one-file site with `index.html`

SQLite is a file inside that site. The browser page fetches it. MindGraph does not open or query the database on the server.

Limits: 50 MB zip, 80 MB unpacked, 400 files. Zip-slip paths, nested zips, and executables or server scripts are rejected.

## Access

- Upload, rename, replace, delete, copy link: the owner, in 我的成果库
- Open: any signed-in MindGraph account that has the link
- Unsigned visitors go to `/auth?redirect=/c/{token}`, then continue the same handoff
- The course-host cookie `mg_course` is not the MindGraph `access_token`
- The COS bucket stays private. The course host streams each file. Browsers do not need a public COS URL

`FEATURE_AI_COURSE_RESOURCE` defaults off. The library tab, `/api/library-course-resources`, and `/c/{token}` stay hidden until it is on.

## Operator notes

- Point `course.mindspringedu.com` at the same MindGraph process as `www` (CNAME or the existing `*.mindspringedu.com` proxy). Pass `Host $host`.
- The wildcard certificate `*.mindspringedu.com` already covers `course`.
- `course` is a reserved school slug and cannot become a school site.
- If `ALLOWED_HOSTS` is set, `*.mindspringedu.com` already accepts `course`. Local default host is `course.localhost`.
- Keep the COS bucket private. Do not enable COS website hosting or a public-read ACL.
- Every course shares the `course.mindspringedu.com` origin, so IndexedDB and `localStorage` are origin-wide. Pages should namespace keys.

Schema: Alembic `0214` (`library_course_resources`).

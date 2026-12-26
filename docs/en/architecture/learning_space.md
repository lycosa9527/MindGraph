# Learning space (学习空间)

**English** · [中文](../../architecture/learning_space.md)

Learning space is a classroom diagram-homework system. Admin enables pilot teachers, creates classes, and imports students. Teachers assign homework and review it. Students (or existing training-class accounts) complete the work on the canvas and submit it.

**Switch:** `FEATURE_STUDENT_LEARNING_SPACE` (on by default). Admin panel (管理面板) → Features (功能). Route prefix `/api/learning-space` (404 when off).  
**Entry:** desktop `/learning-space`, mobile `/m/learning-space`.  
**Admin:** Admin panel → Learning space (学习空间) (subpages: Pilot teachers (试点教师) / Class management (班级管理) / Student management (学生管理)). Super admin (超级管理员), teaching researcher (教研员), expert (专家), and school admin (学校管理员) hold `tab.learning_space.view` / `.edit` and can create classes within their panel scope (school admin: own organization only; expert: invited schools only).

```mermaid
flowchart TB
  Admin[Admin: pilots + create class + import]
  Teach[Teacher: assign homework]
  Open[Learner: open canvas and do homework]
  Submit[Submit snapshot]
  Review[Teacher/assistant: review return like pin]
  Wall[Class work wall / My work]

  Admin --> Teach
  Admin --> Open
  Teach --> Open --> Submit --> Review --> Wall
```

---

## Roles

| Identity | How it is created | Sign-in | Do homework | Review | Assign homework |
|---|---|---|---|---|---|
| Class student (班级学生) | Admin “Import students” (导入学生) creates `role=student` | Class code + name + password | Yes | No | No |
| Imported learner (导入学员) | “Import existing accounts” (导入已有帐号) writes membership `learner` | Original phone / email | Yes | No | No |
| Assistant (助教) | Edit class → Add assistant (添加助教), `assistant` | Original account | No (this class) | Yes | Yes (this class; can delete only homework they published) |
| Class teacher (任课教师) | Pilot enabled, and `teacher_user_id` of this class | Original account | No (unless a learner in another class) | Yes | Yes |
| Super admin (超级管理员) | Platform account | Original account | — | Can view and review homework in every class (assign/delete are not opened by the super-admin identity) | Enter Learning space from the sidebar; see every class, assignment, and submission; can create classes and import rosters inside the product shell |
| Teaching researcher / school admin (教研员 / 学校管理员) | Platform or school account | Original account | — | No (unless also this class’s teacher/assistant) | When `can_manage_classes` is true, create classes and import rosters inside the product shell (does not jump to `/admin`); school admin: own organization only |
| Expert (专家) | Platform account (invited schools) | Original account | — | No (unless also this class’s teacher/assistant) | Create classes and import students **only** in Admin panel → Learning space; the product shell does not show create-class/import entry points (invited-school RLS matches the panel) |

The class-student sidebar **keeps only** MindGraph and Learning space. If the switch fails briefly, students can still enter Learning space; other identities need the switch on.

The same person can be a pilot teacher in one class and an imported learner in another: the top bar switches “Review / Do homework” (批改 / 做作业).

---

## Admin

Enable pilots first, then create classes and import people.

### Pilot teachers

Search registered accounts (students excluded; can filter by school) → “Make pilot” (设为试点). The account must already be bound to an organization. Can enable / disable / delete. After disable, Learning space no longer appears in that teacher’s sidebar; class data is kept.

### Classes

Creating a class auto-generates a class code (4–16 alphanumeric characters, ambiguous characters avoided). Can rename, change the student cap (default 60), change the class code, disable/enable, and rotate the class code (the old code stops working immediately). After disable, students in that class cannot sign in with the class code, and signed-in sessions are kicked.

List columns: class name, class code, teacher, headcount, **assignment count** (作业次数) (published, drafts excluded), **submission count** (提交份数) (status submitted), status.

Headcount = class students + imported learners; **assistants do not count toward the cap**.

### Import students (new accounts)

One name per line → preview the initial password (pinyin initials of the name + `123`) → import.

- Writes `role=student`, `learning_class_id` pointing at this class, organization = class organization.
- Synthetic email `s{class}.{id}@student.learning.local`.
- `must_change_password=true`; the first visit must change the password before homework can open.
- Names are unique within a class. Failure codes: `empty_name`, `duplicate_name_in_file`, `duplicate_name_in_class`, `class_full`.

Sign-in: `POST /api/auth/login/student` (class code + name + password + captcha).

### Import existing accounts (training classes)

Does not change `users.role` or organization. A trial account stays a trial account after import; Learning space appears in the sidebar, and homework can be completed.

One phone number per line. Match: as-is → digits only → unique last-11-digit hit.

Failure codes: `not_found`, `classroom_student`, `is_class_teacher`, `already_member`, `already_assistant`, `class_full`.

### Assistants

Edit the class and add by phone number. Can publish homework and review homework. Cannot reset class-student passwords, and cannot delete homework published by someone else. Setting a learner in this class as assistant upgrades membership from `learner` to `assistant`.

### View details

Roster: ID, name, identity (class student / imported learner / assistant), organization/school, phone, temporary password, must change password. The temporary password is shown to the class teacher and admins only while the student has not yet changed it; assistants cannot see it. A password the student set themselves is kept only as a hash. Can reset class-student passwords and export CSV.

---

## Teacher side

Tabs: Dashboard (工作台), Assignments (作业), Classes (班级).

- **Dashboard:** summaries such as pending review, not submitted, and in-progress assignments; assign entry (class teacher and assistant).
- **Assignments:** list, filter, open the submission wall, review.
- **Classes:** roster, class code (for student sign-in). Supports “Remove from class” (移出班级). After removal, a class-student account has `learning_class_id` cleared; an imported learner has the `learning_class_memberships` row deleted; neither can access the Learning space product module again.
- **Create class and import in the product shell (`can_manage_classes`):** super admin, teaching researcher, and school admin can operate directly in the teacher shell and no longer jump to the admin panel. Click “Create class” (创建班级) in the page header or the empty class state to open an in-page modal (`LearningSpaceCreateClassModal`, reusing `POST /admin/classes` and the pilot-teacher list). After a class is selected, click “Import students” (导入学生) in the roster area to open `LearningSpaceImportStudentsModal` (reusing the admin-panel import preview/commit APIs). Pilot teachers do not have `can_manage_classes` and do not see those buttons. Experts still create classes and import only on the Admin panel Learning space subpages.
- **Student management:** Admin panel → Learning space → Student management. View class students and imported learners across classes; supports filter, remove, and reset class-student passwords. Class-student accounts (`role=student`) are excluded from User management (用户管理) stats and the default list.

### Assign homework

Choose class, title, requirements, and due time; late submit is optional. The due date is shown on the learner assignment list (`remind_24h` is kept as a field only and does not send a push).

Attachments: instruction images (at most 6), template diagram (library or `.mg`), extra reference diagrams.

**How should students use this diagram?** (这份图示怎么用) (stored in `ai_permissions.template_role`):

| Value | When the student opens it |
|---|---|
| `scaffold` | Copy the teacher diagram as the working canvas (recommended for worksheets) |
| `reference` | Blank diagram of the same type; the teacher diagram is reference only |
| `none` | No teacher template; start on a blank canvas |

Can save as **draft** (students cannot see it) or **publish** immediately. Deleting an assignment cascade-deletes submissions and cannot be undone.

### AI permissions

Master switch `ai_assist`. Fine items: topic generate, file generate, web generate, voice summary, brainstorm, conversational diagram edit, subgraph, node explain, thinking classroom. Unchecked capabilities are blocked on the assignment canvas on both frontend and backend.

Evaluation dimensions can also be configured (for example understand, apply, evaluate, innovate); review scores by dimension.

### Review

Submission status: `draft` (in progress) → `submitted` (submitted) → `returned` (returned for revision; the student can submit again).

Can score, comment, like, pin, extend the deadline per person, and return. The work wall sorts by pin first, then by submit time. Assistants and class teachers can both review.

### Present work

The class teacher and assistants open Present work (作品展示) from the title row of an assignment’s “Submitted work wall” (已提交作品墙). The roster, order, split ratio, carousel interval, and whether playback is running stay only on this open page and are not written to the assignment. Diagrams continue to use the submission preview API, view-only. Compare fills the right side by the number of works; Sequence and Carousel page at the left and right edges of the canvas. The student side has no such entry. Pin still affects only work-wall order.

### Teacher preview of the student side

On the **Classes** tab, click “Preview student view” (预览学生端): reuse the real learner shell (Home / Class assignments / My portfolio), adapting this class’s teacher assignment list into the learner view. Layout follows the teacher’s current entry (desktop `/learning-space` or mobile `/m/learning-space`); there is no “desktop + mobile” dual preview or manual switch. Preview is read-only — cannot open a writable assignment canvas, cannot submit; the portfolio shows preview empty-state copy. Esc or “Exit preview” (退出预览) returns to the teacher Classes page. Does not impersonate a real student, and does not load classmates’ work wall. The assignment list is fetched when entering preview; after publishing a new assignment, exit and re-enter (or refresh) to see it.

---

## Learner side

Tabs: Home (首页), Class assignments (班级作业), My work (我的作品).

1. Class student changes password (if needed).
2. Read assignment requirements (instructions, images, template/reference diagram).
3. **Do homework** (去做作业) → canvas `?assignmentId=&diagramId=`.
4. Filename is locked to `{name}_{assignment title}`.
5. After auto-save, bind the draft diagram to that assignment (re-entering opens the **latest draft**, not an older diagram).
6. After submit, the teacher can see it; after return, the student can keep editing and submit again.

When the assignment is past due and late submit is not allowed, it can no longer be edited or submitted again.

---

## Assignment canvas

```mermaid
sequenceDiagram
  participant U as Learner
  participant API as /api/learning-space
  participant C as Canvas

  U->>API: POST /student/assignments/{id}/open
  API-->>U: assignment + diagram_id
  U->>C: /canvas or /m/canvas ?assignmentId=&diagramId=
  C->>API: GET /ai-permissions/{id}
  Note over C: Bind the draft only after hydration finishes
  C->>API: POST .../draft (auto-save)
  U->>API: POST .../submit
```

Canvas top bar: “Back to Learning space” (返回学习空间). AI is constrained by assignment permissions. The assignment filename in the top bar is not overwritten before draft hydration finishes, so it is not bound to an empty diagram.

---

## Data

Migrations: `0121` main tables and student fields → `0122` instruction images → `0123` review fields → `0124` membership → `0125` per-school RLS + assignment/submission/membership `organization_id` → `0126` admin panel isolated by readable schools (does not include panel-legacy whole-school visibility) → `0127` learner/assistant JOIN columns limited to this table → `0147` submission reviewer `reviewed_by`.

| Table | Role |
|---|---|
| `learning_pilot_teachers` | Pilot grant (one row per user) |
| `learning_classes` | Class, class code, class teacher, student cap |
| `learning_assignments` | Assignment, template diagram id, `ai_permissions`, `instruction_images` |
| `learning_submissions` | One row per person per assignment: draft diagram, submit snapshot, review |
| `learning_class_memberships` | Existing accounts: `learner` / `assistant` |

Class students rely only on `users.learning_class_id` + `role=student` and **do not write** membership.  
Class status: `active` / `archived`. Assignment: `draft` / `active` / `closed`.

RLS: isolated by school. `rls_org_visible(organization_id)`, plus fallbacks for class teacher / class student / membership participants (imported learners and assistants may have an account organization different from the class). System mode is used for cross-school operations such as looking up a class by class code at sign-in and unique class codes in admin. The admin panel no longer lets “any signed-in user / any panel” see the whole database. When a super admin calls Learning space product APIs, the session is raised to panel global read, so they can see classes, assignments, and submissions across schools; teaching researchers, experts, and school admins stay isolated by the signed-in user on product APIs.

Instruction images: bytes go to Tencent Cloud COS (`COS_LEARNING_SPACE_*`); the database stores only an `lsimg:` short reference. Only when COS is not configured do they land locally in `static/learning_space/images/`. Download goes through `/api/learning-space/instruction-images/{assignment_id}/{index}` (after auth, 302 to a COS presigned URL; arbitrary http destinations are rejected). When the same reference is shared by several assignments, deleting one does not delete the COS object. `.mg` still resolves to a teacher-library diagram and does not occupy server disk. COS should set a lifecycle on that prefix to clean uploads that were never bound to an assignment.

Diagram thumbnails (assignment wall, template card, reference-diagram card) also go to COS; the database keeps only `lsimg:`. List APIs return `/api/learning-space/thumbnails/...`. Cards show only this image; opening one then mounts a read-only canvas (select, pan, zoom). When assigning homework, both the template diagram and reference diagrams read thumbnails from the teacher library and then upload (a client reference-diagram thumbnail longer than 80,000 characters is not put in the request body). Old rows backfill on the next read of the assignment or submission; if a reference diagram is already empty in the database, the original is requested from the teacher library once more.

---

## API (`/api/learning-space`)

**Admin:** search teachers; pilot CRUD; class CRUD / rotate code; import students and existing accounts (both include preview); roster; reset class-student passwords.

**Teacher:** class list (includes assistant classes + `can_publish`; super admin sees every class, with headcount aggregated in one pass); roster; assign/delete homework; assignment and submission lists. `GET /teacher/assignments` returns only status, due time, and submission count for the board; opening a class still uses the class-assignment API (includes diagrams). Return / extend / review; submission preview; template preview. Super-admin product APIs use panel global read.

**Learner:** assignment list, class work wall, open assignment, bind draft, submit; class-student password change.

**Shared:** `GET /me/context` (`role`, `can_learn`, `can_review`, `can_publish`, `can_manage_classes`). `can_manage_classes` comes from `tab.learning_space.edit` (super admin, teaching researcher, expert, and school admin are all true at the API layer); product-shell create-class/import buttons are hidden for experts; other identities with permission use in-page modals and call the same admin routes as the admin panel (panel RLS unchanged). Pilot teachers have only `can_publish` / `can_review`. Teacher business APIs use signed-in-user RLS and are not raised to system. `GET /ai-permissions/{id}`.

Learner assignment APIs accept both class students and `learner`. Assign and review allow this class’s teacher and assistants. The class teacher can delete this class’s assignments; an assistant can delete only assignments they published. Resetting class-student passwords is still only for the pilot class teacher. Assignment cards carry the publisher’s name; review writes `reviewed_by`, and the card shows the reviewer.

Student sign-in: `POST /api/auth/login/student`.

---

## Main frontend files

| Path | Purpose |
|---|---|
| `pages/LearningSpacePage.vue` | Teacher / learner shell (includes full-shell preview) |
| `components/learningSpace/*` | Assign, requirements, review, status, top bar, student-preview chrome, in-page create-class/import modals |
| `composables/learningSpace/studentPreviewAdapter.ts` | Teacher assignments → learner preview list |
| `components/admin/AdminLearningSpace*.vue` | Admin pilots and classes |
| `utils/learningSpaceApi.ts` | Frontend API |
| `stores/learningSpace.ts` | Teacher/learner shell + preview session gate |
| `stores/learningAssignmentCanvas.ts` | Assignment canvas context |
| `composables/learningSpace/useLearningAiGate.ts` | Canvas AI gate |
| `locales/messages/zh/learningSpace.ts` | Copy (Chinese is the source) |

Backend: `services/learning_space/`, `routers/features/learning_space/`, `models/domain/learning_space.py`.

---

## Constraints

- A class student belongs to one class (`learning_class_id`); names are unique within a class.
- Existing accounts use membership and do not change the platform role.
- Assistants do not occupy the student cap; they can assign and review homework, and cannot reset class-student passwords.
- This class’s teacher cannot also be imported as a learner.
- Drafts are invisible to students (guessing the id still 404s).
- After a class is disabled: class-student sessions are kicked; imported learners keep their original account session, but assignment APIs reject by class status.
- Resetting a class-student password clears cache, kicks signed-in sessions, and issues a new temporary password.
- After the student changes the password, the plaintext password is deleted from the roster and the database. The change-password API is available only while “must change password” is set.
- Return accepts only submitted homework. After a per-person extension, that student sees the extended due time.
- Submitted homework freezes the snapshot; canvas PUT and auto-save no longer change that diagram.
- Deleting an assignment deletes only COS objects that are not referenced by other assignments.
- Switch off: APIs 404; class students still see the Learning space entry.

---

## Go-live checklist

1. Migrate at least to `0147` (`0142` clears plaintext passwords students have already changed; `0147` records the reviewer).
2. Confirm `FEATURE_STUDENT_LEARNING_SPACE` is on (on by default; writing `False` in `.env` still turns it off).
3. In production, turn on `COS_LEARNING_SPACE_ENABLED` and COS credentials so instruction images do not land on local disk.
4. Set pilots → create class → import students and/or existing accounts.
5. Teacher publishes homework (scaffold / reference / attachments / AI).
6. Class student: class-code sign-in → change password → do homework → submit.
7. Imported learner: original-account sign-in → sidebar Learning space → complete homework.
8. Assistants can publish and review, and can delete only homework they published; class-list assignment count and submission count are correct; imported learners show organization/school in details; assignment cards show publisher and reviewer.
9. After a class is disabled, class students cannot continue to sign in; imported learners cannot open that class’s homework.

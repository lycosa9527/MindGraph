# 学习空间

**中文** · [English](../../en/architecture/learning_space.md)

学习空间是面向班级的图示作业系统：后台开通试点教师、建班、导入学生；教师布置作业、批改；学生（或培训班已有帐号）在画布上完成并提交。

**开关：** `FEATURE_STUDENT_LEARNING_SPACE`（默认开）。管理面板 → 功能；路由前缀 `/api/learning-space`（关闭时 404）。  
**入口：** 桌面 `/learning-space`，移动 `/m/learning-space`。  
**管理：** 管理面板 → 学习空间（子页：试点教师 / 班级管理 / 学生管理）。超级管理员、教研员、专家、学校管理员拥有 `tab.learning_space.view` / `.edit`，可在其面板范围内建班（学校管理员仅本组织；专家仅其邀请的学校）。

```mermaid
flowchart TB
  Admin[后台：试点 + 建班 + 导入]
  Teach[教师：布置作业]
  Open[学员：打开画布做作业]
  Submit[提交快照]
  Review[教师/助教：批改 退回 点赞 置顶]
  Wall[班级作品墙 / 我的作品]

  Admin --> Teach
  Admin --> Open
  Teach --> Open --> Submit --> Review --> Wall
```

---

## 角色一览

| 身份 | 如何产生 | 登录 | 做作业 | 批改 | 布置作业 |
|---|---|---|---|---|---|
| 班级学生 | 后台「导入学生」新建 `role=student` | 班级码 + 姓名 + 密码 | 是 | 否 | 否 |
| 导入学员 | 「导入已有帐号」写入 membership `learner` | 原手机号 / 邮箱 | 是 | 否 | 否 |
| 助教 | 编辑班级 → 添加助教，`assistant` | 原帐号 | 否（本班） | 是 | 是（本班；只能删除自己发布的） |
| 任课教师 | 已启用试点，且为本班 `teacher_user_id` | 原帐号 | 否（除非另班学员） | 是 | 是 |
| 超级管理员 | 平台帐号 | 原帐号 | — | 可查看并批改全部班级作业（布置/删除不随超级管理员身份放开） | 侧栏进入学习空间，看到全部班级、作业与提交；可在产品壳页内建班与花名册导入 |
| 教研员 / 学校管理员 | 平台或学校帐号 | 原帐号 | — | 否（除非另是本班教师/助教） | `can_manage_classes` 为真时，产品壳页内建班与花名册导入（不跳转 `/admin`）；学校管理员仅本组织 |
| 专家 | 平台帐号（邀请学校） | 原帐号 | — | 否（除非另是本班教师/助教） | 建班与导入学生**仅**在管理面板 → 学习空间；产品壳不展示建班/导入入口（邀请学校 RLS 与面板一致） |

班级学生侧栏**只保留** MindGraph 与学习空间。开关短暂失效时，学生仍能进学习空间；其它身份需要开关打开。

同一人可以既是某班试点教师、又是另一班导入学员：顶栏切换「批改 / 做作业」。

---

## 后台

先开通试点，再创建班级并导入人员。

### 试点教师

搜索已注册帐号（学生除外，可按学校筛选）→「设为试点」。须已绑定组织。可启用 / 停用 / 删除。停用后该教师侧栏不再出现学习空间；班级数据仍保留。

### 班级

创建时自动生成班级码（4–16 位字母数字，避开易混字符）。可改名、改人数上限（默认 60）、改班级码、停用/开启、轮换班级码（旧码立即失效）。停用后该班学生无法用班级码登录，已登录会话会被踢出。

列表列：班级名、班级码、教师、人数、**作业次数**（已发布、不含草稿）、**提交份数**（状态为已提交）、状态。

人数 = 班级学生 + 导入学员；**助教不计入上限**。

### 导入学生（新建帐号）

每行一个姓名 → 预览初始密码（姓名拼音首字母 + `123`）→ 导入。

- 写入 `role=student`，`learning_class_id` 指向本班，组织 = 班级组织。
- 合成邮箱 `s{class}.{id}@student.learning.local`。
- `must_change_password=true`，首次进入必须改密才能打开作业。
- 同班姓名唯一。失败码：`empty_name`、`duplicate_name_in_file`、`duplicate_name_in_class`、`class_full`。

登录：`POST /api/auth/login/student`（班级码 + 姓名 + 密码 + 验证码）。

### 导入已有帐号（培训班）

不改 `users.role` 和组织。体验版导入后仍是体验版，侧栏出现学习空间，可完成作业。

每行一个手机号。匹配：原样 → 纯数字 → 唯一命中的后 11 位。

失败码：`not_found`、`classroom_student`、`is_class_teacher`、`already_member`、`already_assistant`、`class_full`。

### 助教

编辑班级用手机号添加。可发布作业、批改作业。不能重置班级学生密码，也不能删除他人发布的作业。把本班学员设为助教会把 membership 从 `learner` 升为 `assistant`。

### 查看详情

花名册：ID、姓名、身份（班级学生 / 导入学员 / 助教）、所属组织/学校、手机号、临时密码、需改密。临时密码只在学生还没改密时给任课教师和管理员看，助教看不到。学生自己设的密码只留哈希。可重置班级学生密码、导出 CSV。

---

## 教师端

页签：工作台、作业、班级。

- **工作台：** 待批改、未交、进行中作业等摘要；布置入口（任课教师与助教）。
- **作业：** 列表、筛选、打开提交墙、批改。
- **班级：** 花名册、班级码（给学生登录）。支持「移出班级」；移出后班级学生帐号清空 `learning_class_id`，导入学员删除 `learning_class_memberships` 记录，均无法再访问学习空间产品模块。
- **产品壳建班与导入（`can_manage_classes`）：** 超级管理员、教研员、学校管理员在教师壳内可直接操作，不再跳转管理面板。页头或班级空态点「创建班级」打开页内弹窗（`LearningSpaceCreateClassModal`，复用 `POST /admin/classes` 与试点教师列表）；选中班级后，花名册区点「导入学生」打开 `LearningSpaceImportStudentsModal`（复用管理面板导入 preview/commit API）。试点教师无 `can_manage_classes`，不显示上述按钮。专家仍只在管理面板学习空间子页建班与导入。
- **学生管理：** 管理面板 → 学习空间 → 学生管理。跨班级查看班级学生与导入学员，支持筛选、移出、重置班级学生密码。班级学生帐号（`role=student`）不计入「用户管理」统计与默认列表。

### 布置作业

选班级、标题、要求说明、截止时间；可选迟交。截止日期显示在学员作业列表（`remind_24h` 仅保留字段，不发推送）。

附件：说明图片（最多 6 张）、模板图示（图库或 `.mg`）、额外参考图示。

**这份图示怎么用**（存在 `ai_permissions.template_role`）：

| 取值 | 学生打开时 |
|---|---|
| `scaffold` | 复制教师图为作答底稿（推荐学习单） |
| `reference` | 空白同类型图，教师图仅作参考 |
| `none` | 无教师模板，空白开画 |

可存为 **草稿**（学生看不到）或直接 **发布**。删除作业会级联删除提交，不可恢复。

### AI 权限

总开关 `ai_assist`。细项：主题生成、文件生成、网页生成、语音纪要、头脑风暴、对话改图、子图、节点解释、思维讲堂。未勾选的能力在作业画布上前后端都会拦截。

另可配置评价维度（如理解、应用、评价、创新），批改时按维度打分。

### 批改

提交状态：`draft`（进行中）→ `submitted`（已提交）→ `returned`（退回修改，学生可再交）。

可打分、评语、点赞、置顶、按人延期、退回。作品墙按置顶再按提交时间排序。助教与任课教师均可批改。

### 作品展示

任课教师与助教在某次作业的「已提交作品墙」标题行打开作品展示。名单、顺序、分栏比例、轮播间隔和是否在播都只留在这次打开的页面里，不写入作业。图继续用提交预览接口，只读查看。对比按张数撑满右侧，依次和轮播在画面左右边缘翻页。学生端没有这个入口。置顶仍然只影响作品墙排序。

### 教师预览学生端

在 **班级** 页签点「预览学生端」：复用真实学员壳（首页 / 班级作业 / 我的作品集），用教师侧该班作业列表适配成学员视图。版式跟随教师当前入口（电脑 `/learning-space` 或手机 `/m/learning-space`），不做「电脑+手机」双预览或手动切换。预览只读——不能打开可写作业画布、不能提交；作品集显示预览空态文案。Esc 或「退出预览」回到教师班级页。不冒充真实学生，也不拉同学作品墙。作业列表在进入预览时拉取；发布新作业后需退出再进（或刷新）才会看到。

---

## 学员端

页签：首页、班级作业、我的作品。

1. 班级学生改密（如需要）。
2. 看作业要求（说明、图片、模板/参考图）。
3. **去做作业** → 画布 `?assignmentId=&diagramId=`。
4. 文件名锁定为 `{姓名}_{作业标题}`。
5. 自动保存后把草稿图绑定到该作业（再次进入打开**最新草稿**，不是旧图）。
6. 提交后教师可见；退回后可继续改再交。

已截止且未允许迟交时，不能再改/再交。

---

## 作业画布

```mermaid
sequenceDiagram
  participant U as 学员
  participant API as /api/learning-space
  participant C as 画布

  U->>API: POST /student/assignments/{id}/open
  API-->>U: assignment + diagram_id
  U->>C: /canvas or /m/canvas ?assignmentId=&diagramId=
  C->>API: GET /ai-permissions/{id}
  Note over C: 水合完成后再绑定草稿
  C->>API: POST .../draft（自动保存）
  U->>API: POST .../submit
```

画布顶栏「返回学习空间」。AI 受作业权限约束。顶栏作业文件名在草稿水合完成前不覆盖，避免绑到空图。

---

## 数据

迁移：`0121` 主表与学生字段 → `0122` 说明图片 → `0123` 批改字段 → `0124` membership → `0125` 按学校 RLS + 作业/提交/成员 `organization_id` → `0126` 管理面板按可读学校隔离（不含 panel legacy 全校可见）→ `0127` 学员/助教 JOIN 列限定到本表 → `0147` 提交记录批改人 `reviewed_by`。

| 表 | 作用 |
|---|---|
| `learning_pilot_teachers` | 试点授权（每用户一条） |
| `learning_classes` | 班级、班级码、任课教师、人数上限 |
| `learning_assignments` | 作业、模板图 id、`ai_permissions`、`instruction_images` |
| `learning_submissions` | 每人每作业一条：草稿图、提交快照、批改 |
| `learning_class_memberships` | 已有帐号：`learner` / `assistant` |

班级学生只靠 `users.learning_class_id` + `role=student`，**不写** membership。  
班级状态：`active` / `archived`。作业：`draft` / `active` / `closed`。

RLS：按学校隔离。`rls_org_visible(organization_id)`，外加任课教师 / 班级学生 / membership 参与者回退（导入学员、助教的帐号组织可能与班级不同）。系统模式用于登录按班级码查找、后台唯一班级码等跨校操作。管理面板不再用「任意已登录 / 任意 panel」看完全库。超级管理员调用学习空间产品接口时，会话升为 panel global read，因此能看到各校班级、作业与提交；教研员、专家、学校管理员在产品接口里仍按登录用户隔离。

说明图片：字节进腾讯云 COS（`COS_LEARNING_SPACE_*`），库里只存 `lsimg:` 短引用。COS 未配置时才落本地 `static/learning_space/images/`。下载走 `/api/learning-space/instruction-images/{assignment_id}/{index}`（鉴权后 302 到 COS 预签名，不 302 到任意 http）。同一引用被多份作业共用时，删除一份不会删 COS 对象。`.mg` 仍解析为教师图库图示，不占服务器磁盘。建议 COS 对该前缀设生命周期，清理未绑定作业的上传。

图示缩略图（作业墙、模板卡、参考图卡）同样进 COS，库里只留 `lsimg:`。列表接口给出 `/api/learning-space/thumbnails/...`。卡片只显示这张图；点开后才挂只读画布（选择、平移、缩放）。布置作业时模板图和参考图都从教师图库读取缩略图再上传（客户端超过 8 万字符的参考图缩略图不会进请求体）。旧行在下次读到作业或提交时补传，参考图若库里已空则再向教师图库要一次原图。

---

## API（`/api/learning-space`）

**后台：** 搜索教师；试点 CRUD；班级 CRUD / 轮换码；导入学生与已有帐号（均含 preview）；花名册；重置班级学生密码。

**教师：** 班级列表（含助教班 + `can_publish`；超级管理员为全部班级，人数一次聚合）；花名册；布置/删除作业；作业与提交列表。`GET /teacher/assignments` 只返回看板用的状态、截止时间和提交数，打开某个班仍走班级作业接口（含图示）。退回 / 延期 / 批改；提交预览；模板预览。超级管理员产品接口使用 panel global read。

**学员：** 作业列表、班级作品墙、打开作业、绑定草稿、提交；班级学生改密。

**公共：** `GET /me/context`（`role`、`can_learn`、`can_review`、`can_publish`、`can_manage_classes`）。`can_manage_classes` 来自 `tab.learning_space.edit`（超管、教研员、专家、校管在 API 层均为真）；产品壳建班/导入按钮对专家隐藏，其余有权限身份走页内弹窗并调用管理面板同款 admin 路由（面板 RLS 不变）。试点教师仅有 `can_publish` / `can_review`。教师业务 API 用登录用户 RLS，不提升为 system。`GET /ai-permissions/{id}`。

学员作业接口同时接受班级学生与 `learner`。布置与批改允许本班任课教师和助教。任课教师可删除本班作业；助教只能删除自己发布的作业。重置班级学生密码仍只给试点任课教师。作业卡片带发布人姓名；批改写入 `reviewed_by`，卡片显示批改人。

登录学生：`POST /api/auth/login/student`。

---

## 前端主要文件

| 路径 | 用途 |
|---|---|
| `pages/LearningSpacePage.vue` | 教师 / 学员壳（含预览整壳） |
| `components/learningSpace/*` | 布置、要求、批改、状态、顶栏、学生预览 chrome、页内建班/导入弹窗 |
| `composables/learningSpace/studentPreviewAdapter.ts` | 教师作业 → 学员预览列表 |
| `components/admin/AdminLearningSpace*.vue` | 管理试点与班级 |
| `utils/learningSpaceApi.ts` | 前端 API |
| `stores/learningSpace.ts` | 教师/学员壳 + 预览会话门控 |
| `stores/learningAssignmentCanvas.ts` | 作业画布上下文 |
| `composables/learningSpace/useLearningAiGate.ts` | 画布 AI 门禁 |
| `locales/messages/zh/learningSpace.ts` | 文案（中文为源） |

后端：`services/learning_space/`，`routers/features/learning_space/`，`models/domain/learning_space.py`。

---

## 约束

- 班级学生一人一班（`learning_class_id`），同班姓名唯一。
- 已有帐号用 membership，不改平台角色。
- 助教不占人数，可以布置作业和批改作业，不能重置班级学生密码。
- 本班任课教师不能再导入为学员。
- 草稿对学生不可见（猜 id 也 404）。
- 停用班级后：班级学生会话被踢；导入学员保留原帐号会话，但作业接口按班级状态拒绝。
- 重置班级学生密码会清缓存并踢掉已登录会话，并重新发一份临时密码。
- 学生改密后，明文密码从花名册和数据库里删掉。改密接口只在「必须改密」时可用。
- 退回只接受已提交的作业。按人延期后，这名学生看到的截止时间是延期后的时间。
- 已提交作业冻结快照；画布 PUT 与自动保存不再改该图。
- 删除作业只删没有被其它作业引用的 COS 对象。
- 开关关闭：接口 404；班级学生仍显示学习空间入口。

---

## 上线检查

1. 迁移至少到 `0147`（`0142` 清掉学生已经改过的明文密码；`0147` 记录批改人）。
2. 确认 `FEATURE_STUDENT_LEARNING_SPACE` 为开（默认开；`.env` 里写 `False` 仍会关）。
3. 生产打开 `COS_LEARNING_SPACE_ENABLED` 与 COS 凭证，避免说明图落本地盘。
4. 设试点 → 建班 → 导入学生和/或已有帐号。
5. 教师发布作业（底稿 / 参考 / 附件 / AI）。
6. 班级学生：班级码登录 → 改密 → 做作业 → 提交。
7. 导入学员：原帐号登录 → 侧栏学习空间 → 完成作业。
8. 助教可发布并批改，只能删除自己发布的作业；班级列表作业数与提交数正确；详情里导入学员显示组织/学校；作业卡片能看到发布人和批改人。
9. 停用班级后班级学生无法继续登录；导入学员打不开该班作业。

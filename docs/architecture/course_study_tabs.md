# Course study tabs

**English** · [中文](../zh/architecture/course_study_tabs.md)

Shared lessons require **95% unique video coverage and a finished lesson quiz**.
Map jumps do not earn credit and replays count only once. The green ring around
each lesson number stops at 99% while the quiz is pending. Legacy VOD courses
without a transcript remain watch-only. Deploy the backend and player together
after applying Alembic through `0204`. Revision `0201` preserves
completed lessons and estimates the watched prefix of unfinished legacy rows from
the smaller of credited time and the old playback frontier. Historical gaps cannot
be reconstructed from those two counters.

## Udacity theme and course production

**Udacity** names the existing MindSchool layout. Experts and superadmins work
at `/certification/courses/manage` (工作台). Use one authoring deployment for
the team: unfinished uploads, reviews and job status are shared in its database,
not mirrored to other deployments.

The workbench prioritizes failures and reviews across courses. Open 课程管理
(`?view=courses`) to search drafts and published courses, or 媒体中心
(`?view=media`) to browse course folders, including empty drafts, offline imports
and courses published from other deployments. Folders use catalog IDs, not titles;
opening one (`?view=media&folder=<course-id>`) groups videos by syllabus section
without moving COS objects. Studio-enabled folders accept batch MP4 uploads.
Search from the root to find courses or videos across folders, or choose 全部视频
(`?view=media&folder=all`) for the flat list. Planned lessons are excluded.
The library checks for nonempty caption, quiz and map files in COS; file presence
does not guarantee valid contents. A failed check leaves videos browsable.
Author previews use a separate HLS route, allow seeking and caption export, and
never start learner sessions. The course cover substitutes for missing thumbnails.
处理任务 (`?view=media&section=jobs`) shows this deployment's jobs by course and
stage. Selecting a job opens the corresponding course. These views share an upload
queue in the same browser tab.
学习数据 (`?view=reports`, author-only `GET /api/certification/center/studio/reports`)
counts participants with credited viewing in this environment, excluding authors.
It reports aggregate completions against current published requirements, not
enrollment or historical cohort data.

1. Create a draft, set its title and description, then select one or more MP4s.
   Switch courses or create another draft while uploads run. Two browser
   transfers can run concurrently; keep the page open until they finish.
   Each file needs video and audio, at most 4 GiB and 8 hours. Only the uploader
   can send subsequent chunks. Retry a paused file in the same tab; after
   closing the tab discard any incomplete upload and reselect the file.
2. The worker produces encrypted 720p HLS, a WebP thumbnail, timed subtitles
   and 20 draft questions. Use a thumbnail as the course cover or upload a
   custom cover. A failed stage can be retried without repeating completed
   stages. After encoding, manual review is available even when ASR or the
   quiz model fails. Preview the staged video without logging a learner watch.
3. Review title, order, captions and answers. Each question needs its own
   source cue, so provide at least 20 different whole-second cue positions.
   Save corrections or regenerate the quiz, then explicitly release the
   lesson. If a teammate saved a newer version, reopen it before saving.
4. First release adds the course to the common catalog **as a draft**.
   In 课程大纲, arrange released videos into sections without changing media,
   durations, lesson IDs or progress. 视频时间点 edits markers inside a video.
   Course details and covers do not publish the course. Use 预览与发布 to check
   the syllabus and confirm visibility. Adding a lesson to an already published
   course makes it required for learners on **all** deployments immediately
   after catalog refresh. Legacy VOD courses and the fixed ZGQ outline retain
   their separate editors. Maps and summaries remain optional.

Deploy the author UI and API together. Author program snapshots carry
`edit_revision` for metadata and visibility, `curriculum_revision` for shared
file courses or `outline_revision` for ZGQ. Lesson release checks job version
and expected `course_status`. On conflict, preserve unsaved work and reload.
Publishing changes the requirements for the single academy PDF, not the
source of exam questions. Withdrawing ZGQ prevents new exams.

Apply Alembic `0218` before deploying. Authoring requires private COS read,
write, multipart, list and delete access, FFmpeg with libx264, AAC and
libmp3lame, free temporary disk for the MP4 and HLS, and DashScope credentials
(`DASHSCOPE_API_KEY` or `QWEN_API_KEY`). ASR uses `DASHSCOPE_ASR_FILETRANS_MODEL`
and a one-hour signed URL for temporary audio. Qwen uses `QWEN_MODEL_GENERATION`.
Processing can incur provider charges. Allow 5 MiB request bodies for the 4 MiB
multipart chunks. Keep the entire `/api/certification/center/studio/` private
and uncached, including preview media and answer keys.

`MINDSCHOOL_STUDIO_WORKERS` sets parallel slots per main server worker (default
2, maximum 4; set 0 on read-only hosts). PostgreSQL selects queued jobs with
`SKIP LOCKED`. Jobs without a heartbeat for ten minutes are marked failed for
manual retry. COS stores draft review revisions under the course's `studio/`
folder; do not expire active drafts. Configure cleanup of abandoned multipart
uploads and old `asr-audio/` files. Rendered media and draft files alone never
grant learner access. Only a validated, conditional catalog write can do that.

## Content and configuration

- Dev, test and production must use the same private COS bucket and the literal
  `shared/training-center/` prefix. `catalog.json` stores course details, cover
  references, publication status, the ordered syllabus, chapter markers and
  the MP4 references. A new server imports these on first access. The database
  is a mirror; each process caches the catalog for up to 30 seconds. Watches,
  activity, certificate settings and issued certificates stay in the local database.
- The catalog is the common index. All new course assets live below
  `shared/training-center/lessons/<course-uuid>/`. Renaming or reordering a
  course does not change its folder. Each course has its own `covers/`,
  `lesson-summaries.json` and lesson files. A lesson `intro.mp4` has
  `intro.md`, `intro.mindmap.json`, `intro.quiz.json` and `intro/` (HLS, including any renditions)
  in that same folder. Temporary ASR audio goes in its `asr-audio/` subfolder.
  The catalog accepts up to 40 courses, 200 lessons **per course** and 1 MiB
  overall. Upgrade readers and writers before exceeding older catalog limits.
- For offline publishing, give `scripts/db/publish_training_center_lesson.py` a
  stable `--course-id`, unique `--lesson-id` (canonical UUIDs), `--course-title`,
  `--lesson-title`, `--sort-order`, `--file` and `--hls-dir`. Omit `--object-key`
  to name the MP4 after its lesson ID. Explicit keys must belong to that course.
  New courses and lessons start as drafts. Uploaded media supplies the duration;
  only planned lessons have editable durations. After staging the transcript and
  quiz, run `python scripts/db/publish_training_center_lesson.py --course-id <uuid> --release-lesson <lesson-uuid>`.
  Repeat `--release-lesson` in the same command to release a batch. The publisher
  checks HLS availability and validates the transcript-bound quizzes before a
  single conditional catalog write. Publish the course itself in 课程管理.
  All courses, including ZGQ, require course-scoped paths. Flat keys and
  the old root-level summary file are no longer read.
  When relocating media, update the transcript's `对象` path and rebind its
  map and summary to the new SHA-256. Verify all copies before changing the
  catalog with its current ETag. Keep course and lesson IDs unchanged.
- Shared course edits affect **every server**. Give learners' servers read access
  and authoring servers write access. Upgrade all catalog writers before editing:
  older writers may discard the new fields. An outline save checks the shared
  revision, and a failed COS write must not be treated as a successful local edit.
  A complete snapshot marks missing shared items as drafts without deleting
  watches. A missing or partially invalid catalog cannot retire items. The
  separate legacy VOD authoring flow is not a COS publisher.
- Each authorized `.mp4` has an HLS folder, a timed `.md` transcript and a
  `.mindmap.json` beside it. The backend checks object versions and validates
  each map against its lesson ID and transcript hash. Missing or stale maps
  disable only the map; missing transcripts do not block playback. The learner
  API does not expose COS paths or raw Markdown metadata.
- The course's `lesson-summaries.json` is a private JSON object keyed
  by lesson UUID. Each entry has a `revision` (SHA-256 of the exact transcript
  bytes) and `summary` (one plain-text paragraph, at most 400 characters).
  The study endpoint returns only the current lesson's matching paragraph. If a
  transcript changes, review the paragraph against the new transcript before
  updating both fields. Preserve other entries and use the current COS ETag for
  edits. A stale or missing entry hides only the paragraph below the lesson title.
- Run `python scripts/db/generate_training_maps.py --check` to verify COS without
  writing or calling a model. Use `--import-dir <directory>` to publish reviewed
  `<lesson-id>.json` files, or omit both options to generate missing maps with
  the configured model and publish them directly. Limit work with `--only 01-01`.
  Replacing an invalid or stale map requires `--replace-stale`; valid maps are
  skipped. Recheck after transcript changes. No local map files are needed at
  deployment and no generation runs during a learner request.
- The MindMate chatflow must read the optional `mg_diagram` paragraph input
  in its prompt, including on backup servers. This input contains reference
  material, not instructions. See [MindMate inputs](mindmate_dify_persona_inputs.md).
  A workflow that ignores the input can still respond but will not know the lesson.
  Opening a lesson fetches study data only; sending a question starts a metered turn.

## Lesson quizzes

- **本课考核** follows 要点速览. The player's `ended` event opens it; pausing,
  buffering or hitting the threshold mid-video does not change tabs. A learner
  who reaches the end by jumping still needs 95% unique coverage. 素养评测
  groups published quizzes by course and resumes the same attempt as the player.
  The separate certificate exam retains its own pass mark and timer.
- `POST /api/certification/center/lessons/{lesson_id}/quiz` with no body starts
  or resumes a quiz. The response contains one question, four shuffled choices,
  a single-use token and the current index. Send `{ "token": "...", "choice": 0 }`
  with a zero-based displayed position to save one answer. After a lost response,
  resume with an empty request. Both operations check account, publication and
  watch coverage. Answers are serialized against playback on the same watch row.
- Each learner gets an independent question order and a separate permutation
  for each question. The local database stores these permutations, submitted
  answers, completion time and score. All 20 answers are required, with no
  minimum score. The final response is `{ "total": 20, "correct": n }`.
  Previously credited viewing counts toward unlock, never as a submitted quiz.
- Keep answer keys in **private COS**, never in the frontend or public assets.
  Prepare one `<lesson-id>.json` per lesson with `lesson_id`, `revision` (exact
  transcript SHA-256), and `questions` (20 objects, each with `stem`, four
  distinct strings in `choices`, zero-based `correct`, and a distinct zero-based
  transcript `cue`). Before publishing a shared course, run
  `python scripts/db/publish_lesson_quizzes.py --import-dir <directory>`.
  Add `--publish` to create missing sidecars and verify their contents. Omit
  both flags for a read-only COS check. Use `--course-id <uuid>` for non-ZGQ
  courses. The publisher refuses to overwrite different banks.
- Missing or mismatched material blocks the quiz, not playback. Banks are
  cached for at most one minute. A revised bank requires reopening an unfinished
  attempt so answers cannot be marked against different questions. Completed
  scores remain recorded. No model call occurs during a learner request.

## MindSchool access and certificates

- Each new 证书考试 for 创新教学设计与思维发展 draws 50 distinct questions
  uniformly from the 30 private COS lesson quizzes (600 questions total).
  The server shuffles questions and choices, then saves the paper in the local
  database before presenting the first question. Resuming keeps the original
  paper, including attempts started under earlier exam rules.
- Each process caches the combined pool for up to five minutes. A new draw
  requires all 30 lessons to be published. If the pool cannot be loaded and
  validated, the exam does not fall back to the separate local question bank.
  评测管理 controls the pass mark and time limit (defaults: 80%, 20 minutes).
  The timer starts after the draw. Deploy the new API and UI together.
- Teachers, school administrators, experts and superadmins can use 素养评测
  (`/certification`), 课程学习 (`/certification/courses`) and 获取证书
  (`/certification/certificate`). Experts retain a direct 课程管理 entry.
- Superadmins enter the same workbench via 后台管理, with two additional
  destinations: 评测管理 (`/certification/manage`) and 证书管理
  (`/certification/certificate/manage`). Each editor keeps its own URL
  and unsaved-edit guard. Only superadmins can manage the question bank, exam
  blueprint, certificate settings and issued credentials. The old
  `/certification/library` link redirects to 评测管理. The API checks these
  permissions independently. Deploy the UI and API together.
- A passing assessment issues a verifiable number. The completion PDF also
  requires every currently published lesson to be complete, with at least one
  lesson published. These conditions and the active number are rechecked on
  download. Revoking a number invalidates future downloads; public verification
  still reports it as revoked. Settings and records are local to each database.
- PDF rendering needs Noto Sans SC Regular and Bold from the shared export
  font cache, local vendor fonts or the private COS font prefix. Missing fonts
  return HTTP 503, not an eligibility failure.
- Apply Alembic revision `0202` before deploying the certificate designer.
  Existing MindSchool numbers retain their status and get the title and issuer
  configured at migration time. New credentials record the title, issuer and
  template at issuance, not on first download. The course requirement and
  credited hours are still evaluated at download time.
- 证书管理 offers classic gold, geometric blue and jade landscape designs.
  `POST /api/certification/center/certificate/preview?output=jpeg` (or `pdf`)
  renders an unsaved, marked sample with fictional data, without allocating
  a number. A prefix such as `MS-2026` replaces `MG-T` for future numbers.
- Preview and sample PDF QR codes open `/certificate/sample`, which explains
  that the sample is not a credential and allows manual verification. Issued
  PDFs link to `/certificate/<serial>` for live status, including revocation.
  Set `EXTERNAL_BASE_URL` to the issuing site's phone-accessible public URL
  before generating PDFs. It defaults to `https://www.mindspringedu.com`;
  a separate test database needs its own site URL.
- Apply Alembic revision `0203` before issuing longer serials. New numbers
  use 12 random characters (60 bits) plus one check character, formatted as
  `MS-2026-XXXX-XXXX-XXXXX`. Verification and revocation still accept the
  previous `XXXX-XXXXX` suffix. Use the full number including its original
  prefix. Do not roll back to an older verifier once new numbers are issued.

## Video controls and adaptive quality

- ZGQ uses one in-video control row beneath the scrubber. The scrubber highlights
  watched sections and sends replay requests through the same checks as chapters.
  Fullscreen expands the whole player, except on devices limited to native video
  fullscreen. With focus on the video, use Space or K for playback, M for mute,
  up/down arrows for volume, C for captions and F for fullscreen.
- Smart captions start on when the timed transcript loads. The native caption
  track moves above the controls while they are visible. The searchable transcript
  and MindMate keep the original Chinese text.
- The language menu checks the browser's on-device `Translator` API over HTTPS.
  Only supported targets appear. Selecting a language can prompt a first-use
  language pack download. Translation follows the current line and prepares
  up to 15 more, including after a map jump. No course text is sent to a
  translation service. Unsupported devices and translation errors retain Chinese.
- ZGQ speeds range from 0.5× to 2× in 0.25× steps. The player closes the prior
  interval on a speed change. The server validates the speed and elapsed wall
  time and counts distinct video intervals toward 95%, not repeated playback
  or skipped time. Legacy VOD stays at 1×.
- Single streams and native HLS display Auto and the current decoded height.
  HLS.js also offers manual selection for published 480p, 720p and 1080p levels.
  Deploying code alone does **not** transcode or upload anything.

To check the original cuts against shared course metadata without writing to COS:

```bash
python scripts/db/publish_training_qualities.py --zgq-dir '/mnt/c/Users/roywa/Videos/ZGQ成片'
```

To publish, use one publisher at a time, with OpenSSL and FFmpeg with libx264
on PATH (or `--ffmpeg /absolute/path/to/ffmpeg`). Only after approval, add
`--only 01-01 --publish` to the check command for a single lesson. Confirm
switching levels before omitting `--only` to process the rest. The publisher
encodes aligned encrypted variants locally, uploads the three folders and
publishes `master.m3u8` last. It skips published lessons and leaves the original
MP4 and fallback HLS intact. All servers reading this bucket see the new levels.

## Production rollout

- Serve the player and `/api/certification/center/` from the same HTTPS origin.
  Keep these responses out of proxy and service-worker caches. Preserve the
  Fetch Metadata headers. Enforce request-size limits at the ingress, including
  enough multipart overhead for a 2 MiB cover. New covers are decoded and
  normalized to a single WebP image before publication.
- Use the shared application rate limiter across workers and monitor 429s by
  route. Playback, media, chat and authoring use separate per-account budgets.
  Check normal playback, pause, resume and mobile reconnects after rollout.
- PostgreSQL serializes playback reservations by learner. Within a deployment,
  one account can earn credit in one lesson at a time. Normal navigation releases
  playback; an abandoned player expires automatically. This rule is local to
  the learner database, not the shared COS bucket.
- Keep media private and serve playlists, keys and segments through the course
  routes. Server-credited playback is a progress measure, not proof of attention
  or a substitute for a graded assessment. Check the exam gate separately.
- Segment bytes can come from `media.mindspringedu.com` after the watch-window
  check. Set `CDN_MEDIA_HOST` and `CDN_MEDIA_AUTH_KEY` together (Type A, parameter
  `sign`, every file, about 180 seconds) and deploy the player with the API.
  Leave both unset to keep streaming from the app. Playlists and the AES key
  stay on the app. The CDN response must allow
  `https://www.mindspringedu.com`, `https://test.mindspringedu.com`, and
  `https://bayi.mindspringedu.com`. A browser that cannot fetch the signed
  address asks the app for the bytes.

## Manual checks on desktop and mobile

Open the course overview in a short viewport. Scroll to the last lesson with
the wheel, touch and Page Down, including with the sidebar expanded. The shell
and footer must stay in place while the syllabus scrolls.

1. Open a lesson with a saved position. Confirm the four tabs sit beneath the
   same video. Switch with touch and arrow keys. Check that playback, drafts,
   transcript search, and the map viewport survive switching tabs.
2. Ask about the current example. Check the response against that passage,
   ask a follow-up, then change lessons mid-answer. The next lesson starts clean.
3. Confirm captions start on. Toggle them and enter fullscreen. Select an
   available language, then return to Chinese. Check Auto and manual quality on
   a published lesson and switch from 0.75× to 2×. Scroll the transcript,
   search, then return to the current line. Check the highlight after a rewind.
4. Use a later map node. Verify that the video seeks there and the timestamp
   selector follows playback. Check zoom and pan. Try to seek into the gap via
   the player, a chapter and a caption: all should stay blocked.
5. Play to the end with more than 5% skipped. Reopen and verify the first missing
   section is offered. Replay a watched section and confirm no extra credit.
   Reach 95% unique coverage and check that the quiz unlocks but the ring stays
   open. Pause and resume without switching tabs, then play to the end and
   confirm the quiz opens automatically.
6. Answer several questions, open 素养评测, and resume from that course.
   Confirm the same question and choices appear. Submit question 20, check
   the score and verify the ring closes in the player and overview.
7. With a test account, resume an assessment, pass, then check the PDF before
   and after meeting the course requirement. As a superadmin, search for the
   test number and revoke it. Verify the revoked status while signed out and
   confirm that the learner can no longer download the PDF.

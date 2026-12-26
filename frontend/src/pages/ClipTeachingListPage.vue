<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  Clapperboard,
  Clock3,
  Film,
  MessageSquare,
  Pencil,
  Play,
  Plus,
  Search,
  Trash2,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import '@/components/trainingCenter/courseSpace.css'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type ClipLessonSummary,
  createClipLesson,
  deleteClipLesson,
  listClipLessons,
} from '@/utils/clipTeachingApi'
import { formatClock } from '@/utils/clipTeachingTimeline'

const { t, currentLanguage } = useLanguage()
const notify = useNotifications()
const router = useRouter()
const items = ref<ClipLessonSummary[]>([])
const canManage = ref(false)
const loading = ref(true)
const failed = ref(false)
const busy = ref(false)
const search = ref('')
const createDialog = ref<HTMLDialogElement>()
const title = ref('')
const results = computed(() => {
  const term = search.value.trim().toLocaleLowerCase()
  return items.value.filter((item) =>
    `${item.title} ${item.owner_name}`.toLocaleLowerCase().includes(term)
  )
})

function dateLabel(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(currentLanguage.value)
}

async function load() {
  loading.value = true
  failed.value = false
  try {
    const data = await listClipLessons()
    items.value = data.items
    canManage.value = data.can_manage
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function create() {
  if (!title.value.trim() || busy.value) return
  busy.value = true
  try {
    const lesson = await createClipLesson(title.value.trim())
    createDialog.value?.close()
    await router.push(`/clip-teaching/${lesson.id}/edit`)
  } catch {
    notify.errorKey('clipTeaching.saveFailed')
  } finally {
    busy.value = false
  }
}

async function remove(item: ClipLessonSummary) {
  if (!window.confirm(t('clipTeaching.removeLesson', { title: item.title }))) return
  busy.value = true
  try {
    await deleteClipLesson(item.id)
    items.value = items.value.filter((row) => row.id !== item.id)
  } catch {
    notify.errorKey('clipTeaching.saveFailed')
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div
    class="course-space min-h-0 flex-1"
    data-theme="Udacity"
  >
    <div class="course-shell">
      <header class="course-heading">
        <div>
          <h1><I18nText k="clipTeaching.title" /></h1>
          <p><I18nText k="clipTeaching.libraryIntro" /></p>
        </div>
        <button
          v-if="canManage"
          class="course-action"
          :disabled="busy"
          @click="createDialog?.showModal()"
        >
          <Plus :size="18" /><I18nText k="clipTeaching.newLesson" />
        </button>
      </header>
      <dialog
        v-if="canManage"
        ref="createDialog"
        class="course-panel"
        aria-labelledby="new-lesson"
        @cancel="busy && $event.preventDefault()"
      >
        <form @submit.prevent="create">
          <h2 id="new-lesson"><I18nText k="clipTeaching.newLesson" /></h2>
          <label for="lesson-title"><I18nText k="clipTeaching.editor.lessonTitle" /></label>
          <input
            id="lesson-title"
            v-model="title"
            class="course-input"
            maxlength="200"
            required
            autofocus
            :placeholder="t('clipTeaching.newTitle')"
            :disabled="busy"
          />
          <div class="dialog-actions">
            <button
              type="button"
              :disabled="busy"
              @click="createDialog?.close()"
            >
              <I18nText k="clipTeaching.note.cancel" />
            </button>
            <button
              class="course-action"
              :disabled="busy || !title.trim()"
            >
              <I18nText k="clipTeaching.newLesson" />
            </button>
          </div>
        </form>
      </dialog>
      <div
        v-if="loading"
        class="course-notice"
        role="status"
      >
        <I18nText k="clipTeaching.loading" />
      </div>
      <div
        v-else-if="failed"
        class="course-notice"
        role="alert"
      >
        <I18nText k="clipTeaching.loadFailed" />
        <button
          class="course-action"
          @click="load"
        >
          <I18nText k="clipTeaching.retry" />
        </button>
      </div>
      <template v-else>
        <div
          v-if="items.length"
          class="tools"
        >
          <h2>
            <I18nText
              k="clipTeaching.libraryCount"
              :params="{ n: results.length }"
            />
          </h2>
          <label>
            <Search :size="17" />
            <input
              v-model="search"
              class="course-input"
              type="search"
              :aria-label="t('clipTeaching.search')"
              :placeholder="t('clipTeaching.search')"
            />
          </label>
        </div>
        <div
          v-if="!results.length"
          class="course-panel course-notice"
        >
          <Clapperboard :size="36" />
          <I18nText :k="items.length ? 'clipTeaching.noResults' : 'clipTeaching.emptyLibrary'" />
        </div>
        <div
          v-else
          class="cards"
        >
          <article
            v-for="lesson in results"
            :key="lesson.id"
            class="course-panel"
          >
            <RouterLink :to="`/clip-teaching/${lesson.id}`">
              <div
                class="cover"
                :class="{ pending: !lesson.has_video }"
              >
                <Film :size="24" />
                <span
                  ><I18nText
                    v-if="lesson.has_video"
                    k="clipTeaching.sliceCount"
                    :params="{ n: lesson.slice_count }" /><I18nText
                    v-else
                    k="clipTeaching.awaitingVideo"
                /></span>
                <Play
                  v-if="lesson.has_video"
                  class="play"
                  :size="16"
                  fill="currentColor"
                />
              </div>
              <h3>{{ lesson.title }}</h3>
              <p>
                <template v-if="lesson.owner_name">{{ lesson.owner_name }}</template><I18nText
                  v-else
                  k="clipTeaching.anonymous"
                /><time
                  v-if="lesson.updated_at"
                  :datetime="lesson.updated_at"
                  >{{ dateLabel(lesson.updated_at) }}</time
                >
              </p>
            </RouterLink>
            <footer>
              <span v-if="lesson.sequence_duration_ms != null"
                ><Clock3 :size="15" />{{ formatClock(lesson.sequence_duration_ms) }}</span
              >
              <span
                ><MessageSquare :size="15" /><I18nText
                  k="clipTeaching.discussionCount"
                  :params="{ n: lesson.discussion_count }"
              /></span>
              <div
                v-if="lesson.can_manage"
                class="actions"
              >
                <RouterLink
                  :to="`/clip-teaching/${lesson.id}/edit`"
                  :aria-label="t('clipTeaching.editLesson', { title: lesson.title })"
                  :title="t('clipTeaching.edit')"
                  ><Pencil :size="16"
                /></RouterLink>
                <button
                  type="button"
                  :disabled="busy"
                  :aria-label="t('clipTeaching.deleteNamed', { title: lesson.title })"
                  :title="t('clipTeaching.deleteLesson')"
                  @click="remove(lesson)"
                >
                  <Trash2 :size="16" />
                </button>
              </div>
            </footer>
          </article>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
dialog.course-panel {
  margin: auto;
  width: min(440px, 90vw);
  padding: 24px;
  color: inherit;
}
dialog::backdrop {
  background: #0a162e6e;
}
dialog form {
  display: grid;
  gap: 14px;
}
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 20px;
}
header,
.tools,
footer,
.actions,
.cover,
footer span,
p {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
header,
.tools {
  justify-content: space-between;
  gap: 16px;
}
.tools {
  margin: 32px 0 16px;
}
h2,
h3,
p {
  margin: 0;
}
h2 {
  font-size: 17px;
}
label {
  position: relative;
  display: flex;
  align-items: center;
  max-width: 100%;
  width: 300px;
  color: var(--muted);
}
label svg {
  position: absolute;
  left: 12px;
}
label .course-input {
  padding-left: 38px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 310px), 1fr));
  gap: 18px;
}
article {
  display: flex;
  flex-direction: column;
  padding: 12px;
  transition:
    border-color 0.18s,
    box-shadow 0.18s;
}
article:hover {
  border-color: #b2c8f7;
  box-shadow: 0 6px 20px #162e5d0d;
}
a {
  color: inherit;
  text-decoration: none;
}
article > a {
  flex: 1;
}
a:hover h3 {
  color: var(--accent);
}
.cover {
  padding: 18px;
  background: linear-gradient(115deg, #173479, #215ad0);
  border-radius: 11px;
  color: white;
  min-height: 58px;
  font-weight: 600;
}
.cover.pending {
  color: var(--muted);
  background: #eef2f9;
}
.play {
  margin-left: auto;
  padding: 9px;
  border: 1px solid #ffffff70;
  border-radius: 50%;
  box-sizing: content-box;
}
h3 {
  font-size: 18px;
  margin: 16px 6px 6px;
}
article p,
footer {
  color: var(--muted);
  font-size: 13px;
  margin: 6px;
}
time,
.actions {
  margin-left: auto;
}
footer {
  border-top: 1px solid var(--line);
  margin: 10px 6px 0;
  padding-top: 8px;
  min-height: 36px;
}
footer span,
.actions {
  gap: 5px;
}
.actions :is(a, button) {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  background: transparent;
  border: 0;
  color: var(--muted);
  border-radius: 8px;
}
.actions a:hover {
  color: var(--accent);
  background: #edf3ff;
}
.actions button:hover {
  color: #b9203c;
  background: #fff0f3;
}
</style>

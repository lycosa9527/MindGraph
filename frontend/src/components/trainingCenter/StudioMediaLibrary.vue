<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Check, ChevronDown, Film, Play, Timer } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioFilters from '@/components/trainingCenter/StudioFilters.vue'
import StudioFolderBar from '@/components/trainingCenter/StudioFolderBar.vue'
import StudioMediaFolders from '@/components/trainingCenter/StudioMediaFolders.vue'
import type { CourseStudioState } from '@/components/trainingCenter/useCourseStudio'
import { useLanguage } from '@/composables/core/useLanguage'
import { type LibraryVideo, mediaFolders, mediaSections, videoPoster } from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'
import { type LessonAssets, fetchLessonAssets } from '@/utils/trainingCenterStudio'

const props = defineProps<{
  videos: LibraryVideo[]
  studio: CourseStudioState
  catalog?: CenterCourse[]
}>()
const emit = defineEmits<{ preview: [row: LibraryVideo]; markers: [row: LibraryVideo] }>()
const { t } = useLanguage()
const route = useRoute()
const router = useRouter()
const search = ref('')
const courseId = ref('')
const visibility = ref('all')
const page = ref(1)
const scopedCourse = computed(() => !props.catalog)
const location = computed(() =>
  !scopedCourse.value && typeof route.query.folder === 'string' ? route.query.folder : ''
)
const root = computed(() => !scopedCourse.value && !location.value)
const term = computed(() => search.value.trim().toLocaleLowerCase())
const browsing = computed(() => root.value && !term.value)
const folder = computed(() => props.catalog?.find((course) => course.id === location.value))
const missing = computed(() => !!location.value && location.value !== 'all' && !folder.value)
const grouped = computed(() => scopedCourse.value || !!folder.value)
const inventory = computed(() => mediaFolders(props.catalog ?? [], props.videos))
const folders = computed(() =>
  inventory.value.filter(
    ({ course }) =>
      course.title.toLocaleLowerCase().includes(term.value) &&
      (visibility.value === 'all' ||
        (course.status === 'published') === (visibility.value === 'live'))
  )
)
const folderPageSize = 12
const folderPage = computed(() =>
  root.value
    ? folders.value.slice((page.value - 1) * folderPageSize, page.value * folderPageSize)
    : []
)
const source = computed(() =>
  folder.value ? props.videos.filter((row) => row.course.id === folder.value?.id) : props.videos
)
const pageSize = 30
const collapsed = ref(new Set<string>())
const library = ref<HTMLElement>()
const fields = ['captions', 'quiz', 'mindmap'] as const
const failedImages = ref(new Set<string>())
const courses = computed(() => new Map(props.videos.map(({ course }) => [course.id, course.title])))
const filtered = computed(() => {
  if (browsing.value || missing.value) return []
  return source.value.filter(
    ({ course, lesson, live }) =>
      (!courseId.value || course.id === courseId.value) &&
      (visibility.value === 'all' || live === (visibility.value === 'live')) &&
      [course.title, lesson.title, lesson.lecture_title].some((text) =>
        text?.toLocaleLowerCase().includes(term.value)
      )
  )
})
const pages = computed(() =>
  Math.ceil(
    Math.max(
      root.value ? folders.value.length / folderPageSize : 0,
      grouped.value ? 1 : filtered.value.length / pageSize
    )
  )
)
const rows = computed(() =>
  grouped.value
    ? filtered.value
    : filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize)
)
const visibleCourses = computed(() => {
  const ids = new Set(
    folderPage.value.filter((item) => item.files.length).map((item) => item.course.id)
  )
  for (const row of rows.value) if (row.lesson.playback === 'file') ids.add(row.course.id)
  return ids
})
const assets = ref(new Map<string, Map<string, LessonAssets> | null>())
const requests = new Map<string, AbortController>()
const failed = computed(() =>
  [...visibleCourses.value].filter((id) => assets.value.get(id) === null)
)

function reset() {
  for (const controller of requests.values()) controller.abort()
  requests.clear()
  assets.value.clear()
}

async function inspect(id: string) {
  if (requests.has(id)) return
  assets.value.delete(id)
  const controller = new AbortController()
  requests.set(id, controller)
  try {
    const { items } = await fetchLessonAssets(
      id,
      AbortSignal.any([controller.signal, AbortSignal.timeout(20000)])
    )
    if (!controller.signal.aborted)
      assets.value.set(id, new Map(items.map((item) => [item.id, item])))
  } catch {
    if (!controller.signal.aborted) assets.value.set(id, null)
  } finally {
    if (requests.get(id) === controller) requests.delete(id)
  }
}

function poster({ course, lesson }: LibraryVideo) {
  const url = videoPoster(course, lesson.id, props.studio.jobs)
  if (!failedImages.value.has(url)) return url
  return course.cover_url && !failedImages.value.has(course.cover_url) ? course.cover_url : ''
}
const entries = computed(() =>
  rows.value.map((row) => ({
    row,
    thumbnail: poster(row),
    files: assets.value.get(row.course.id)?.get(row.lesson.id),
  }))
)
const sections = computed(() => mediaSections(entries.value, grouped.value))
const hasSections = computed(() => sections.value.some((section) => section.title))
function toggleSection(id: string) {
  if (collapsed.value.has(id)) collapsed.value.delete(id)
  else collapsed.value.add(id)
}
function browse(id?: string) {
  void router.push({ query: { view: 'media', folder: id } })
}
watch(location, async (current, previous) => {
  search.value = ''
  clearFilters()
  const index = !current ? folders.value.findIndex((item) => item.course.id === previous) : -1
  page.value = index < 0 ? 1 : Math.floor(index / folderPageSize) + 1
  collapsed.value.clear()
  await nextTick()
  const prior = !current
    ? Array.from(library.value?.querySelectorAll<HTMLButtonElement>('[data-folder]') ?? []).find(
        (button) => button.dataset.folder === previous
      )
    : undefined
  const target =
    prior ?? library.value?.querySelector<HTMLElement>('.back,.all-videos') ?? library.value
  target?.focus({ preventScroll: true })
  target?.scrollIntoView?.({ block: 'nearest' })
})
function movePage(change: number) {
  page.value += change
  library.value?.scrollIntoView?.({ block: 'start' })
  library.value?.focus({ preventScroll: true })
}
function clearFilters() {
  courseId.value = ''
  visibility.value = 'all'
}
watch(
  [courseId, visibility, search],
  () => {
    page.value = 1
    collapsed.value.clear()
  },
  { flush: 'sync' }
)
watch(
  () => props.videos,
  () => {
    reset()
    if (!courses.value.has(courseId.value)) courseId.value = ''
    page.value = Math.max(1, Math.min(page.value, pages.value))
  }
)
watch(
  visibleCourses,
  (ids) => {
    for (const id of ids) if (!assets.value.has(id)) void inspect(id)
  },
  { immediate: true }
)
onBeforeUnmount(reset)
</script>

<template>
  <section
    ref="library"
    tabindex="-1"
    class="library"
    :class="{ 'course-panel': scopedCourse }"
    :aria-label="t('trainingCenter.library.title')"
  >
    <StudioFolderBar
      v-if="location && !missing"
      :key="location"
      :course="folder"
      :studio="studio"
      @back="browse()"
    />
    <div
      v-if="missing"
      class="course-notice"
      role="alert"
    >
      <I18nText k="trainingCenter.desk.missing" />
      <button
        type="button"
        class="secondary"
        @click="browse()"
      >
        <I18nText k="trainingCenter.library.back" />
      </button>
    </div>
    <p
      v-else-if="!source.length && !(root && catalog?.length)"
      class="course-notice"
      role="status"
    >
      <Film
        :size="32"
        :stroke-width="1.6"
        aria-hidden="true"
      />
      <I18nText
        :k="folder ? 'trainingCenter.library.folderEmpty' : 'trainingCenter.library.empty'"
      />
    </p>
    <template v-else>
      <StudioFilters
        v-model="search"
        :search-key="root ? 'trainingCenter.library.folderSearch' : 'trainingCenter.library.search'"
        :active="!!courseId || visibility !== 'all'"
        :matches="filtered.length + (root ? folders.length : 0)"
        :total="(browsing ? 0 : source.length) + (root ? (catalog?.length ?? 0) : 0)"
        @clear="clearFilters"
      >
        <select
          v-if="location === 'all'"
          v-model="courseId"
          class="course-input"
          :aria-label="t('trainingCenter.pickCourse')"
        >
          <option
            value=""
            :label="t('trainingCenter.desk.allCourses')"
          />
          <option
            v-for="[id, title] in courses"
            :key="id"
            :value="id"
          >
            {{ title }}
          </option>
        </select>
        <select
          v-model="visibility"
          class="course-input"
          :aria-label="t('trainingCenter.desk.visibility')"
        >
          <option
            value="all"
            :label="t('trainingCenter.desk.all')"
          />
          <option
            value="live"
            :label="t('trainingCenter.desk.live')"
          />
          <option
            value="draft"
            :label="t('trainingCenter.library.unpublished')"
          />
        </select>
      </StudioFilters>
      <div
        v-if="browsing || folderPage.length"
        class="folder-heading"
      >
        <h2>
          <I18nText k="trainingCenter.library.folders" />
          <span>{{ folders.length }}</span>
        </h2>
        <button
          v-if="browsing && videos.length"
          class="secondary all-videos"
          type="button"
          @click="browse('all')"
        >
          <Film
            :size="16"
            aria-hidden="true"
          /><I18nText k="trainingCenter.library.allVideos" />
        </button>
      </div>
      <div
        v-if="failed.length"
        class="notice"
        role="alert"
      >
        <I18nText k="trainingCenter.library.unavailable" />
        <button
          type="button"
          class="secondary"
          @click="failed.forEach(inspect)"
        >
          <I18nText k="trainingCenter.retry" />
        </button>
      </div>
      <StudioMediaFolders
        v-if="folderPage.length"
        :folders="folderPage"
        :assets="assets"
        @open="browse"
      />
      <p
        v-else-if="!rows.length"
        class="course-notice"
      >
        <I18nText k="trainingCenter.desk.noMatches" />
      </p>
      <div
        v-if="root && rows.length"
        class="folder-heading"
      >
        <h2>
          <I18nText k="trainingCenter.library.allVideos" /><span>{{ filtered.length }}</span>
        </h2>
      </div>
      <template
        v-for="section in sections"
        :key="section.id"
      >
        <button
          v-if="hasSections"
          type="button"
          class="section-toggle"
          :aria-expanded="!collapsed.has(section.id)"
          @click="toggleSection(section.id)"
        >
          <ChevronDown
            :size="17"
            aria-hidden="true"
          />
          <strong v-if="section.title">{{ section.title }}</strong>
          <I18nText
            v-else
            k="trainingCenter.library.ungrouped"
          />
          <I18nText
            k="trainingCenter.library.videoCount"
            :params="{ n: section.items.length }"
          />
          <span dir="ltr">{{ videoTime(section.duration) }}</span>
        </button>
        <template v-if="!hasSections || !collapsed.has(section.id)">
          <article
            v-for="{ row, thumbnail, files } in section.items"
            :key="`${row.course.id}:${row.lesson.id}`"
            class="library-video"
          >
            <div class="art">
              <img
                v-if="thumbnail"
                :src="thumbnail"
                alt=""
                loading="lazy"
                @error="failedImages.add(thumbnail)"
              />
              <Film
                v-else
                :size="28"
              />
              <span
                v-if="row.lesson.duration_ms"
                dir="ltr"
                >{{ videoTime(row.lesson.duration_ms) }}</span
              >
            </div>
            <div class="metadata">
              <h3>{{ row.lesson.title }}</h3>
              <span v-if="!grouped">{{
                [row.course.title, row.lesson.lecture_title].filter(Boolean).join(' · ')
              }}</span>
              <div class="facts">
                <span
                  class="visibility"
                  :class="{ live: row.live }"
                  ><I18nText
                    :k="
                      row.live ? 'trainingCenter.desk.live' : 'trainingCenter.library.unpublished'
                    "
                /></span>
                <span v-if="row.lesson.playback === 'vod'">VOD</span>
                <template v-else-if="files">
                  <span
                    v-for="field in fields"
                    :key="field"
                    :class="{ missing: !files[field] }"
                  >
                    <Check
                      v-if="files[field]"
                      :size="14"
                      :stroke-width="2.5"
                      aria-hidden="true"
                    />
                    <I18nText
                      :k="`trainingCenter.library.${field}`"
                      dense
                    />
                    <span
                      v-if="files[field]"
                      class="sr-only"
                    >
                      <I18nText k="trainingCenter.library.present" />
                    </span>
                    <I18nText
                      v-else
                      k="trainingCenter.library.absent"
                      dense
                    />
                  </span>
                </template>
                <span v-else
                  ><I18nText
                    :k="
                      assets.has(row.course.id)
                        ? 'trainingCenter.library.unknown'
                        : 'trainingCenter.library.checking'
                    "
                /></span>
              </div>
            </div>
            <div class="actions">
              <button
                v-if="row.lesson.playback === 'file'"
                class="secondary preview"
                type="button"
                :aria-label="`${t('trainingCenter.library.preview')} · ${row.lesson.title}`"
                @click="emit('preview', row)"
              >
                <Play :size="15" /><I18nText k="trainingCenter.library.preview" />
              </button>
              <button
                type="button"
                class="markers"
                :aria-label="`${t('trainingCenter.desk.markers')} · ${row.lesson.title}`"
                @click="emit('markers', row)"
              >
                <Timer
                  :size="16"
                  aria-hidden="true"
                /><I18nText k="trainingCenter.desk.markers" />
              </button>
            </div>
          </article>
        </template>
      </template>
      <div
        v-if="pages > 1"
        class="pager"
      >
        <button
          type="button"
          class="secondary"
          :disabled="page === 1"
          @click="movePage(-1)"
        >
          <I18nText k="trainingCenter.prevPage" />
        </button>
        <span dir="ltr">{{ page }} / {{ pages }}</span>
        <button
          type="button"
          class="secondary"
          :disabled="page === pages"
          @click="movePage(1)"
        >
          <I18nText k="trainingCenter.nextPage" />
        </button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.library.course-panel {
  --media-inset: clamp(14px, 2.3cqi, 24px);
}
.folder-heading,
.folder-heading h2,
.section-toggle {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.folder-heading {
  justify-content: space-between;
  margin: 0 var(--media-inset) 14px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.folder-heading h2 {
  margin: 0;
  font-size: 16px;
}
.folder-heading h2 > span:last-child {
  font-size: 14px;
  color: var(--muted);
  font-weight: 500;
}
.section-toggle {
  width: 100%;
  padding: 14px var(--media-inset);
  color: var(--muted);
  text-align: start;
  font-size: 13px;
  border: 0;
  border-top: 1px solid var(--line);
  background: #f5f8fd;
}
.section-toggle:hover {
  background: #edf3ff;
}
.section-toggle strong {
  color: #152440;
  font-size: 15px;
  overflow-wrap: anywhere;
}
.section-toggle svg {
  color: var(--accent);
}
.section-toggle[aria-expanded='false'] svg {
  transform: rotate(-90deg);
}
.section-toggle > span[dir] {
  margin-inline-start: auto;
  font-variant-numeric: tabular-nums;
}
.pager,
.actions,
.facts,
.notice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.pager,
.notice {
  padding: 16px var(--media-inset);
  color: var(--muted);
}
.library-video {
  display: grid;
  grid-template-columns: 144px minmax(0, 1fr) minmax(0, max-content);
  gap: 18px;
  align-items: center;
  padding: 18px var(--media-inset);
  border-top: 1px solid var(--line);
}
.library-video:is(:hover, :focus-within) {
  background: #f8faff;
}
.library-video:last-child {
  border-end-start-radius: 18px;
  border-end-end-radius: 18px;
}
.art {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 16/9;
  overflow: hidden;
  background: #edf3ff;
  color: #5674a2;
  border-radius: 8px;
}
.art img {
  position: absolute;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.art span {
  position: absolute;
  bottom: 5px;
  right: 5px;
  background: #09142acc;
  color: white;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.metadata {
  font-size: 13px;
  color: var(--muted);
  overflow-wrap: anywhere;
}
h3 {
  font-size: 16px;
  color: #152440;
  margin: 0 0 3px;
}
.facts {
  gap: 5px 14px;
  margin-top: 8px;
}
.facts > span,
.markers {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.facts svg {
  color: #087555;
}
.visibility {
  padding-inline-end: 14px;
  border-inline-end: 1px solid #d5ddeb;
}
.visibility::before {
  content: '';
  width: 7px;
  height: 7px;
  background: currentColor;
  border-radius: 50%;
}
.live {
  color: #087555;
}
.notice,
.missing {
  color: #984614;
}
.actions {
  gap: 8px;
  justify-content: flex-end;
  max-width: 285px;
}
.markers {
  color: var(--accent);
  background: transparent;
  border: none;
  min-height: 42px;
  padding-inline: 8px;
  border-radius: 9px;
  font-weight: 600;
}
.markers:hover {
  background: #eaf1ff;
}
.pager {
  justify-content: center;
  border-top: 1px solid var(--line);
}
@container (max-width:800px) {
  .library-video {
    grid-template-columns: 110px minmax(0, 1fr);
    gap: 8px 14px;
    align-items: start;
  }
  .actions {
    grid-column: 2;
    justify-content: flex-start;
    max-width: none;
  }
}
@container (max-width:480px) {
  .library-video {
    grid-template-columns: 84px minmax(0, 1fr);
  }
  .actions {
    grid-column: 1/-1;
    justify-content: flex-end;
  }
}
</style>

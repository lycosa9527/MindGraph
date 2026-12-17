<script setup lang="ts">
/**
 * Teacher-only stage for showing submitted diagrams on the classroom screen.
 * Selection, order, split, and playback stay in this page.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import { ArrowLeft, PanelLeftOpen, PanelTopOpen } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import LearningSpaceThumbCover from '@/components/learningSpace/LearningSpaceThumbCover.vue'
import ShowcaseInlineDiagramPreview from '@/components/showcase/ShowcaseInlineDiagramPreview.vue'
import { useLanguage } from '@/composables'
import {
  type ShowcasePreview,
  createPreviewCache,
} from '@/composables/learningSpace/showcasePreviewCache'
import {
  SHOWCASE_DEFAULT_INTERVAL,
  SHOWCASE_DEFAULT_RATIO,
  SHOWCASE_EDGE_PX,
  type ShowcaseMode,
  advanceIndex,
  bumpInterval,
  carouselTick,
  clampSplitRatio,
  clearSelected,
  compareGrid,
  selectAll,
  toggleSelected,
} from '@/composables/learningSpace/useLearningShowcaseDeck'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import { useUIStore } from '@/stores/ui'
import { type LearningSubmission, fetchSubmissionPreview } from '@/utils/learningSpaceApi'

const props = defineProps<{
  title: string
  submissions: LearningSubmission[]
}>()

const emit = defineEmits<{
  back: []
}>()

const { t } = useLanguage()
const route = useRoute()
const uiStore = useUIStore()
const ls = useLearningSpaceStore()
const { showcaseChromeCollapsed } = storeToRefs(ls)

const showSidebarExpand = computed(
  () => showcaseChromeCollapsed.value && uiStore.sidebarCollapsed && !route.path.startsWith('/m/')
)

const mode = ref<ShowcaseMode>('compare')
const selectedIds = ref<number[]>([])
const index = ref(0)
const intervalSeconds = ref(SHOWCASE_DEFAULT_INTERVAL)
const playing = ref(false)
const splitRatio = ref(SHOWCASE_DEFAULT_RATIO)
const fullscreen = ref(false)
const hoverSide = ref<'left' | 'right' | null>(null)
const remainMs = ref(SHOWCASE_DEFAULT_INTERVAL * 1000)
const anchorMs = ref(Date.now())
const previews = ref<Record<number, ShowcasePreview | 'error'>>({})
const splitEl = ref<HTMLElement | null>(null)

const cache = createPreviewCache(async (submissionId) => {
  const detail = await fetchSubmissionPreview(submissionId)
  return {
    spec: detail.preview_spec ?? null,
    diagramType: detail.preview_diagram_type || 'mind_map',
    title: detail.preview_title || detail.assignment_title || props.title,
  }
})

const catalogIds = computed(() => props.submissions.map((row) => row.id))
const allSelected = computed(
  () => catalogIds.value.length > 0 && selectedIds.value.length === catalogIds.value.length
)
const safeIndex = computed(() => {
  if (selectedIds.value.length === 0) return 0
  return index.value % selectedIds.value.length
})
const currentId = computed(() => selectedIds.value[safeIndex.value] ?? null)
const grid = computed(() => compareGrid(selectedIds.value.length))
const showEdges = computed(() => mode.value !== 'compare' && selectedIds.value.length > 1)
const showPrevEdge = computed(() => showEdges.value && safeIndex.value > 0)
const showNextEdge = computed(
  () => showEdges.value && safeIndex.value < selectedIds.value.length - 1
)
const splitStyle = computed(() => {
  if (fullscreen.value) return { gridTemplateColumns: '1fr' }
  const right = Math.round((1 - splitRatio.value) * 10000) / 10000
  return {
    gridTemplateColumns: `minmax(0, ${splitRatio.value}fr) 8px minmax(0, ${right}fr)`,
  }
})
const compareStyle = computed(() => ({
  gridTemplateColumns: `repeat(${grid.value.columns}, minmax(0, 1fr))`,
  gridTemplateRows: `repeat(${grid.value.rows}, minmax(0, 1fr))`,
}))

function submissionById(id: number): LearningSubmission | undefined {
  return props.submissions.find((row) => row.id === id)
}

function resetAnchor(): void {
  anchorMs.value = Date.now()
  remainMs.value = intervalSeconds.value * 1000
}

function onToggle(id: number): void {
  selectedIds.value = toggleSelected(selectedIds.value, id)
  index.value = 0
}

function onSelectAll(): void {
  selectedIds.value = allSelected.value ? clearSelected() : selectAll(catalogIds.value)
  index.value = 0
}

function step(direction: -1 | 1): void {
  if (selectedIds.value.length < 2) return
  index.value = advanceIndex(safeIndex.value, selectedIds.value.length, direction)
  playing.value = false
  resetAnchor()
}

function changeInterval(direction: -1 | 1): void {
  intervalSeconds.value = bumpInterval(intervalSeconds.value, direction)
  resetAnchor()
}

let splitMove: ((ev: PointerEvent) => void) | null = null
let splitUp: (() => void) | null = null

function endSplitDrag(): void {
  if (splitMove) window.removeEventListener('pointermove', splitMove)
  if (splitUp) window.removeEventListener('pointerup', splitUp)
  splitMove = null
  splitUp = null
}

function onSplitterDown(event: PointerEvent): void {
  const split = splitEl.value
  if (!split) return
  endSplitDrag()
  const originX = event.clientX
  const origin = splitRatio.value
  splitMove = (ev: PointerEvent) => {
    const width = split.getBoundingClientRect().width
    if (width <= 0) return
    splitRatio.value = clampSplitRatio(origin + (ev.clientX - originX) / width, width)
  }
  splitUp = () => {
    endSplitDrag()
  }
  window.addEventListener('pointermove', splitMove)
  window.addEventListener('pointerup', splitUp)
}

async function ensurePreview(id: number): Promise<void> {
  const current = previews.value[id]
  if (current && current !== 'error') return
  try {
    const value = await cache.get(id)
    previews.value = { ...previews.value, [id]: value }
  } catch {
    previews.value = { ...previews.value, [id]: 'error' }
  }
}

function idsToLoad(): number[] {
  if (mode.value === 'compare') return selectedIds.value
  return currentId.value == null ? [] : [currentId.value]
}

watch(
  [selectedIds, mode, safeIndex],
  () => {
    for (const id of idsToLoad()) void ensurePreview(id)
  },
  { immediate: true }
)

function tick(): void {
  if (mode.value !== 'carousel' || !playing.value || selectedIds.value.length < 2) {
    resetAnchor()
    return
  }
  const result = carouselTick(Date.now() - anchorMs.value, intervalSeconds.value)
  if (result.advanced) {
    index.value = advanceIndex(safeIndex.value, selectedIds.value.length, 1)
    resetAnchor()
    return
  }
  remainMs.value = result.remainingMs
}

let timer: ReturnType<typeof setInterval> | null = null

onMounted(() => {
  timer = setInterval(tick, 200)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
  endSplitDrag()
})

function previewOf(id: number): ShowcasePreview | null {
  const value = previews.value[id]
  if (!value || value === 'error') return null
  return value
}

function previewFailed(id: number): boolean {
  return previews.value[id] === 'error'
}
</script>

<template>
  <div
    class="ls-showcase"
    :class="{ 'ls-showcase--chrome-collapsed': showcaseChromeCollapsed }"
    data-testid="learning-showcase-stage"
  >
    <div class="ls-showcase__nav">
      <button
        type="button"
        class="ls-back"
        data-testid="learning-showcase-back"
        @click="emit('back')"
      >
        <ArrowLeft :size="15" />
        <I18nText k="learningSpace.showcaseBack" />
      </button>
    </div>

    <div class="ls-showcase__head">
      <div class="ls-showcase__title-row">
        <button
          v-if="showSidebarExpand"
          type="button"
          class="ls-app__sidebar-toggle"
          data-testid="learning-showcase-sidebar-expand"
          :title="t('sidebar.expandSidebar')"
          :aria-label="t('sidebar.expandSidebar')"
          @click="uiStore.toggleSidebar()"
        >
          <PanelLeftOpen :size="18" />
        </button>
        <button
          v-if="showcaseChromeCollapsed"
          type="button"
          class="ls-app__sidebar-toggle"
          data-testid="learning-showcase-chrome-expand"
          :title="t('learningSpace.showcaseExpandChrome')"
          :aria-label="t('learningSpace.showcaseExpandChrome')"
          @click="ls.setShowcaseChromeCollapsed(false)"
        >
          <PanelTopOpen :size="18" />
        </button>
        <h1>{{ title }}</h1>
      </div>
      <div class="ls-showcase__tools">
        <div class="ls-showcase__modes">
          <button
            type="button"
            :class="{ 'is-active': mode === 'compare' }"
            @click="mode = 'compare'"
          >
            <I18nText k="learningSpace.showcaseCompare" />
          </button>
          <button
            type="button"
            data-testid="learning-showcase-mode-sequence"
            :class="{ 'is-active': mode === 'sequence' }"
            @click="mode = 'sequence'"
          >
            <I18nText k="learningSpace.showcaseSequence" />
          </button>
          <button
            type="button"
            data-testid="learning-showcase-mode-carousel"
            :class="{ 'is-active': mode === 'carousel' }"
            @click="mode = 'carousel'"
          >
            <I18nText k="learningSpace.showcaseCarousel" />
          </button>
        </div>
        <div
          v-if="mode === 'carousel'"
          class="ls-showcase__interval"
        >
          <span><I18nText k="learningSpace.showcaseInterval" /></span>
          <button
            type="button"
            class="ls-btn ls-btn--ghost ls-btn--sm"
            @click="changeInterval(-1)"
          >
            −5
          </button>
          <strong data-testid="learning-showcase-interval">
            <I18nText
              k="learningSpace.showcaseSeconds"
              :params="{ n: intervalSeconds }"
            />
          </strong>
          <button
            type="button"
            class="ls-btn ls-btn--ghost ls-btn--sm"
            @click="changeInterval(1)"
          >
            +5
          </button>
          <button
            type="button"
            class="ls-btn ls-btn--primary ls-btn--sm"
            @click="playing = !playing"
          >
            <I18nText
              :k="playing ? 'learningSpace.showcasePause' : 'learningSpace.showcaseStart'"
            />
          </button>
          <span
            v-if="playing"
            data-testid="learning-showcase-remaining"
          >
            <I18nText
              k="learningSpace.showcaseNextIn"
              :params="{ n: Math.max(1, Math.ceil(remainMs / 1000)) }"
            />
          </span>
        </div>
      </div>
    </div>

    <div
      ref="splitEl"
      class="ls-showcase__split"
      data-testid="learning-showcase-split"
      :style="splitStyle"
    >
      <div
        v-if="!fullscreen"
        class="ls-showcase__film"
        data-testid="learning-showcase-filmstrip"
      >
        <div class="ls-showcase__film-head">
          <span>
            <I18nText k="learningSpace.showcasePick" />
            ·
            <I18nText
              k="learningSpace.showcaseSelected"
              :params="{ n: selectedIds.length }"
            />
          </span>
          <button
            type="button"
            data-testid="learning-showcase-select-all"
            @click="onSelectAll"
          >
            <I18nText
              :k="
                allSelected ? 'learningSpace.showcaseClearAll' : 'learningSpace.showcaseSelectAll'
              "
            />
          </button>
        </div>
        <div class="ls-showcase__film-list">
          <button
            v-for="row in submissions"
            :key="row.id"
            type="button"
            class="ls-showcase__thumb"
            data-testid="learning-showcase-thumb"
            :data-order="selectedIds.includes(row.id) ? selectedIds.indexOf(row.id) + 1 : ''"
            @click="onToggle(row.id)"
          >
            <span class="ls-showcase__thumb-cover">
              <LearningSpaceThumbCover :thumbnail-url="row.diagram_thumbnail" />
              <span
                v-if="selectedIds.includes(row.id)"
                class="ls-showcase__order"
              >
                {{ selectedIds.indexOf(row.id) + 1 }}
              </span>
            </span>
            <span class="ls-showcase__name">{{ row.student_name }}</span>
          </button>
        </div>
      </div>
      <div
        v-if="!fullscreen"
        class="ls-showcase__splitter"
        data-testid="learning-showcase-splitter"
        :title="t('learningSpace.showcaseSplitter')"
        @pointerdown="onSplitterDown"
      />
      <div
        class="ls-showcase__stage"
        data-testid="learning-showcase-stage-view"
      >
        <button
          type="button"
          class="ls-showcase__full"
          data-testid="learning-showcase-fullscreen"
          @click="fullscreen = !fullscreen"
        >
          <I18nText
            :k="
              fullscreen
                ? 'learningSpace.showcaseExitFullscreen'
                : 'learningSpace.showcaseFullscreen'
            "
          />
        </button>
        <p
          v-if="selectedIds.length === 0"
          class="ls-showcase__empty"
        >
          <I18nText k="learningSpace.showcaseEmpty" />
        </p>
        <div
          v-else-if="mode === 'compare'"
          class="ls-showcase__compare"
          data-testid="learning-showcase-compare"
          :style="compareStyle"
        >
          <figure
            v-for="id in selectedIds"
            :key="id"
            class="ls-showcase__slide"
            data-testid="learning-showcase-slide"
          >
            <div class="ls-showcase__canvas">
              <ShowcaseInlineDiagramPreview
                v-if="previewOf(id)?.spec"
                :spec="previewOf(id)?.spec ?? null"
                :diagram-type="previewOf(id)?.diagramType"
                browse
                tight-fit
              />
              <LearningSpaceThumbCover
                v-else
                :thumbnail-url="submissionById(id)?.diagram_thumbnail"
              />
            </div>
            <figcaption>
              {{ submissionById(id)?.student_name }}
              <span v-if="previewFailed(id)">
                · <I18nText k="learningSpace.showcasePreviewFailed"
              /></span>
            </figcaption>
          </figure>
        </div>
        <figure
          v-else-if="currentId != null"
          class="ls-showcase__slide ls-showcase__slide--single"
          data-testid="learning-showcase-slide"
        >
          <div class="ls-showcase__canvas">
            <ShowcaseInlineDiagramPreview
              v-if="previewOf(currentId)?.spec"
              :spec="previewOf(currentId)?.spec ?? null"
              :diagram-type="previewOf(currentId)?.diagramType"
              browse
              tight-fit
            />
            <LearningSpaceThumbCover
              v-else
              :thumbnail-url="submissionById(currentId)?.diagram_thumbnail"
            />
          </div>
          <figcaption>
            <span>{{ submissionById(currentId)?.student_name }}</span>
            <span>{{ safeIndex + 1 }} / {{ selectedIds.length }}</span>
          </figcaption>
        </figure>
        <button
          v-if="showPrevEdge"
          type="button"
          class="ls-showcase__edge ls-showcase__edge--prev"
          data-testid="learning-showcase-edge-prev"
          :aria-label="t('learningSpace.showcasePrev')"
          :style="{ width: `${SHOWCASE_EDGE_PX}px` }"
          @mouseenter="hoverSide = 'left'"
          @mouseleave="hoverSide = null"
          @click="step(-1)"
        />
        <button
          v-if="showNextEdge"
          type="button"
          class="ls-showcase__edge ls-showcase__edge--next"
          data-testid="learning-showcase-edge-next"
          :aria-label="t('learningSpace.showcaseNext')"
          :style="{ width: `${SHOWCASE_EDGE_PX}px` }"
          @mouseenter="hoverSide = 'right'"
          @mouseleave="hoverSide = null"
          @click="step(1)"
        />
        <span
          v-if="hoverSide === 'left' && showPrevEdge"
          class="ls-showcase__arrow ls-showcase__arrow--left"
          data-testid="learning-showcase-arrow-prev"
        />
        <span
          v-if="hoverSide === 'right' && showNextEdge"
          class="ls-showcase__arrow ls-showcase__arrow--right"
          data-testid="learning-showcase-arrow-next"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.ls-showcase {
  display: flex;
  flex-direction: column;
  min-height: 0;
  gap: 0;
}

.ls-showcase__nav {
  margin-bottom: 0.55rem;
  overflow: hidden;
  max-height: 2.5rem;
  opacity: 1;
  transition:
    max-height 0.28s cubic-bezier(0.22, 1, 0.36, 1),
    opacity 0.2s ease,
    margin 0.28s ease;
}

.ls-showcase--chrome-collapsed .ls-showcase__nav {
  max-height: 0;
  opacity: 0;
  margin: 0;
  pointer-events: none;
}

.ls-showcase__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
}

.ls-showcase--chrome-collapsed .ls-showcase__head {
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--ls-border, #e8eaef);
}

.ls-showcase__title-row {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-width: 0;
}

.ls-showcase__head h1 {
  margin: 0;
  font-size: 1.28rem;
  font-weight: 720;
  letter-spacing: -0.025em;
  color: var(--ls-ink, #111827);
  line-height: 1.25;
}

.ls-showcase--chrome-collapsed .ls-showcase__head h1 {
  font-size: 1.35rem;
}

.ls-showcase__tools {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.ls-showcase__modes {
  display: inline-flex;
  padding: 3px;
  border: 1px solid var(--ls-border, #e8eaef);
  border-radius: 999px;
  background: var(--ls-surface, #fff);
  box-shadow: 0 1px 2px rgb(17 24 39 / 0.04);
}

.ls-showcase__modes button {
  border: 0;
  border-radius: 999px;
  padding: 6px 12px;
  background: transparent;
  color: var(--ls-slate, #6b7280);
  font-weight: 650;
  cursor: pointer;
}

.ls-showcase__modes button.is-active {
  background: var(--ls-indigo, #5b5ce2);
  color: #fff;
}

.ls-showcase__interval {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.ls-showcase__split {
  display: grid;
  height: min(70vh, 720px);
  min-height: 560px;
  border: 1px solid var(--ls-border, #e8eaef);
  border-radius: 16px;
  overflow: hidden;
  background: var(--ls-surface, #fff);
}

.ls-showcase__film {
  min-width: 0;
  min-height: 0;
  overflow: auto;
  padding: 14px;
  background: var(--ls-bg, #f4f5f7);
}

.ls-showcase__film-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  color: var(--ls-slate, #6b7280);
  font-size: 12px;
}

.ls-showcase__film-head button {
  border: 0;
  background: transparent;
  color: var(--ls-indigo, #5b5ce2);
  font-weight: 650;
  cursor: pointer;
}

.ls-showcase__film-list {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}

.ls-showcase__thumb {
  border: 0;
  padding: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.ls-showcase__thumb-cover {
  position: relative;
  display: block;
  border-radius: 10px;
  overflow: hidden;
  background: #f8fafc;
  aspect-ratio: 4 / 3;
}

.ls-showcase__order {
  position: absolute;
  top: 6px;
  left: 6px;
  width: 18px;
  height: 18px;
  border-radius: 999px;
  background: var(--ls-indigo, #5b5ce2);
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ls-showcase__name {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  font-weight: 650;
}

.ls-showcase__splitter {
  cursor: col-resize;
  background: var(--ls-bg, #f4f5f7);
  border-left: 1px solid var(--ls-border, #e8eaef);
  border-right: 1px solid var(--ls-border, #e8eaef);
}

.ls-showcase__stage {
  position: relative;
  min-width: 0;
  min-height: 0;
  height: 100%;
  overflow: hidden;
  background: #eef0f3;
}

.ls-showcase__full {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 3;
  height: 30px;
  padding: 0 10px;
  border-radius: 8px;
  border: 1px solid var(--ls-border, #e8eaef);
  background: #fff;
  cursor: pointer;
}

.ls-showcase__empty {
  margin: 0;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ls-slate, #6b7280);
}

.ls-showcase__compare {
  height: 100%;
  min-height: 0;
  display: grid;
  gap: 8px;
  padding: 12px;
  box-sizing: border-box;
  overflow: hidden;
}

.ls-showcase__slide {
  margin: 0;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: #fff;
  border-radius: 12px;
  overflow: hidden;
}

.ls-showcase__slide--single {
  position: absolute;
  inset: 12px;
}

.ls-showcase__canvas {
  flex: 1 1 auto;
  min-height: 0;
  height: 0;
  position: relative;
  overflow: hidden;
}

.ls-showcase__canvas :deep(.showcase-inline-diagram-preview) {
  height: 100%;
}

.ls-showcase__slide figcaption {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  padding: 7px 10px;
  font-size: 12px;
  font-weight: 650;
}

.ls-showcase__edge {
  position: absolute;
  top: 52px;
  bottom: 36px;
  z-index: 1;
  border: 0;
  background: transparent;
  cursor: pointer;
}

.ls-showcase__edge--prev {
  left: 12px;
}

.ls-showcase__edge--next {
  right: 12px;
}

.ls-showcase__arrow {
  position: absolute;
  top: 50%;
  z-index: 2;
  width: 46px;
  height: 46px;
  margin-top: -23px;
  border-radius: 999px;
  background: var(--ls-indigo, #5b5ce2);
  pointer-events: none;
}

.ls-showcase__arrow--left {
  left: 20px;
}

.ls-showcase__arrow--right {
  right: 20px;
}

.ls-showcase__arrow::after {
  content: '';
  position: absolute;
  top: 17px;
  width: 10px;
  height: 10px;
  border-top: 2px solid #fff;
  border-right: 2px solid #fff;
}

.ls-showcase__arrow--left::after {
  left: 18px;
  transform: rotate(-135deg);
}

.ls-showcase__arrow--right::after {
  left: 14px;
  transform: rotate(45deg);
}
</style>

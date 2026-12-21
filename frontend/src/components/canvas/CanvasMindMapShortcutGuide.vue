<script setup lang="ts">
/**
 * Keyboard shortcut guide. Status-bar icon; the card pops above the bar.
 */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'

import { ChevronDown, Hand, Keyboard, MousePointer2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  activeCanvasGuideId,
  openCanvasGuide,
  toggleCanvasGuide,
} from '@/composables/canvas/canvasGuideExclusive'
import { effectiveCanvasInputMode } from '@/config/canvasInputMode'
import {
  resolveDiagramShortcutGuideRows,
  shortcutGuideHintKey,
  shortcutGuideRowsForBilingual,
  shortcutGuideRowsForMode,
} from '@/config/mindMapShortcutGuide'
import type { MindMapShortcutGuideRow } from '@/config/mindMapShortcutGuide'
import { useDiagramStore, useUIStore } from '@/stores'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'
import { isMobileRoutePath } from '@/utils/mobileRouteRedirect'

const props = withDefaults(
  defineProps<{
    /** Status bar has no room for the button name. The card keeps its labels. */
    iconOnly?: boolean
  }>(),
  { iconOnly: false }
)

const STORAGE_KEY = 'mindgraph.mindmap.shortcutGuide.expanded'

const { t } = useLanguage()
const diagramStore = useDiagramStore()
const uiStore = useUIStore()
const lsCanvas = useLearningAssignmentCanvasStore()
const route = useRoute()

const inputMode = computed(() =>
  effectiveCanvasInputMode(uiStore.canvasInputMode, isMobileRoutePath(route.path))
)

function hintKeyFor(row: MindMapShortcutGuideRow): string {
  if (row.kind !== 'hint') return ''
  return shortcutGuideHintKey(row, inputMode.value)
}

const expanded = computed(() => activeCanvasGuideId.value === 'shortcut')

const rows = computed(() => {
  const resolved = resolveDiagramShortcutGuideRows(diagramStore.type, diagramStore.isLearningSheet)
  const bilingual = uiStore.bilingualUiEnabled || Boolean(diagramStore.data?.languages?.secondary)
  const visible = shortcutGuideRowsForMode(
    shortcutGuideRowsForBilingual(resolved, bilingual),
    inputMode.value
  )
  if (lsCanvas.showLearningSheet) return visible
  return visible.filter((row) => row.id !== 'learningSheetAnswers')
})

function persistExpanded(next: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, String(next))
  } catch {
    /* ignore */
  }
}

onMounted(() => {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored === null) {
      return
    }
    if (stored === 'true') {
      openCanvasGuide('shortcut')
    }
  } catch {
    /* ignore private mode */
  }
})

function toggleExpanded(): void {
  persistExpanded(toggleCanvasGuide('shortcut'))
}

/** `Ctrl+Shift+L` is three caps. A lone key stays one cap. */
function chordParts(combo: string): string[] {
  return combo.split('+').filter((part) => part.length > 0)
}
</script>

<template>
  <div class="shortcut-guide--status select-none shrink-0">
    <button
      type="button"
      class="mm-status__zoom-btn"
      :class="{ 'is-active': expanded }"
      :aria-expanded="expanded"
      :aria-label="t('canvas.shortcutGuide.title')"
      :title="t('canvas.shortcutGuide.title')"
      @click="toggleExpanded"
    >
      <I18nText
        v-if="!props.iconOnly"
        k="canvas.shortcutGuide.shortLabel"
      />
      <Keyboard
        class="h-3.5 w-3.5"
        :stroke-width="2"
      />
    </button>

    <Transition name="shortcut-guide-card">
      <div
        v-if="expanded"
        class="shortcut-guide-card shortcut-guide-card--popover w-72 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-600 dark:bg-gray-900"
      >
        <div
          class="flex items-center justify-between gap-2 border-b border-slate-100 px-3 pb-1 pt-2 dark:border-slate-700"
        >
          <div class="flex min-w-0 items-center gap-2">
            <Keyboard
              class="shrink-0 text-blue-500"
              :size="15"
              :stroke-width="2"
            />
            <span class="truncate text-xs font-bold text-slate-800 dark:text-slate-100">
              <I18nText k="canvas.shortcutGuide.title" />
            </span>
          </div>
          <button
            type="button"
            class="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-slate-200/80 bg-slate-50 text-slate-500 transition-colors hover:border-slate-300 hover:bg-white hover:text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-400"
            :aria-label="t('canvas.shortcutGuide.collapse')"
            @click="toggleExpanded"
          >
            <ChevronDown
              :size="14"
              :stroke-width="2"
            />
          </button>
        </div>

        <ul class="flex max-h-[min(50vh,17.5rem)] flex-col gap-1 overflow-y-auto px-2 pb-1.5 pt-0">
          <li
            v-for="row in rows"
            :key="row.id"
            class="shortcut-guide-row rounded-md border px-2 py-1.5"
            :class="
              row.id === 'learningSheetAnswers' && diagramStore.isLearningSheet
                ? 'border-amber-200 bg-amber-50/90 dark:border-amber-700/60 dark:bg-amber-950/40'
                : 'border-slate-100 bg-slate-50/80 dark:border-slate-700/80 dark:bg-slate-800/60'
            "
          >
            <span class="min-w-0 text-xs text-slate-700 dark:text-slate-200">
              <I18nText :k="row.labelKey" />
              <span
                v-if="row.kind === 'edit'"
                class="mt-0.5 block text-[10px] leading-tight text-slate-400"
              >
                <I18nText k="canvas.shortcutGuide.doubleClick" />
              </span>
            </span>

            <div
              v-if="row.kind === 'keys'"
              class="shortcut-guide-keys"
            >
              <span
                v-for="(combo, comboIndex) in row.keys"
                :key="`${row.id}-${comboIndex}`"
                class="shortcut-guide-combo"
              >
                <kbd
                  v-for="(part, partIndex) in chordParts(combo)"
                  :key="`${row.id}-${comboIndex}-${partIndex}`"
                  class="shortcut-kbd"
                >
                  {{ part }}
                </kbd>
              </span>
            </div>

            <div
              v-else-if="row.kind === 'edit'"
              class="shortcut-guide-keys"
            >
              <kbd class="shortcut-kbd">Space</kbd>
            </div>

            <div
              v-else-if="row.kind === 'arrows'"
              class="shortcut-guide-keys"
            >
              <kbd class="shortcut-kbd shortcut-kbd--group">↑ ↓ ← →</kbd>
            </div>

            <div
              v-else
              class="flex items-center justify-end gap-1 text-right"
            >
              <MousePointer2
                v-if="row.icon === 'mouse'"
                class="shrink-0 text-blue-500"
                :size="13"
                :stroke-width="2"
              />
              <Hand
                v-else
                class="shrink-0 text-blue-500"
                :size="13"
                :stroke-width="2"
              />
              <span class="text-[10px] leading-tight text-slate-500 dark:text-slate-400">
                <I18nText :k="hintKeyFor(row)" />
              </span>
            </div>
          </li>
        </ul>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.shortcut-guide--status {
  position: relative;
}

.shortcut-guide-card--popover {
  position: absolute;
  left: 0;
  bottom: calc(100% + 8px);
  z-index: 60;
}

.shortcut-guide-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  column-gap: 0.5rem;
}

.shortcut-guide-keys {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  width: 7rem;
  flex-shrink: 0;
}

.shortcut-guide-combo {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
}

.shortcut-kbd {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: auto;
  min-width: 1.15rem;
  min-height: 1.25rem;
  padding: 0.125rem 0.3rem;
  border: 1px solid rgb(226 232 240);
  border-radius: 0.25rem;
  background: rgb(255 255 255);
  color: rgb(51 65 85);
  font-family: ui-sans-serif, system-ui, sans-serif;
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.08);
}

.shortcut-kbd--group {
  padding-inline: 0.375rem;
  letter-spacing: 0.02em;
}

:global(.dark) .shortcut-kbd {
  border-color: rgb(75 85 99);
  background: rgb(30 41 59);
  color: rgb(226 232 240);
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.25);
}

.shortcut-guide-card-enter-active,
.shortcut-guide-card-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.22s ease;
  transform-origin: bottom left;
}

.shortcut-guide-card--popover.shortcut-guide-card-enter-active,
.shortcut-guide-card--popover.shortcut-guide-card-leave-active {
  transform-origin: bottom right;
}

.shortcut-guide-card-enter-from,
.shortcut-guide-card-leave-to {
  opacity: 0;
  transform: translateY(6px) scale(0.98);
}

.shortcut-guide-card-enter-to,
.shortcut-guide-card-leave-from {
  opacity: 1;
  transform: translateY(0) scale(1);
}
</style>

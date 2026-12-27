<script setup lang="ts">
/**
 * Expert Skeleton Map concept palette — styled after RootConceptModal (AI Brainstorm)
 * with direction tabs matching the retained Level-1 skeleton nodes and 2-column draggable
 * mint concept cards extracted from each branch of the original concept map.
 */
import { computed, ref, watch } from 'vue'

import { ElButton } from 'element-plus'

import { Check, X } from '@lucide/vue'

import { useLanguage, useNotifications } from '@/composables'
import { BRAINSTORM_CONCEPT_DRAG_MIME } from '@/composables/aiBrainstorm/constants'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  type ExpertSkeletonConceptItem,
  addSkeletonConceptsToCanvas,
  exitExpertSkeletonMap,
  useExpertSkeletonMap,
} from '@/composables/novakConceptMap/useExpertSkeletonMap'
import { useUIStore } from '@/stores'

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { currentLanguage } = useLanguage()
const notify = useNotifications()
const uiStore = useUIStore()
const diagramStore = useDiagramSession()

const { branches, activeBranchId, setActiveBranch, closePanel } = useExpertSkeletonMap()

const selectedIds = ref<string[]>([])

const copy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      title: '专家骨架概念库',
      closeTip: '退出专家骨架图并恢复完整图示',
      emptyBranch: '当前分支暂无下级概念',
      placedTag: '已在画布',
      helpLine1: '上方每个方向对应画布上的第一层概念节点，下方为该分支对应的待完善概念。',
      helpLine2: '可直接拖拽概念卡片到画布任意位置，或点击选中后点击下方「完成」添加到画布。',
      cancel: '退出骨架图',
      finish: '完成',
      addedNotice: (count: number) => `已添加 ${count} 个概念到画布`,
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      title: '專家骨架概念庫',
      closeTip: '退出專家骨架圖並恢復完整圖示',
      emptyBranch: '目前分支暫無下級概念',
      placedTag: '已在畫布',
      helpLine1: '上方每個方向對應畫布上的第一層概念節點，下方為該分支對應的待完善概念。',
      helpLine2: '可直接拖曳概念卡片到畫布任意位置，或點擊選中後點擊下方「完成」添加到畫布。',
      cancel: '退出骨架圖',
      finish: '完成',
      addedNotice: (count: number) => `已新增 ${count} 個概念到畫布`,
    }
  }
  return {
    title: 'Expert Skeleton Concepts',
    closeTip: 'Exit Expert Skeleton mode and restore the full map',
    emptyBranch: 'No subordinate concepts under this branch',
    placedTag: 'On canvas',
    helpLine1: 'Each tab corresponds to a Level-1 skeleton branch retained on the canvas.',
    helpLine2: 'Drag cards onto the canvas or select cards and click Finish to place them.',
    cancel: 'Exit Skeleton',
    finish: 'Finish',
    addedNotice: (count: number) => `Added ${count} concept(s) to the canvas`,
  }
})

const activeBranch = computed(
  () => branches.value.find((b) => b.id === activeBranchId.value) ?? branches.value[0] ?? null
)

const activeItems = computed(() => activeBranch.value?.items ?? [])

/** Track which extracted concept labels are currently present on the canvas. */
const canvasConceptTexts = computed(() => {
  const set = new Set<string>()
  for (const node of diagramStore.data?.nodes ?? []) {
    if (node.type === 'linking_phrase' || node.type === 'topic') continue
    const text = (node.text ?? '').trim().toLowerCase()
    if (text) set.add(text)
  }
  return set
})

function isItemOnCanvas(item: ExpertSkeletonConceptItem): boolean {
  return canvasConceptTexts.value.has(item.text.trim().toLowerCase())
}

function branchRemainingCount(branchItems: readonly ExpertSkeletonConceptItem[]): number {
  return branchItems.filter((item) => !isItemOnCanvas(item)).length
}

function tabLabel(name: string): string {
  return name.length > 10 ? `${name.slice(0, 9)}…` : name
}

function toggleSelection(itemId: string): void {
  const idx = selectedIds.value.indexOf(itemId)
  if (idx >= 0) {
    selectedIds.value.splice(idx, 1)
  } else {
    selectedIds.value.push(itemId)
  }
}

function handleDragStart(event: DragEvent, item: ExpertSkeletonConceptItem): void {
  if (!event.dataTransfer) return
  event.dataTransfer.setData(
    BRAINSTORM_CONCEPT_DRAG_MIME,
    JSON.stringify({ text: item.text, skipAutoRootLink: true })
  )
  event.dataTransfer.effectAllowed = 'copy'
}

function getCardStyle(
  item: ExpertSkeletonConceptItem,
  isSelected: boolean
): Record<string, string> {
  if (isSelected) {
    return uiStore.isDark
      ? {
          borderColor: 'rgb(96, 165, 250)',
          backgroundColor: 'rgb(30, 58, 95)',
          borderLeftWidth: '4px',
          borderLeftStyle: 'solid',
          borderLeftColor: 'rgb(59, 130, 246)',
        }
      : {
          borderColor: 'rgb(59, 130, 246)',
          backgroundColor: 'rgb(239, 246, 255)',
          borderLeftWidth: '4px',
          borderLeftStyle: 'solid',
          borderLeftColor: 'rgb(37, 99, 235)',
        }
  }
  if (isItemOnCanvas(item)) {
    return uiStore.isDark
      ? {
          borderColor: 'rgb(75, 85, 99)',
          backgroundColor: 'rgba(55, 65, 81, 0.55)',
        }
      : {
          borderColor: 'rgb(209, 213, 219)',
          backgroundColor: 'rgb(249, 250, 251)',
        }
  }
  return uiStore.isDark
    ? {
        borderColor: 'rgb(16, 185, 129)',
        backgroundColor: 'rgba(6, 78, 59, 0.45)',
      }
    : {
        borderColor: 'rgb(167, 243, 208)',
        backgroundColor: 'rgb(236, 253, 245)',
      }
}

function handleAddSelected(): void {
  if (selectedIds.value.length === 0) return
  const selectedSet = new Set(selectedIds.value)
  let totalAdded = 0
  for (const branch of branches.value) {
    const picked = branch.items.filter((item) => selectedSet.has(item.id))
    if (picked.length > 0) {
      totalAdded += addSkeletonConceptsToCanvas(diagramStore, branch.id, picked).length
    }
  }
  selectedIds.value = []
  if (totalAdded > 0) {
    notify.success(copy.value.addedNotice(totalAdded))
  }
}

function handleClose(): void {
  selectedIds.value = []
  exitExpertSkeletonMap(diagramStore)
  emit('close')
}

watch(
  () => diagramStore.type,
  (nextType) => {
    if (nextType !== 'concept_map') {
      selectedIds.value = []
      closePanel()
      emit('close')
    }
  }
)
</script>

<template>
  <div
    class="expert-skeleton-panel bg-white dark:bg-gray-800 flex flex-col h-full"
    data-testid="expert-skeleton-panel"
  >
    <div
      class="panel-header px-4 flex border-b border-gray-200 dark:border-gray-700 shrink-0 h-auto min-h-[3.5rem] py-2 items-stretch"
    >
      <div class="flex min-w-0 flex-1 flex-col gap-2.5">
        <div class="flex w-full items-center justify-between gap-2 min-w-0">
          <h3 class="text-sm font-semibold text-gray-800 dark:text-white truncate shrink-0">
            {{ copy.title }}
          </h3>
          <div class="flex items-center gap-0.5 shrink-0">
            <ElButton
              text
              circle
              size="small"
              class="shrink-0"
              data-testid="expert-skeleton-close-btn"
              :title="copy.closeTip"
              :aria-label="copy.closeTip"
              @click="handleClose"
            >
              <X class="w-4 h-4" />
            </ElButton>
          </div>
        </div>

        <div
          v-if="branches.length > 0"
          class="flex w-full min-w-0 items-center"
        >
          <div
            class="flex flex-1 min-w-0 rounded-lg bg-gray-100 dark:bg-gray-700 p-0.5 overflow-x-auto gap-0.5"
            data-testid="expert-skeleton-tabs"
          >
            <button
              v-for="branch in branches"
              :key="branch.id"
              type="button"
              class="px-2.5 py-1 text-xs font-medium rounded-md transition-colors shrink-0 touch-manipulation inline-flex items-center gap-1"
              :class="
                activeBranch?.id === branch.id
                  ? 'bg-white dark:bg-gray-600 text-gray-900 dark:text-white shadow-sm'
                  : 'text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-200'
              "
              :title="branch.name"
              :data-testid="`expert-skeleton-tab-${branch.id}`"
              @click="setActiveBranch(branch.id)"
            >
              <span>{{ tabLabel(branch.name) }}</span>
              <span
                class="text-[10px] px-1 rounded-full"
                :class="
                  activeBranch?.id === branch.id
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/60 dark:text-emerald-300'
                    : 'bg-gray-200/80 text-gray-500 dark:bg-gray-600 dark:text-gray-300'
                "
              >
                {{ branchRemainingCount(branch.items) }}/{{ branch.items.length }}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="panel-content flex-1 overflow-y-auto p-4 min-h-0">
      <div
        v-if="activeItems.length === 0"
        class="py-10 text-center text-sm text-gray-500 dark:text-gray-400"
      >
        {{ copy.emptyBranch }}
      </div>

      <div
        v-else
        class="grid grid-cols-2 gap-2"
        data-testid="expert-skeleton-concept-grid"
      >
        <div
          v-for="item in activeItems"
          :key="item.id"
          class="node-card p-3 rounded-lg border-2 transition-all cursor-grab active:cursor-grabbing touch-manipulation"
          :class="{ 'opacity-70': isItemOnCanvas(item) && !selectedIds.includes(item.id) }"
          :style="getCardStyle(item, selectedIds.includes(item.id))"
          :data-testid="`expert-skeleton-card-${item.originalNodeId}`"
          draggable="true"
          @click="toggleSelection(item.id)"
          @dragstart="handleDragStart($event, item)"
        >
          <div class="flex items-start gap-2">
            <div
              v-if="selectedIds.includes(item.id)"
              class="w-5 h-5 rounded-full bg-blue-500 flex items-center justify-center shrink-0 mt-0.5"
            >
              <Check class="w-3 h-3 text-white" />
            </div>
            <div class="min-w-0 flex-1">
              <span
                dir="auto"
                class="block text-sm text-gray-700 dark:text-gray-200 line-clamp-3 break-words"
                style="line-break: auto"
              >
                {{ item.text }}
              </span>
              <span
                v-if="isItemOnCanvas(item)"
                class="inline-flex items-center gap-0.5 mt-1 text-[11px] text-emerald-600 dark:text-emerald-400 font-medium"
              >
                <Check class="w-3 h-3" />
                {{ copy.placedTag }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div class="mt-4 p-3 bg-gray-50 dark:bg-gray-700/70 rounded-lg">
        <p class="text-xs text-gray-500 dark:text-gray-400 leading-relaxed">
          {{ copy.helpLine1 }}
        </p>
        <p class="text-xs text-gray-500 dark:text-gray-400 leading-relaxed mt-2">
          {{ copy.helpLine2 }}
        </p>
      </div>
    </div>

    <div
      class="panel-footer p-4 border-t border-gray-200 dark:border-gray-700 flex flex-wrap gap-2 justify-center shrink-0"
    >
      <ElButton
        size="default"
        @click="handleClose"
      >
        {{ copy.cancel }}
      </ElButton>
      <ElButton
        type="primary"
        size="default"
        :disabled="selectedIds.length === 0"
        data-testid="expert-skeleton-finish-btn"
        @click="handleAddSelected"
      >
        {{ copy.finish }}
      </ElButton>
    </div>
  </div>
</template>

<style scoped>
.expert-skeleton-panel {
  display: flex;
  flex-direction: column;
}

.node-card {
  border-radius: 0.5rem;
}
</style>

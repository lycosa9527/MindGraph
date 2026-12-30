<script setup lang="ts">
/**
 * Hover list of saved diagrams for the collapsed canvas sidebar.
 */
import { computed, inject, onMounted, reactive } from 'vue'
import { useRouter } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  type RecentDiagramRecord,
  type RecentHistoryRecord,
  selectRecentHistory,
} from '@/composables/sidebar/recentHistory'
import { appSidebarInjectionKey } from '@/composables/sidebar/useAppSidebar'
import { useAuthStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'

const HISTORY_LIMIT = 12

const rawSidebar = inject(appSidebarInjectionKey)
if (!rawSidebar) {
  throw new Error('CanvasSidebarHistoryFlyout must be used inside AppSidebar')
}
const sidebar = reactive(rawSidebar)

const { t } = useLanguage()
const router = useRouter()
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()

const records = computed((): RecentDiagramRecord[] => {
  const diagrams: RecentHistoryRecord[] = savedDiagramsStore.diagrams.map((diagram) => ({
    kind: 'diagram',
    id: String(diagram.id),
    title: diagram.title,
    updatedAt: Date.parse(diagram.updated_at) || 0,
    pinned: Boolean(diagram.is_pinned),
    diagramType: diagram.diagram_type,
  }))
  return selectRecentHistory(diagrams, 'mindgraph', '').filter(
    (item): item is RecentDiagramRecord => item.kind === 'diagram'
  )
})

const visible = computed(() => records.value.slice(0, HISTORY_LIMIT))

function itemTitle(item: RecentDiagramRecord): string {
  const title = item.title.trim()
  return title || t('sidebar.history.untitled')
}

function isActive(item: RecentDiagramRecord): boolean {
  return String(savedDiagramsStore.currentDiagramId ?? '') === item.id
}

function openItem(item: RecentDiagramRecord): void {
  const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
  if (diagram) {
    void sidebar.handleDiagramSelect(diagram)
    return
  }
  void router.push({ path: '/canvas', query: { diagramId: item.id } })
}

onMounted(() => {
  if (authStore.isAuthenticated) {
    void savedDiagramsStore.fetchDiagrams()
  }
})
</script>

<template>
  <div
    class="canvas-history-flyout"
    data-canvas-history-flyout
  >
    <div class="canvas-history-flyout__title">
      <I18nText k="sidebar.historyDiagrams" />
    </div>
    <p
      v-if="!authStore.isAuthenticated"
      class="canvas-history-flyout__empty"
    >
      <I18nText k="sidebar.diagramHistory.loginPrompt" />
    </p>
    <p
      v-else-if="visible.length === 0 && !savedDiagramsStore.isLoading"
      class="canvas-history-flyout__empty"
    >
      <I18nText k="sidebar.diagramHistory.empty" />
    </p>
    <ul
      v-else
      class="canvas-history-flyout__list"
    >
      <li
        v-for="item in visible"
        :key="item.id"
      >
        <button
          type="button"
          class="canvas-history-flyout__row"
          :class="{ 'is-active': isActive(item) }"
          @click="openItem(item)"
        >
          <span class="canvas-history-flyout__name">{{ itemTitle(item) }}</span>
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.canvas-history-flyout {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 220px;
  max-width: 280px;
}

.canvas-history-flyout__title {
  padding: 2px 4px 0;
  font-size: 12px;
  font-weight: 700;
  color: #44403c;
}

.canvas-history-flyout__empty {
  margin: 0;
  padding: 8px 4px 4px;
  font-size: 13px;
  color: #78716c;
}

.canvas-history-flyout__list {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 320px;
  overflow: auto;
}

.canvas-history-flyout__row {
  appearance: none;
  display: flex;
  width: 100%;
  margin: 0;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #44403c;
  cursor: pointer;
  text-align: start;
  font: inherit;
  font-size: 13px;
}

.canvas-history-flyout__row:hover,
.canvas-history-flyout__row.is-active {
  background: #f5f5f4;
}

.canvas-history-flyout__row.is-active {
  font-weight: 700;
}

.canvas-history-flyout__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

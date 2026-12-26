<script setup lang="ts">
import { type Component, computed } from 'vue'

import { Folder, GraduationCap, Palette, SlidersHorizontal, Users } from '@lucide/vue'

import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useAuthStore } from '@/stores'
import { isTeacherOffline } from '@/teacher/runtime'

import MindMapRibbonAiMark from './MindMapRibbonAiMark.vue'
import './mindMapRibbonTabs.css'
import {
  MIND_MAP_RIBBON_TABS,
  MIND_MAP_RIBBON_TOOLS_ID,
  type MindMapRibbonTabId,
  mindMapRibbonTabLabelKey,
} from './mindMapRibbonTypes'

const props = withDefaults(
  defineProps<{
    activeTab: MindMapRibbonTabId
    expanded?: boolean
    /** Drop tab icons so the labels fit a narrow title row. */
    textOnly?: boolean
    /** Short tab titles until hover when text-only labels still overflow. */
    shortLabels?: boolean
    /** Shared course-builder bar: canvas tabs stay visible but none look selected. */
    quiet?: boolean
    /** Show 高级 only when the open diagram type has layout knobs. */
    advancedLayout?: boolean
  }>(),
  { expanded: true, textOnly: false, shortLabels: false, quiet: false, advancedLayout: false }
)

const emit = defineEmits<{
  'update:activeTab': [tab: MindMapRibbonTabId]
}>()

const { t } = useLanguage()
const authStore = useAuthStore()
const { showCanvasAiFeatures } = useLearningAiGate()

const visibleTabs = computed(() => {
  return MIND_MAP_RIBBON_TABS.filter((tab) => {
    if (authStore.user?.role === 'student' && tab === 'research') return false
    if (isTeacherOffline() && tab === 'research') return false
    if (!showCanvasAiFeatures.value && tab === 'ai') return false
    if (tab === 'advanced' && !props.advancedLayout) return false
    return true
  })
})

const TAB_ICONS: Record<Exclude<MindMapRibbonTabId, 'ai'>, Component> = {
  file: Folder,
  edit: Palette,
  advanced: SlidersHorizontal,
  teaching: GraduationCap,
  research: Users,
}

function tabLabelKey(tab: MindMapRibbonTabId): string {
  return mindMapRibbonTabLabelKey(tab, authStore.user?.role)
}

function tabLabel(tab: MindMapRibbonTabId): string {
  return t(tabLabelKey(tab))
}

function lucideTabIcon(tab: MindMapRibbonTabId): Component | undefined {
  return tab === 'ai' ? undefined : TAB_ICONS[tab]
}

function tabTitle(tab: MindMapRibbonTabId): string | undefined {
  if (!props.expanded) {
    return t('canvas.ribbon.expand')
  }
  if (props.activeTab === tab) {
    return t('canvas.ribbon.collapse')
  }
  if (props.shortLabels) return undefined
  return tabLabel(tab)
}
</script>

<template>
  <div
    class="mm-ribbon-tabs mm-ribbon-tabs--topbar"
    :class="{
      'mm-ribbon-tabs--collapsed': !expanded,
      'mm-ribbon-tabs--text-only': textOnly,
      'mm-ribbon-tabs--short-labels': shortLabels,
    }"
    role="tablist"
    data-testid="mindmap-ribbon-tabs"
  >
    <button
      v-for="tab in visibleTabs"
      :key="tab"
      type="button"
      class="mm-ribbon-tabs__tab"
      role="tab"
      :class="{
        'is-active': !quiet && activeTab === tab,
        'mm-ribbon-tabs__tab--ai': tab === 'ai',
      }"
      :aria-selected="!quiet && activeTab === tab"
      :aria-controls="MIND_MAP_RIBBON_TOOLS_ID"
      :aria-expanded="!quiet && activeTab === tab ? expanded : undefined"
      :title="tabTitle(tab)"
      :data-testid="`mindmap-ribbon-tab-${tab}`"
      @click="emit('update:activeTab', tab)"
    >
      <span class="mm-ribbon-tabs__inner">
        <span
          v-if="!textOnly"
          class="mm-ribbon-tabs__glyph"
          :class="`mm-ribbon-tabs__glyph--${tab}`"
          aria-hidden="true"
        >
          <MindMapRibbonAiMark v-if="tab === 'ai'" />
          <component
            :is="lucideTabIcon(tab)"
            v-else
            class="mm-ribbon-tabs__glyph-icon"
            :stroke-width="2.4"
          />
        </span>
        <MmToolbarLabel
          class="mm-ribbon-tabs__label"
          :k="tabLabelKey(tab)"
        />
      </span>
    </button>
  </div>
</template>

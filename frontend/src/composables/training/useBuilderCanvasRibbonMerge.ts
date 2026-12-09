/**
 * On the course-builder route, canvas tab clicks drive the shared ribbon.
 * Course tools stay up until a canvas tab is chosen.
 */
import { type ComputedRef, type Ref, computed, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'

import type { MindMapRibbonTabId } from '@/canvas-ribbon/mindMapRibbonTypes'
import { isTrainingBuilderPath } from '@/utils/trainingClient'

import {
  builderFullCanvas,
  builderRibbonToolOwner,
  claimBuilderCanvasRibbon,
} from './builderCanvasRibbon'

export function useBuilderCanvasRibbonMerge(ribbon: {
  classic: Ref<boolean>
  selectTab: (tab: MindMapRibbonTabId) => void
  setActiveTab: (tab: MindMapRibbonTabId) => void
  setClassic: (open: boolean) => void
  /** False when this bar draws on the slide, so the course tool row stays put. */
  mergeIntoCourse?: ComputedRef<boolean>
}): {
  inBuilder: ComputedRef<boolean>
  quietCanvasTabs: ComputedRef<boolean>
  onRibbonTab: (tab: MindMapRibbonTabId) => void
} {
  const route = useRoute()
  const inBuilder = computed(() => isTrainingBuilderPath(route.path))
  const mergeIntoCourse = ribbon.mergeIntoCourse ?? computed(() => true)
  const quietCanvasTabs = computed(
    () => inBuilder.value && builderRibbonToolOwner.value !== 'canvas'
  )
  let release: (() => void) | null = null

  function syncHost(): void {
    const should = inBuilder.value && mergeIntoCourse.value
    if (should && !release) {
      release = claimBuilderCanvasRibbon()
      return
    }
    if (!should && release) {
      release()
      release = null
    }
  }

  function onRibbonTab(tab: MindMapRibbonTabId): void {
    if (builderFullCanvas.value) {
      ribbon.selectTab(tab)
      return
    }
    if (inBuilder.value && builderRibbonToolOwner.value !== 'canvas') {
      ribbon.setActiveTab(tab)
      ribbon.setClassic(true)
      builderRibbonToolOwner.value = 'canvas'
      return
    }
    ribbon.selectTab(tab)
    if (inBuilder.value) {
      builderRibbonToolOwner.value = ribbon.classic.value ? 'canvas' : 'course'
    }
  }

  watch([inBuilder, mergeIntoCourse], syncHost, { immediate: true, flush: 'sync' })

  onUnmounted(() => {
    release?.()
    release = null
  })

  return { inBuilder, quietCanvasTabs, onRibbonTab }
}

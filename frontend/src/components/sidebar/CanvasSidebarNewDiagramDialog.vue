<script setup lang="ts">
/**
 * Canvas sidebar type picker. Choosing a card asks the open canvas to start
 * a blank diagram of that type after the live canvas is saved.
 */
import { FilePlus2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import DiagramPreviewSvg from '@/components/mindgraph/DiagramPreviewSvg.vue'
import { eventBus } from '@/composables/core/useEventBus'
import {
  advancedDiagramCards,
  eightThinkingMapCards,
  isLandingDiagramComingSoon,
} from '@/config/landingQuickAccess'
import type { DiagramType } from '@/types'

const visible = defineModel<boolean>({ required: true })

function pick(type: DiagramType): void {
  if (isLandingDiagramComingSoon(type)) {
    return
  }
  visible.value = false
  eventBus.emit('canvas:new_diagram_requested', { diagramType: type })
}
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    ribbon="新建图示"
    ribbon-key="sidebar.newDiagram"
    title="选择图示"
    title-key="sidebar.newDiagramSelect"
    line1="选择图示类型开始创建"
    line1-key="canvas.emptyState"
    width="min(840px, 94vw)"
    top="8vh"
    :icon="FilePlus2"
    above-canvas-chrome
    dialog-class="canvas-new-diagram-dialog"
  >
    <div class="canvas-new-diagram">
      <div class="canvas-new-diagram__grid">
        <template
          v-for="item in eightThinkingMapCards"
          :key="item.type"
        >
          <button
            type="button"
            class="canvas-new-diagram__card"
            :data-diagram-type="item.type"
            @click="pick(item.type)"
          >
            <div class="canvas-new-diagram__preview">
              <DiagramPreviewSvg :type="item.type" />
            </div>
            <span class="canvas-new-diagram__title">
              <I18nText
                :k="item.titleKey"
                primary-only
              />
            </span>
          </button>
        </template>
      </div>
      <div class="canvas-new-diagram__grid canvas-new-diagram__grid--advanced">
        <template
          v-for="item in advancedDiagramCards"
          :key="item.type"
        >
          <I18nTooltip
            v-if="isLandingDiagramComingSoon(item.type)"
            k="landing.diagramGrid.comingSoon"
            :trigger="['hover', 'click']"
          >
            <button
              type="button"
              class="canvas-new-diagram__card is-coming-soon"
              aria-disabled="true"
              :data-diagram-type="item.type"
              @click="pick(item.type)"
            >
              <div class="canvas-new-diagram__preview">
                <DiagramPreviewSvg :type="item.type" />
              </div>
              <span class="canvas-new-diagram__title">
                <I18nText
                  :k="item.titleKey"
                  primary-only
                />
              </span>
            </button>
          </I18nTooltip>
          <button
            v-else
            type="button"
            class="canvas-new-diagram__card"
            :data-diagram-type="item.type"
            @click="pick(item.type)"
          >
            <div class="canvas-new-diagram__preview">
              <DiagramPreviewSvg :type="item.type" />
            </div>
            <span class="canvas-new-diagram__title">
              <I18nText
                :k="item.titleKey"
                primary-only
              />
            </span>
          </button>
        </template>
      </div>
    </div>
  </SwissGlassDialog>
</template>

<style scoped>
.canvas-new-diagram {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 4px 4px 8px;
}

.canvas-new-diagram__grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.canvas-new-diagram__grid--advanced {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.canvas-new-diagram__card {
  appearance: none;
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 8px;
  border: 1px solid #e7e5e4;
  border-radius: 12px;
  background: #fff;
  color: #44403c;
  cursor: pointer;
  text-align: start;
  font: inherit;
}

.canvas-new-diagram__card:hover {
  border-color: #a8a29e;
  background: #fafaf9;
}

.canvas-new-diagram__card.is-coming-soon {
  opacity: 0.55;
  cursor: not-allowed;
}

.canvas-new-diagram__preview {
  height: 72px;
  overflow: hidden;
  border-radius: 8px;
  background: #f5f5f4;
}

.canvas-new-diagram__preview :deep(.diagram-preview) {
  width: 100%;
  height: 100%;
}

.canvas-new-diagram__title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
}

@media (max-width: 720px) {
  .canvas-new-diagram__grid,
  .canvas-new-diagram__grid--advanced {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

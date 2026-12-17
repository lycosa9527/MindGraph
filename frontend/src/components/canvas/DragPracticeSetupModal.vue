<script setup lang="ts">
/**
 * Setup chooser before drag practice on the standalone canvas.
 * The course builder uses the same choices in the interaction column.
 */
import { GripHorizontal } from '@lucide/vue'

import AiGenerateGlassHero from '@/components/canvas/AiGenerateGlassHero.vue'
import DragPracticeSetupChoices from '@/components/canvas/DragPracticeSetupChoices.vue'
import {
  closeDragPracticeSetup,
  dragPracticeSetupOpen,
} from '@/composables/mindMap/useDragPractice'
</script>

<template>
  <Teleport to="body">
    <div
      v-if="dragPracticeSetupOpen"
      class="mm-canvas-center-modal"
      role="presentation"
      @click.self="closeDragPracticeSetup()"
    >
      <aside
        class="mind-map-side-rail-panel mind-map-side-panel learning-sheet-glass-panel pointer-events-auto ai-gen-shell ai-gen-shell--learningSheet"
        :aria-label="$t('canvas.dragPractice.title')"
      >
        <AiGenerateGlassHero
          :icon="GripHorizontal"
          :badge="GripHorizontal"
          title-key="canvas.dragPractice.title"
          line1-key="canvas.dragPractice.setupHint"
          @close="closeDragPracticeSetup()"
        />

        <div class="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <DragPracticeSetupChoices />
        </div>
      </aside>
    </div>
  </Teleport>
</template>

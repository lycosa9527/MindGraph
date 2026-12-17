<script setup lang="ts">
import { ElButton } from 'element-plus'

import { FileDown, Paintbrush, Search } from '@lucide/vue'

import { useLanguage } from '@/composables'
import {
  builderCanPaint,
  builderExportOpen,
  builderFindOpen,
  builderPainterArm,
  builderPainting,
} from '@/composables/training/trainingBuilderPanels'

export type BuilderRibbonCommand = 'paint' | 'find' | 'export'

defineProps<{
  commands: readonly BuilderRibbonCommand[]
}>()

const { t } = useLanguage()

function armPainter(): void {
  builderPainterArm.value += 1
}

function openFind(): void {
  builderFindOpen.value = true
}

function openExport(): void {
  builderExportOpen.value = true
}
</script>

<template>
  <ElButton
    v-if="commands.includes('paint')"
    size="small"
    class="admin-swiss-btn"
    :class="{ 'is-on': builderPainting }"
    :disabled="!builderCanPaint && !builderPainting"
    :title="`${t('training.builder.formatPainter')} (Ctrl+Shift+C)`"
    @click="armPainter"
  >
    <Paintbrush
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.formatPainter" />
  </ElButton>
  <ElButton
    v-if="commands.includes('find')"
    size="small"
    class="admin-swiss-btn"
    :title="`${t('training.builder.findReplace')} (Ctrl+H)`"
    @click="openFind"
  >
    <Search
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.find" />
  </ElButton>
  <ElButton
    v-if="commands.includes('export')"
    size="small"
    class="admin-swiss-btn"
    @click="openExport"
  >
    <FileDown
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.export" />
  </ElButton>
</template>

<style scoped src="./trainingBuilderRibbon.css"></style>

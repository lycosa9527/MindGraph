<script setup lang="ts">
/**
 * 个人图库: the signed-in user's saved diagrams. A click inserts that diagram on this slide.
 */
import { computed, ref, watch } from 'vue'

import { ElButton, ElPopover } from 'element-plus'

import { ChevronDown, Library } from '@lucide/vue'

import TrainingBuilderFullCanvasToggle from '@/components/training/TrainingBuilderFullCanvasToggle.vue'
import { useLanguage } from '@/composables'
import { stepOffersFullCanvas } from '@/composables/training/trainingFullCanvas'
import { placeLibraryDiagram } from '@/composables/training/trainingLibraryInsert'
import { type SavedDiagram, useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const { t } = useLanguage()
const saved = useSavedDiagramsStore()
const builder = useTrainingBuilderStore()
const open = ref(false)
const query = ref('')
const busyId = ref('')
const failed = ref(false)

const offersFullCanvas = computed(() => stepOffersFullCanvas(props.step))

const shown = computed(() => {
  const needle = query.value.trim().toLowerCase()
  const list = saved.diagrams
  if (!needle) return list
  return list.filter((row) => row.title.toLowerCase().includes(needle))
})

watch(open, (visible) => {
  if (!visible) return
  failed.value = false
  query.value = ''
  void saved.fetchDiagrams(1, 50, { force: true }).then((loaded) => {
    if (!loaded && saved.diagrams.length === 0) failed.value = true
  })
})

function typeLabel(diagram: SavedDiagram): string {
  const key = `sidebar.diagramType.${diagram.diagram_type}`
  const label = String(t(key))
  return label === key ? diagram.diagram_type : label
}

async function insert(diagram: SavedDiagram): Promise<void> {
  if (busyId.value) return
  const step = props.step
  busyId.value = diagram.id
  failed.value = false
  const result = await saved.getDiagram(diagram.id)
  if (!result.ok) {
    failed.value = true
    busyId.value = ''
    return
  }
  const placed = await placeLibraryDiagram(step, result.diagram.diagram_type, result.diagram.spec)
  busyId.value = ''
  if (!placed) {
    failed.value = true
    return
  }
  builder.wake()
  open.value = false
}
</script>

<template>
  <ElPopover
    v-model:visible="open"
    trigger="click"
    placement="bottom-start"
    :width="280"
    popper-class="training-stone-popper training-stone-popper--roomy"
  >
    <template #reference>
      <ElButton
        size="small"
        class="admin-swiss-btn"
        :aria-label="t('training.builder.library')"
        :aria-expanded="open"
      >
        <Library
          :size="15"
          aria-hidden="true"
        />
        <I18nText k="training.builder.library" />
        <ChevronDown
          class="library-pick__chevron"
          :class="{ 'is-open': open }"
          :size="12"
          aria-hidden="true"
        />
      </ElButton>
    </template>
    <TrainingBuilderFullCanvasToggle
      v-if="offersFullCanvas"
      :step="step"
    />
    <input
      v-model="query"
      type="search"
      class="library-pick__search"
      :placeholder="t('training.builder.librarySearch')"
      :aria-label="t('training.builder.librarySearch')"
    />
    <p
      v-if="saved.isLoading && saved.diagrams.length === 0"
      class="library-pick__note"
    >
      <I18nText k="common.loading" />
    </p>
    <p
      v-else-if="failed && shown.length === 0"
      class="library-pick__note"
    >
      <I18nText k="training.builder.libraryFailed" />
    </p>
    <p
      v-else-if="shown.length === 0"
      class="library-pick__note"
    >
      <I18nText
        :k="query.trim() ? 'training.builder.libraryNoMatch' : 'training.builder.libraryEmpty'"
      />
    </p>
    <div
      v-else
      class="library-pick__list"
      role="listbox"
      :aria-label="t('training.builder.library')"
    >
      <button
        v-for="diagram in shown"
        :key="diagram.id"
        type="button"
        role="option"
        class="library-pick__row"
        :disabled="Boolean(busyId)"
        :aria-busy="busyId === diagram.id"
        @click="insert(diagram)"
      >
        <span class="library-pick__title">{{ diagram.title }}</span>
        <span class="library-pick__type">{{ typeLabel(diagram) }}</span>
      </button>
    </div>
    <p
      v-if="failed && shown.length > 0"
      class="library-pick__note library-pick__note--fail"
    >
      <I18nText k="training.builder.libraryFailed" />
    </p>
  </ElPopover>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped>
.library-pick__search {
  box-sizing: border-box;
  width: 100%;
  margin-bottom: 0.45rem;
  padding: 0.35rem 0.5rem;
  border: 1px solid #d6d3d1;
  border-radius: 6px;
  background: #fff;
  color: #1c1917;
  font-size: 0.75rem;
}
.library-pick__search:focus {
  outline: 2px solid #1c1917;
  outline-offset: 1px;
}
.library-pick__note {
  margin: 0;
  color: #78716c;
  font-size: 0.75rem;
}
.library-pick__note--fail {
  margin-top: 0.4rem;
}
.library-pick__list {
  display: flex;
  max-height: 16rem;
  flex-direction: column;
  gap: 0.1rem;
  overflow-y: auto;
}
.library-pick__row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.1rem;
  width: 100%;
  padding: 0.35rem 0.4rem;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #44403c;
  text-align: left;
  cursor: pointer;
}
.library-pick__row:hover:not(:disabled) {
  background: #f5f5f4;
  color: #1c1917;
}
.library-pick__row:disabled {
  cursor: default;
  opacity: 0.6;
}
.library-pick__title {
  max-width: 100%;
  overflow: hidden;
  font-size: 0.78rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.library-pick__type {
  color: #78716c;
  font-size: 0.68rem;
}
.library-pick__chevron {
  flex-shrink: 0;
  transition: transform 0.12s ease;
}
.library-pick__chevron.is-open {
  transform: rotate(180deg);
}
</style>

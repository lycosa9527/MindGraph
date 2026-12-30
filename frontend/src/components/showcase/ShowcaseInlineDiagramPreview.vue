<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { Loader2 } from '@lucide/vue'

import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import DiagramSessionProvider from '@/components/diagram/DiagramSessionProvider.vue'
import { useLanguage } from '@/composables'
import { readShowcaseMindMapCanvasMode } from '@/utils/mindMapCanvasMode'
import {
  cloneShowcaseDiagramSpec,
  fetchDiagramSpecPngBlob,
  resolveShowcaseDiagramType,
} from '@/utils/showcaseDiagramThumbnail'

const showcaseMindMapCanvasMode = readShowcaseMindMapCanvasMode()

const props = defineProps<{
  spec: Record<string, unknown> | null
  diagramType?: string | null
  thumbnailUrl?: string | null
  emptyLabelKey?: string
  /** Small host: fit the diagram to the box, without editor chrome insets. */
  tightFit?: boolean
  /** View only: select, pan, and zoom. No node drag or text edit. */
  browse?: boolean
}>()

const { t } = useLanguage()

const isReady = ref(false)
const hasError = ref(false)
const canvasMounted = ref(false)
const hostEl = ref<HTMLElement | null>(null)
const previewNonce = ref(0)
let loadToken = 0
let resizeObserver: ResizeObserver | null = null

const emptyLabel = computed(() =>
  String(t(props.emptyLabelKey ?? 'showcase.publishModal.templatePreviewEmpty'))
)

const showThumbnailPlaceholder = computed(
  () => Boolean(props.thumbnailUrl) && !isReady.value && !hasError.value
)

const previewSpec = computed(() => {
  if (!props.spec) return null
  return cloneShowcaseDiagramSpec(props.spec)
})

const previewDiagramType = computed(() => {
  if (!previewSpec.value) return null
  return resolveShowcaseDiagramType(previewSpec.value, props.diagramType)
})

const previewSessionKey = computed(() => {
  if (!previewSpec.value || !previewDiagramType.value) return 'empty'
  return `${previewDiagramType.value}:${previewNonce.value}`
})

function hostHasSize(): boolean {
  const el = hostEl.value
  return Boolean(el && el.clientWidth > 8 && el.clientHeight > 8)
}

function mountWhenSized(token: number): void {
  if (token !== loadToken) return
  if (!props.spec) {
    canvasMounted.value = false
    isReady.value = false
    return
  }
  if (!hostHasSize()) {
    canvasMounted.value = false
    isReady.value = false
    return
  }
  canvasMounted.value = true
  requestAnimationFrame(() => {
    if (token !== loadToken) return
    isReady.value = true
  })
}

watch(
  () => [props.spec, props.diagramType] as const,
  ([spec]) => {
    const token = ++loadToken
    previewNonce.value += 1
    isReady.value = false
    hasError.value = false
    canvasMounted.value = false
    if (!spec) return
    void nextTick(() => mountWhenSized(token))
  },
  { immediate: true }
)

onMounted(() => {
  resizeObserver = new ResizeObserver(() => {
    mountWhenSized(loadToken)
  })
  if (hostEl.value) resizeObserver.observe(hostEl.value)
  mountWhenSized(loadToken)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
})

async function captureThumbnail(): Promise<Blob | null> {
  if (!previewSpec.value || !previewDiagramType.value) return null
  return fetchDiagramSpecPngBlob(previewSpec.value, previewDiagramType.value)
}

defineExpose({ captureThumbnail })
</script>

<template>
  <div
    ref="hostEl"
    class="showcase-inline-diagram-preview flex h-full min-h-0 flex-col bg-gray-50"
  >
    <div
      v-if="!spec"
      class="flex flex-1 flex-col items-center justify-center px-6 text-center text-gray-400"
    >
      <p class="text-sm">{{ emptyLabel }}</p>
    </div>
    <div
      v-else
      class="relative min-h-0 flex-1"
    >
      <img
        v-if="showThumbnailPlaceholder && thumbnailUrl"
        :src="thumbnailUrl"
        alt=""
        class="absolute inset-0 z-0 h-full w-full object-contain p-4"
      />
      <DiagramSessionProvider
        v-if="canvasMounted && previewSpec && previewDiagramType"
        :key="previewSessionKey"
        mode="readonly"
        :mind-map-canvas-mode="showcaseMindMapCanvasMode"
        :spec="previewSpec"
        :diagram-type="previewDiagramType"
      >
        <DiagramCanvasHost
          class="relative z-1"
          :show-minimap="false"
          :fit-view-on-init="true"
          :tight-fit="props.tightFit === true"
          :browse-mode="props.browse === true"
          :hand-tool-active="props.browse !== true"
          :presentation-hand-pan-mode="props.browse !== true"
        />
        <slot name="chrome" />
      </DiagramSessionProvider>
      <div
        v-if="!isReady && !hasError"
        class="absolute inset-0 z-10 flex items-center justify-center bg-gray-50/80 text-gray-500"
      >
        <Loader2 class="mr-2 h-5 w-5 animate-spin" />
        <span class="text-sm"><I18nText k="showcase.detail.diagramPreviewLoading" /></span>
      </div>
      <div
        v-else-if="hasError"
        class="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 px-6 text-center text-gray-400"
      >
        <img
          v-if="thumbnailUrl"
          :src="thumbnailUrl"
          alt=""
          class="max-h-[55%] max-w-full object-contain opacity-90"
        />
        <p class="text-sm"><I18nText k="showcase.detail.diagramPreviewFailed" /></p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.showcase-inline-diagram-preview :deep(.diagram-canvas),
.showcase-inline-diagram-preview :deep(.vue-flow) {
  width: 100%;
  height: 100%;
  min-height: 0;
}

.showcase-inline-diagram-preview :deep(.diagram-canvas--hand-tool),
.showcase-inline-diagram-preview :deep(.diagram-canvas--hand-tool .vue-flow__pane) {
  cursor: grab;
}

.showcase-inline-diagram-preview :deep(.diagram-canvas--hand-tool .vue-flow__pane:active) {
  cursor: grabbing;
}
</style>

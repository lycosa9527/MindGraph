/**
 * Shared in-flight state for canvas node image generation.
 * The ring overlay and toolbar both read this so generation can outlive selection.
 */
import { computed, ref } from 'vue'

const generatingNodeId = ref<string | null>(null)
let abortController: AbortController | null = null
let generationSeq = 0
let activeSeq = 0

export function abortCanvasNodeImageGeneration(): void {
  abortController?.abort()
  abortController = null
  generatingNodeId.value = null
  activeSeq = 0
}

export function useCanvasNodeImageGeneration() {
  const isGenerating = computed(() => generatingNodeId.value != null)

  function begin(nodeId: string): { signal: AbortSignal; seq: number } {
    abortController?.abort()
    abortController = new AbortController()
    generationSeq += 1
    activeSeq = generationSeq
    generatingNodeId.value = nodeId
    return { signal: abortController.signal, seq: activeSeq }
  }

  function finish(seq: number): void {
    if (activeSeq !== seq) return
    generatingNodeId.value = null
    abortController = null
  }

  return {
    generatingNodeId,
    isGenerating,
    begin,
    finish,
  }
}

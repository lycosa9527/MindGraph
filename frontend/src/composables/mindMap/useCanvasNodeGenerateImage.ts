/**
 * Generate a node illustration from a prefilled diagram-context prompt and attach it.
 */
import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { isCollabGuestAiBlocked } from '@/composables/collab/useCollabGuestAiGate'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isPlaceholderText } from '@/composables/editor/placeholderText'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useCanvasNodeImageGeneration } from '@/composables/mindMap/canvasNodeImageGeneration'
import { useSavedDiagramsStore } from '@/stores'
import { authFetch } from '@/utils/api'
import { sanitizeMindMapImageUrl } from '@/utils/mindMapAdornments'
import { buildNodeGenerateImagePrompt } from '@/utils/nodeGenerateImagePrompt'

function formatHttpErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string' && message.trim()) return message
  }
  return fallback
}

export function useCanvasNodeGenerateImage() {
  const { t, currentLanguage, promptLanguage } = useLanguage()
  const notify = useNotifications()
  const diagramStore = useDiagramSession()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { requireCapability } = useLearningAiGate()
  const generation = useCanvasNodeImageGeneration()

  function canGenerateForNode(nodeId: string | null): boolean {
    if (!nodeId) return false
    if (generation.isGenerating.value) return false
    if (!requireCapability('ai_assist')) return false
    if (
      isCollabGuestAiBlocked(diagramStore.collabSessionActive, diagramStore.collabIsDiagramOwner)
    ) {
      notify.warningKey('canvas.toolbar.collabAiBlocked')
      return false
    }
    const node = diagramStore.data?.nodes?.find((item) => item.id === nodeId)
    const label = (node?.text ?? '').trim()
    if (!label || isPlaceholderText(label)) {
      notify.warningKey('canvas.floatingToolbar.generateImageNeedsNode')
      return false
    }
    return true
  }

  function promptForNode(nodeId: string): string {
    return (
      buildNodeGenerateImagePrompt({
        nodes: diagramStore.data?.nodes ?? [],
        connections: diagramStore.data?.connections ?? [],
        nodeId,
        diagramType: diagramStore.type,
        locale: currentLanguage.value,
        t,
      }) ?? ''
    )
  }

  function nodeStillOnCanvas(
    nodeId: string,
    diagramType: string | null,
    diagramId: string
  ): boolean {
    if ((diagramStore.type ?? '') !== (diagramType ?? '')) return false
    const currentId = savedDiagramsStore.activeDiagramId?.trim() ?? ''
    if (diagramId && currentId !== diagramId) return false
    return Boolean(diagramStore.data?.nodes?.some((item) => item.id === nodeId))
  }

  async function generateAndAttach(nodeId: string): Promise<boolean> {
    if (!canGenerateForNode(nodeId)) return false
    const prompt = promptForNode(nodeId).trim()
    if (!prompt) {
      notify.warningKey('canvas.nodeGenerateImage.failed')
      return false
    }

    const startedType = diagramStore.type
    const startedDiagramId = savedDiagramsStore.activeDiagramId?.trim() ?? ''
    const { signal, seq } = generation.begin(nodeId)
    try {
      const node = diagramStore.data?.nodes?.find((item) => item.id === nodeId)
      const body: Record<string, unknown> = {
        prompt,
        language: promptLanguage.value,
        diagram_type: diagramStore.type,
        node_id: nodeId,
        node_label: (node?.text ?? '').trim(),
      }
      if (startedDiagramId) body.diagram_id = startedDiagramId

      const response = await authFetch('/api/canvas/generate_node_image', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal,
      })
      if (signal.aborted) return false
      const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null
      if (!response.ok) {
        if (response.status === 402 || payload?.error_type === 'thinking_coin_insufficient') {
          eventBus.emit('thinking_coins:insufficient', {})
        }
        notify.warning(formatHttpErrorDetail(payload?.detail, t('canvas.nodeGenerateImage.failed')))
        return false
      }
      applyThinkingCoinMutation(extractThinkingCoinsFooter(payload))
      const dataUrl =
        typeof payload?.image_data_url === 'string' ? payload.image_data_url.trim() : ''
      const sanitized = sanitizeMindMapImageUrl(dataUrl)
      if (!sanitized) {
        notify.warningKey('canvas.nodeGenerateImage.failed')
        return false
      }
      if (!nodeStillOnCanvas(nodeId, startedType, startedDiagramId)) {
        return false
      }
      const ok = diagramStore.setMindMapNodeImage(nodeId, sanitized)
      if (!ok) {
        notify.warningKey('canvas.ribbon.imageInvalid')
        return false
      }
      notify.successKey('canvas.nodeGenerateImage.applied')
      return true
    } catch {
      if (signal.aborted) return false
      notify.warningKey('canvas.nodeGenerateImage.failed')
      return false
    } finally {
      generation.finish(seq)
    }
  }

  return {
    isGenerating: generation.isGenerating,
    generateAndAttach,
  }
}

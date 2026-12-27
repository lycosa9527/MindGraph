/**
 * Mind-map AI generate — 专业程度 instructions, not classic 学段.
 */
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useAutoComplete } from '@/composables/editor/useAutoComplete'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import {
  mergeMindMapAudienceInstructions,
  resolveMindMapAudienceInstructions,
} from '@/composables/mindMap/audience/aiContentLevelInstructions'
import { openNovakConceptMapGenerateModal } from '@/composables/novakConceptMap/useNovakConceptMapGenerate'
import { useAiContentLevelStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useUIStore } from '@/stores/ui'

export function useMindMapAudienceGenerate() {
  const diagramStore = useDiagramSession()
  const savedDiagramsStore = useSavedDiagramsStore()
  const aiContentLevelStore = useAiContentLevelStore()
  const uiStore = useUIStore()
  const authStore = useAuthStore()
  const { t } = useLanguage()
  const notify = useNotifications()
  const { isGenerating: isAIGenerating, autoComplete, validateForAutoComplete } = useAutoComplete()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { requireCapability } = useLearningAiGate()

  async function handleMindMapAiGenerate(options?: {
    generationInstructions?: string
    topicOverride?: string
    isLearningSheet?: boolean
  }): Promise<void> {
    if (diagramStore.type === 'concept_map') {
      openNovakConceptMapGenerateModal()
      return
    }
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return
    }
    if (!requireCapability('topic_generate')) return
    if (!guardCollabGuestAi()) {
      return
    }
    const validation = validateForAutoComplete({
      generationInstructions: options?.generationInstructions,
      topicOverride: options?.topicOverride,
    })
    if (!validation.valid) {
      notify.warning(validation.error || t('canvas.toolbar.cannotGenerate'))
      return
    }

    const levelAtGenerate = aiContentLevelStore.level
    const audienceBlock = resolveMindMapAudienceInstructions(uiStore.promptLanguage)
    const generationInstructions = mergeMindMapAudienceInstructions(
      audienceBlock,
      options?.generationInstructions
    )
    const generatedDiagramKey = aiContentLevelStore.diagramKey(savedDiagramsStore.activeDiagramId)

    const result = await autoComplete({
      promptSuffix:
        diagramStore.isLearningSheet || options?.isLearningSheet ? ' 半成品' : undefined,
      generationInstructions,
      topicOverride: options?.topicOverride,
    })
    if (result.success) {
      aiContentLevelStore.markDiagramGenerated(generatedDiagramKey, levelAtGenerate)
      aiContentLevelStore.migrateGeneratedLevel(
        generatedDiagramKey,
        savedDiagramsStore.activeDiagramId
      )
    } else if (result.error) {
      console.error('Mind-map auto-complete failed:', result.error)
    }
  }

  return {
    isAIGenerating,
    handleMindMapAiGenerate,
  }
}

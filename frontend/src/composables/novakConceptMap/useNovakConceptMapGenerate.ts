/**
 * Composable driving the Novak concept-map Focus Question AI generation modal.
 *
 * Streams `POST /api/generate_graph/stream` directly with `diagram_type: 'concept_map'`
 * (handled by backend `NovakConceptMapAgent`), renders live 5-stage SSE progress,
 * and loads the resulting Canvas Persist Spec directly into the active diagram session.
 */
import { computed, ref } from 'vue'

import { useDiagramKnowledgeSelection } from '@/composables/canvas/useDiagramKnowledgeSelection'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import {
  dismissReplacingNotification,
  showReplacingNotification,
} from '@/composables/core/notifications'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { resolvePaintDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isPlaceholderText } from '@/composables/editor/placeholderText'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { applyThemeToConceptMapSpec } from '@/config/novakConceptMapStyle'
import { diagramGenerationLanguages } from '@/diagramBilingual/generationRequest'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import { useAuthStore } from '@/stores/auth'
import { stripConceptMapFocusQuestionPrefix } from '@/stores/diagram/diagramDefaultLabels'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  extractFailureFromPayload,
  resolveGenerateGraphErrorMessage,
} from '@/utils/generateGraphErrors'
import {
  type GenerateGraphCompletePayload,
  consumeGenerateGraphStream,
} from '@/utils/generateGraphStream'
import {
  noteOrgGenerationCacheResult,
  withOrgGenerationCacheBypass,
} from '@/utils/orgGenerationCache'

const isOpen = ref(false)
const focusQuestionInput = ref('')
const isGenerating = ref(false)
const stageMessage = ref('')
const stageIndex = ref(0)
const stageTotal = ref(5)
const errorMessage = ref('')
let activeAbortController: AbortController | null = null

function extractCurrentCanvasFocusQuestion(): string {
  const diagramStore = resolvePaintDiagramSession()
  const nodes = diagramStore.data?.nodes ?? []
  const focusNode = nodes.find(
    (node) =>
      node.id === 'focus-question' ||
      node.data?.novakRole === 'focus_question' ||
      node.id === 'topic' ||
      node.type === 'topic'
  )
  const raw = (focusNode?.text ?? '').trim()
  const stripped = stripConceptMapFocusQuestionPrefix(raw).trim()
  if (!stripped || isPlaceholderText(stripped)) {
    return ''
  }
  return stripped
}

/** Open the Novak Focus Question generation modal from any canvas AI trigger. */
export function openNovakConceptMapGenerateModal(initialQuestion?: string): void {
  errorMessage.value = ''
  if (!isGenerating.value) {
    stageMessage.value = ''
    stageIndex.value = 0
    stageTotal.value = 5
    const preset =
      typeof initialQuestion === 'string' && initialQuestion.trim()
        ? initialQuestion.trim()
        : extractCurrentCanvasFocusQuestion()
    focusQuestionInput.value = preset
  }
  isOpen.value = true
}

/** Close the modal; keeps in-flight generation cancellable if explicitly cancelled. */
export function closeNovakConceptMapGenerateModal(): void {
  if (isGenerating.value) {
    return
  }
  isOpen.value = false
  errorMessage.value = ''
}

export function useNovakConceptMapGenerate() {
  const authStore = useAuthStore()
  const llmResultsStore = useLLMResultsStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { packageIdForGenerate } = useDiagramKnowledgeSelection()
  const { customLlmEnabled } = useOrgCustomLlm()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { requireCapability } = useLearningAiGate()
  const { t } = useLanguage()
  const notify = useNotifications()

  const progressPercent = computed(() => {
    if (!isGenerating.value) return 0
    if (stageTotal.value <= 0) return 15
    if (stageIndex.value <= 0) return 12
    return Math.min(96, Math.round((stageIndex.value / stageTotal.value) * 92))
  })

  function cancelGeneration(): void {
    activeAbortController?.abort()
    activeAbortController = null
    isGenerating.value = false
    stageMessage.value = ''
    stageIndex.value = 0
    dismissReplacingNotification()
    notify.infoKey('notification.generationCancelled')
  }

  async function readHttpError(response: Response): Promise<string> {
    const body = await response.json().catch(() => ({ detail: 'Request failed' }))
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail
    }
    return `HTTP ${response.status}`
  }

  function applyGeneratedSpec(payload: GenerateGraphCompletePayload): boolean {
    const spec = payload.spec
    if (!spec || typeof spec !== 'object') {
      return false
    }
    const diagramStore = resolvePaintDiagramSession()
    const activeTheme = diagramStore.data?._mindmap_theme
    const specToLoad = activeTheme ? applyThemeToConceptMapSpec(spec, activeTheme) : spec
    const loaded = diagramStore.loadFromSpec(specToLoad, 'concept_map')
    if (!loaded) {
      return false
    }
    noteOrgGenerationCacheResult(payload)
    return true
  }

  async function submitGeneration(customQuestion?: string): Promise<boolean> {
    if (isGenerating.value) {
      return false
    }
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return false
    }
    if (!requireCapability('topic_generate')) {
      return false
    }
    if (!guardCollabGuestAi()) {
      return false
    }

    const question = (
      typeof customQuestion === 'string' ? customQuestion : focusQuestionInput.value
    ).trim()
    if (question.length < 2) {
      errorMessage.value = String(t('focusQuestion.tooShort'))
      return false
    }

    errorMessage.value = ''
    isGenerating.value = true
    stageIndex.value = 1
    stageTotal.value = 5
    stageMessage.value = String(t('landing.international.phaseGenerating'))

    const controller = new AbortController()
    activeAbortController = controller

    try {
      const outputLanguages = diagramGenerationLanguages()
      await ensureFontsForLanguageCode(outputLanguages.language)
      if (outputLanguages.secondaryLanguage) {
        await ensureFontsForLanguageCode(outputLanguages.secondaryLanguage)
      }

      const model = canvasRunModel(llmResultsStore.canvasModelChoice, customLlmEnabled.value)
      const requestBody: Record<string, unknown> = {
        prompt: question,
        diagram_type: 'concept_map',
        language: outputLanguages.language,
        llm: model,
        request_type: 'diagram_generation',
        ...(outputLanguages.secondaryLanguage
          ? { secondary_language: outputLanguages.secondaryLanguage }
          : {}),
      }
      if (savedDiagramsStore.activeDiagramId) {
        requestBody.diagram_id = savedDiagramsStore.activeDiagramId
      }
      if (packageIdForGenerate.value !== null) {
        requestBody.knowledge_package_id = packageIdForGenerate.value
      }

      const response = await authFetch('/api/generate_graph/stream', {
        method: 'POST',
        body: JSON.stringify(withOrgGenerationCacheBypass(requestBody)),
        signal: controller.signal,
      })

      if (!response.ok) {
        const httpErr = await readHttpError(response)
        errorMessage.value = resolveGenerateGraphErrorMessage(
          httpErr,
          'http',
          t,
          'autoComplete.generationFailedRetry'
        )
        return false
      }

      let streamError: string | undefined
      let streamErrorType: string | undefined
      let completePayload: GenerateGraphCompletePayload | undefined

      const { usedStream } = await consumeGenerateGraphStream(
        response,
        {
          onProgress: (metadata) => {
            if (typeof metadata.stage_index === 'number') {
              stageIndex.value = metadata.stage_index
            }
            if (typeof metadata.stage_total === 'number' && metadata.stage_total > 0) {
              stageTotal.value = metadata.stage_total
            }
            if (metadata.message) {
              stageMessage.value = metadata.message
              showReplacingNotification(
                `[${stageIndex.value}/${stageTotal.value}] ${metadata.message}`,
                'info',
                8000
              )
            }
          },
          onComplete: (payload) => {
            completePayload = payload
          },
          onError: (message, errorType) => {
            streamError = message
            streamErrorType = errorType
          },
        },
        controller.signal
      )

      if (!usedStream) {
        completePayload = (await response.json()) as GenerateGraphCompletePayload
      }

      if (streamError) {
        errorMessage.value = resolveGenerateGraphErrorMessage(
          streamError,
          streamErrorType,
          t,
          'autoComplete.generationFailedRetry'
        )
        return false
      }

      if (!completePayload) {
        errorMessage.value = String(t('autoComplete.generationFailedRetry'))
        return false
      }

      const failure = extractFailureFromPayload(completePayload)
      if (failure) {
        errorMessage.value = resolveGenerateGraphErrorMessage(
          failure.error,
          failure.errorType,
          t,
          'autoComplete.generationFailedRetry'
        )
        return false
      }

      const applied = applyGeneratedSpec(completePayload)
      if (!applied) {
        errorMessage.value = String(t('autoComplete.generationFailedRetry'))
        return false
      }

      dismissReplacingNotification()
      isOpen.value = false
      stageMessage.value = ''
      stageIndex.value = 0
      notify.success(
        String(
          t('autoComplete.modelsReadyCount', {
            success: 1,
            total: 1,
          })
        )
      )
      return true
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') {
        return false
      }
      const raw = error instanceof Error ? error.message : 'Unknown error'
      errorMessage.value = resolveGenerateGraphErrorMessage(
        raw,
        'generation',
        t,
        'autoComplete.generationFailedRetry'
      )
      return false
    } finally {
      if (activeAbortController === controller) {
        activeAbortController = null
      }
      isGenerating.value = false
    }
  }

  return {
    isOpen,
    focusQuestionInput,
    isGenerating,
    stageMessage,
    stageIndex,
    stageTotal,
    progressPercent,
    errorMessage,
    openModal: openNovakConceptMapGenerateModal,
    closeModal: closeNovakConceptMapGenerateModal,
    cancelGeneration,
    submitGeneration,
  }
}

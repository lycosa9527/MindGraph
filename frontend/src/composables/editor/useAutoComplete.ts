/**
 * Auto-Complete Composable
 * ========================
 *
 * Handles AI-powered diagram generation (auto-complete functionality).
 *
 * Features:
 * - Runs the selected canvas model (Express by default)
 * - Disabled for collab guests (host may still generate; concept-map palette stays viewable)
 * - First-result-wins: renders immediately when first LLM completes
 * - Caches results for switching between LLM perspectives
 * - Placeholder text detection and filtering
 * - 10-minute TTL cache with validation
 *
 * Usage:
 *   const { isGenerating, autoComplete, switchToModel } = useAutoComplete()
 *
 *   // Generate with the selected model
 *   await autoComplete()
 *
 *   // Switch to different model's result
 *   switchToModel('deepseek')
 */
import { computed } from 'vue'

import { useDiagramKnowledgeSelection } from '@/composables/canvas/useDiagramKnowledgeSelection'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { showReplacingNotification } from '@/composables/core/notifications'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  AUTO_COMPLETE_VALIDATION_I18N,
  validateAutoCompleteRules,
} from '@/composables/editor/autoCompleteValidation'
import { isPlaceholderText } from '@/composables/editor/placeholderText'
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { diagramGenerationLanguages } from '@/diagramBilingual/generationRequest'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import {
  shouldReplaceLabelWithMathInsert,
  stripConceptMapFocusQuestionPrefix,
} from '@/stores/diagram/diagramDefaultLabels'
import { type ModelLoadPhase, useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  isBridgeMapPairNode,
  readBridgePairIndex,
  readBridgePairSide,
} from '@/utils/bridgeMapIdentity'
import {
  extractFailureFromPayload,
  resolveGenerateGraphErrorMessage,
  shouldNotifyGenerateGraphError,
} from '@/utils/generateGraphErrors'
import {
  type GenerateGraphCompletePayload,
  type GenerateGraphStreamPhase,
  consumeGenerateGraphStream,
} from '@/utils/generateGraphStream'
import {
  noteOrgGenerationCacheResult,
  withOrgGenerationCacheBypass,
} from '@/utils/orgGenerationCache'

/**
 * Auto-complete composable for AI diagram generation
 */
export function useAutoComplete() {
  const diagramStore = useDiagramSession()
  const llmResultsStore = useLLMResultsStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { packageIdForGenerate } = useDiagramKnowledgeSelection()
  const { t } = useLanguage()
  const notify = useNotifications()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { customLlmEnabled } = useOrgCustomLlm()
  // Expose store state
  const isGenerating = computed(() => llmResultsStore.isGenerating)
  const selectedModel = computed(() => llmResultsStore.selectedModel)
  const modelStates = computed(() => llmResultsStore.modelStates)
  const hasAnyResults = computed(() => llmResultsStore.hasAnyResults)
  const readyModels = computed(() => llmResultsStore.readyModels)

  type NodeWithText = {
    id?: string
    type?: string
    text?: string
    textSecondary?: string
    data?: Record<string, unknown>
  }

  function getNodeText(n: NodeWithText | undefined): string {
    if (!n) return ''
    return (n.text ?? (n.data as { label?: string })?.label ?? '').trim()
  }

  function getNodeGloss(n: NodeWithText | undefined): string {
    return (n?.textSecondary ?? '').trim()
  }

  /** Real user text: not empty, not a blank insert, and not this node's locale template. */
  function isUserLabel(nodeId: string | undefined, text: string): boolean {
    const trimmed = text.trim()
    if (!trimmed || isPlaceholderText(trimmed)) return false
    if (!nodeId) return true
    return !shouldReplaceLabelWithMathInsert(diagramStore.type, nodeId, trimmed)
  }

  /**
   * Extract main topic from current diagram.
   * Data stores { nodes, connections }; spec fields (topic, whole, event, etc.) are filtered out
   * on load, so we must extract from nodes for all diagram types.
   */
  function extractMainTopic(): string | null {
    const spec = diagramStore.data as Record<string, unknown> | null
    const type = diagramStore.type

    if (!spec || !type) return null

    const nodes = spec.nodes as NodeWithText[] | undefined
    if (!nodes || !Array.isArray(nodes)) return null

    // Strategy 1: bubble_map, circle_map, tree_map: topic/root node
    if (type === 'bubble_map' || type === 'circle_map' || type === 'tree_map') {
      const topicNode = nodes.find(
        (n) => n.id === 'topic' || n.id === 'tree-topic' || n.type === 'topic'
      )
      const text = getNodeText(topicNode)
      if (isUserLabel(topicNode?.id, text)) return text
    }

    // Strategy 2: Brace map: whole node (root, type 'topic')
    if (type === 'brace_map') {
      const wholeNode = nodes.find((n) => n.type === 'topic')
      const text = getNodeText(wholeNode)
      if (isUserLabel(wholeNode?.id, text)) return text
    }

    // Strategy 3: Multi-flow map: event node (id 'event')
    if (type === 'multi_flow_map') {
      const eventNode = nodes.find((n) => n.id === 'event' || n.type === 'topic')
      const text = getNodeText(eventNode)
      if (isUserLabel(eventNode?.id, text)) return text
    }

    // Strategy 4: Flow map: flow-topic node (id 'flow-topic')
    if (type === 'flow_map') {
      const topicNode = nodes.find((n) => n.id === 'flow-topic')
      const text = getNodeText(topicNode)
      if (isUserLabel(topicNode?.id, text)) return text
    }

    // Strategy 5: Double bubble map: left/right topic nodes
    if (type === 'double_bubble_map') {
      const leftNode = nodes.find((n) => n.id === 'left-topic')
      const rightNode = nodes.find((n) => n.id === 'right-topic')
      const left = getNodeText(leftNode)
      const right = getNodeText(rightNode)
      const leftValid = isUserLabel('left-topic', left)
      const rightValid = isUserLabel('right-topic', right)
      if (leftValid && rightValid) {
        return t('autoComplete.doubleBubbleTopicPair', { left, right })
      }
      if (leftValid) return left
      if (rightValid) return right
    }

    // Strategy 5b: Concept map: focus-question banner or topic node
    if (type === 'concept_map') {
      const focusNode = nodes.find(
        (n) =>
          n.id === 'focus-question' ||
          n.data?.novakRole === 'focus_question' ||
          n.id === 'topic' ||
          n.type === 'topic'
      )
      const rawFocus = getNodeText(focusNode)
      const stripped = stripConceptMapFocusQuestionPrefix(rawFocus).trim()
      if (stripped && !isPlaceholderText(stripped) && isUserLabel(focusNode?.id, rawFocus)) {
        return stripped
      }
      const rootNode = nodes.find((n) => n.data?.novakRole === 'root')
      const rootText = getNodeText(rootNode)
      if (isUserLabel(rootNode?.id, rootText)) return rootText
    }

    // Strategy 6: Fallback - find topic/center node (bubble, circle, mindmap, etc.)
    const topicNode = nodes.find(
      (n) =>
        n.type === 'topic' ||
        n.type === 'center' ||
        n.id === 'topic' ||
        n.id === 'center' ||
        n.id === 'event'
    )
    const topicText = getNodeText(topicNode)
    if (isUserLabel(topicNode?.id, topicText)) return topicText

    // Strategy 7: First non-placeholder node
    const firstValid = nodes.find((n) => isUserLabel(n.id, getNodeText(n)))
    const firstText = getNodeText(firstValid)
    if (isUserLabel(firstValid?.id, firstText)) return firstText

    return null
  }

  /**
   * Extract existing bridge map analogies from nodes.
   * spec.analogies is filtered out on load; pair sides live in pairIndex + position.
   */
  function extractBridgeMapAnalogies(): Array<{
    left: string
    right: string
    left_secondary?: string
    right_secondary?: string
    dimension_secondary?: string
  }> {
    const spec = diagramStore.data as Record<string, unknown> | null
    if (!spec || diagramStore.type !== 'bridge_map') return []

    const nodes = spec.nodes as NodeWithText[] | undefined
    if (!nodes || !Array.isArray(nodes)) return []

    const pairIndices = new Set(
      nodes
        .filter((n) => isBridgeMapPairNode(n))
        .map((n) => readBridgePairIndex(n))
        .filter((i) => i >= 0)
    )

    const result: Array<{
      left: string
      right: string
      left_secondary?: string
      right_secondary?: string
      dimension_secondary?: string
    }> = []
    for (const idx of [...pairIndices].sort((a, b) => a - b)) {
      const leftNode = nodes.find(
        (n) =>
          isBridgeMapPairNode(n) &&
          readBridgePairIndex(n) === idx &&
          readBridgePairSide(n) === 'left'
      )
      const rightNode = nodes.find(
        (n) =>
          isBridgeMapPairNode(n) &&
          readBridgePairIndex(n) === idx &&
          readBridgePairSide(n) === 'right'
      )
      const left = getNodeText(leftNode)
      const right = getNodeText(rightNode)
      if (isUserLabel(leftNode?.id, left) && isUserLabel(rightNode?.id, right)) {
        const leftSecondary = getNodeGloss(leftNode)
        const rightSecondary = getNodeGloss(rightNode)
        result.push({
          left,
          right,
          ...(leftSecondary ? { left_secondary: leftSecondary } : {}),
          ...(rightSecondary ? { right_secondary: rightSecondary } : {}),
        })
      }
    }
    const dimensionNode = nodes.find((node) => node.id === 'dimension-label')
    const dimensionSecondary = getNodeGloss(dimensionNode)
    if (dimensionSecondary && result[0]) {
      result[0].dimension_secondary = dimensionSecondary
    }
    return result
  }

  /**
   * Extract fixed dimension if user specified one.
   * For brace_map, tree_map, bridge_map: checks dimension-label node first (user-edited),
   * then falls back to spec.dimension / spec.relating_factor (preserved in metadata).
   */
  function extractFixedDimension(): string | null {
    const spec = diagramStore.data as Record<string, unknown> | null
    if (!spec) return null

    const nodes = spec.nodes as NodeWithText[] | undefined
    const supportsDimensionLabel =
      diagramStore.type === 'brace_map' ||
      diagramStore.type === 'tree_map' ||
      diagramStore.type === 'bridge_map'
    if (nodes && Array.isArray(nodes) && supportsDimensionLabel) {
      const labelNode = nodes.find((n) => n.id === 'dimension-label')
      const labelText = getNodeText(labelNode)
      if (isUserLabel('dimension-label', labelText)) {
        return labelText
      }
    }

    const dimension = typeof spec.dimension === 'string' ? spec.dimension.trim() : ''
    if (
      dimension &&
      !shouldReplaceLabelWithMathInsert(diagramStore.type, 'dimension-label', dimension)
    ) {
      return dimension
    }
    if (diagramStore.type === 'bridge_map') {
      const rf = spec.relating_factor as string | undefined
      if (rf && rf.trim() !== '' && !isPlaceholderText(rf)) {
        return rf.trim()
      }
    }
    return null
  }

  /**
   * Check if auto-complete can be triggered
   */
  function validateForAutoComplete(options?: {
    generationInstructions?: string
    topicOverride?: string
  }): { valid: boolean; error?: string } {
    const spec = diagramStore.data as Record<string, unknown> | null
    const nodes = (spec?.nodes as NodeWithText[] | undefined) ?? []
    const leftNode = nodes.find((n) => n.id === 'left-topic')
    const rightNode = nodes.find((n) => n.id === 'right-topic')
    const left = getNodeText(leftNode)
    const right = getNodeText(rightNode)
    const override = typeof options?.topicOverride === 'string' ? options.topicOverride.trim() : ''
    const mainTopic = override || extractMainTopic()

    const result = validateAutoCompleteRules({
      isGenerating: llmResultsStore.isGenerating,
      diagramType: diagramStore.type,
      hasDiagramData: Boolean(diagramStore.data),
      bridgeAnalogiesCount: extractBridgeMapAnalogies().length,
      fixedDimension: extractFixedDimension(),
      generationInstructions: (options?.generationInstructions ?? '').trim(),
      mainTopic,
      doubleBubbleLeftValid: isUserLabel('left-topic', left),
      doubleBubbleRightValid: isUserLabel('right-topic', right),
    })

    if (result.valid) {
      return { valid: true }
    }

    const i18nKey = AUTO_COMPLETE_VALIDATION_I18N[result.reason]
    return { valid: false, error: t(i18nKey) }
  }

  /**
   * Map SSE stream phase events to per-model button load phases.
   */
  function mapStreamPhaseToModelPhase(phase: GenerateGraphStreamPhase): ModelLoadPhase {
    if (phase === 'accepted') {
      return 'sending'
    }
    if (phase === 'waiting') {
      return 'waiting'
    }
    return 'streaming'
  }

  function parseGenerateResponse(
    result: GenerateGraphCompletePayload | Record<string, unknown>,
    model: string,
    requestBody: Record<string, unknown>,
    elapsed: number
  ): {
    model: string
    success: boolean
    spec?: Record<string, unknown>
    diagramType?: string
    error?: string
    errorType?: string
    elapsed: number
  } {
    const specPayload = result.spec as { success?: boolean; error?: string } | undefined
    const specLooksLikeError =
      specPayload &&
      typeof specPayload === 'object' &&
      specPayload.success === false &&
      typeof specPayload.error === 'string'

    if (result.success && result.spec && !specLooksLikeError) {
      let diagramType = result.diagram_type || requestBody.diagram_type
      if (diagramType === 'mind_map') {
        diagramType = 'mindmap'
      }

      return {
        model,
        success: true,
        spec: result.spec as Record<string, unknown>,
        diagramType: typeof diagramType === 'string' ? diagramType : undefined,
        elapsed,
      }
    }

    const failure = extractFailureFromPayload(result)
    if (failure) {
      return {
        model,
        success: false,
        error: failure.error,
        errorType: failure.errorType,
        elapsed,
      }
    }

    return {
      model,
      success: false,
      error: 'Unknown error',
      elapsed,
    }
  }

  function formatModelFailureMessage(rawError: string, errorType?: string): string {
    const message = resolveGenerateGraphErrorMessage(
      rawError,
      errorType,
      t,
      'autoComplete.generationFailedRetry'
    )
    if (message === t('autoComplete.generationFailedRetry')) {
      return message
    }
    return `${t('autoComplete.generationFailedRetry')}：${message}`
  }

  function parseHttpErrorDetail(detail: unknown): string | undefined {
    if (typeof detail === 'string') {
      return detail
    }
    if (Array.isArray(detail)) {
      return detail
        .map((item) => (typeof item === 'object' && item && 'msg' in item ? item.msg : undefined))
        .filter(Boolean)
        .join('; ')
    }
    return undefined
  }

  async function readHttpErrorMessage(response: Response): Promise<string> {
    const errorData = await response.json().catch(() => ({ detail: 'Request failed' }))
    return parseHttpErrorDetail(errorData.detail) || `HTTP ${response.status}`
  }

  /**
   * Generate diagram from a single LLM (internal)
   */
  async function generateFromSingleLLM(
    requestBody: Record<string, unknown>,
    model: string,
    signal: AbortSignal
  ): Promise<{
    model: string
    success: boolean
    spec?: Record<string, unknown>
    diagramType?: string
    error?: string
    errorType?: string
    elapsed: number
  }> {
    const startTime = Date.now()

    try {
      const streamResponse = await authFetch('/api/generate_graph/stream', {
        method: 'POST',
        body: JSON.stringify(
          withOrgGenerationCacheBypass({
            ...requestBody,
            llm: model,
          })
        ),
        signal,
      })

      if (streamResponse.ok) {
        let streamError: string | undefined
        let streamErrorType: string | undefined
        let completePayload: GenerateGraphCompletePayload | undefined

        const { usedStream } = await consumeGenerateGraphStream(
          streamResponse,
          {
            onPhase: (phase) => {
              llmResultsStore.setModelPhase(model, mapStreamPhaseToModelPhase(phase))
            },
            onProgress: (metadata) => {
              if (metadata.message) {
                const stepPrefix =
                  typeof metadata.stage_index === 'number' &&
                  typeof metadata.stage_total === 'number' &&
                  metadata.stage_total > 0
                    ? `[${metadata.stage_index}/${metadata.stage_total}] `
                    : ''
                showReplacingNotification(`${stepPrefix}${metadata.message}`, 'info', 8000)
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
          signal
        )

        if (usedStream) {
          const elapsed = (Date.now() - startTime) / 1000
          if (streamError) {
            llmResultsStore.setModelPhase(model, 'error')
            return {
              model,
              success: false,
              error: streamError,
              errorType: streamErrorType,
              elapsed,
            }
          }
          if (completePayload) {
            const parsed = parseGenerateResponse(completePayload, model, requestBody, elapsed)
            if (parsed.success) {
              noteOrgGenerationCacheResult(completePayload)
            }
            if (!parsed.success) {
              llmResultsStore.setModelPhase(model, 'error')
            }
            return parsed
          }
          llmResultsStore.setModelPhase(model, 'error')
          return { model, success: false, error: 'Stream ended without result', elapsed }
        }
      } else if (streamResponse.status >= 500) {
        const elapsed = (Date.now() - startTime) / 1000
        const errorMessage = await readHttpErrorMessage(streamResponse)
        llmResultsStore.setModelPhase(model, 'error')
        return { model, success: false, error: errorMessage, elapsed }
      } else if (streamResponse.status >= 400 && streamResponse.status < 500) {
        const elapsed = (Date.now() - startTime) / 1000
        const errorMessage = await readHttpErrorMessage(streamResponse)
        llmResultsStore.setModelPhase(model, 'error')
        return { model, success: false, error: errorMessage, elapsed }
      }

      const response = await authFetch('/api/generate_graph', {
        method: 'POST',
        body: JSON.stringify(
          withOrgGenerationCacheBypass({
            ...requestBody,
            llm: model,
          })
        ),
        signal,
      })

      const elapsed = (Date.now() - startTime) / 1000

      if (!response.ok) {
        const detailText = await readHttpErrorMessage(response)
        llmResultsStore.setModelPhase(model, 'error')
        return {
          model,
          success: false,
          error: detailText,
          elapsed,
        }
      }

      const result = await response.json()
      const parsed = parseGenerateResponse(result, model, requestBody, elapsed)
      if (parsed.success) {
        noteOrgGenerationCacheResult(result)
      }
      if (!parsed.success) {
        llmResultsStore.setModelPhase(model, 'error')
      }
      return parsed
    } catch (error) {
      const elapsed = (Date.now() - startTime) / 1000

      if (error instanceof Error && error.name === 'AbortError') {
        llmResultsStore.setModelPhase(model, 'error')
        return { model, success: false, error: 'Cancelled', elapsed }
      }

      llmResultsStore.setModelPhase(model, 'error')
      return {
        model,
        success: false,
        error: error instanceof Error ? error.message : 'Unknown error',
        elapsed,
      }
    }
  }

  /** One model per run. School override stays on qwen. Otherwise the menu selection, else Express. */
  function defaultCanvasModels(): string[] {
    return [canvasRunModel(llmResultsStore.canvasModelChoice, customLlmEnabled.value)]
  }

  /**
   * Generate the diagram with the selected canvas LLM (Express by default).
   */
  async function autoComplete(
    options: {
      modelsToRun?: string[]
      onFirstResult?: (model: string) => void
      onAllComplete?: (successCount: number, totalCount: number) => void
      onSuccess?: () => void
      onError?: (error: string) => void
      /** Append to prompt (e.g. ' 半成品' for learning sheet mode) */
      promptSuffix?: string
      /** User-specified mind map / diagram generation requirements */
      generationInstructions?: string
      /** Prefer this topic over canvas extractMainTopic (Kitty parallel rename). */
      topicOverride?: string
    } = {}
  ): Promise<{ success: boolean; error?: string }> {
    const {
      modelsToRun = defaultCanvasModels(),
      onFirstResult,
      onAllComplete,
      promptSuffix,
      generationInstructions,
      topicOverride,
    } = options

    if (!guardCollabGuestAi()) {
      return { success: false, error: 'collab_guest_ai_blocked' }
    }

    // Validate
    const validation = validateForAutoComplete({ generationInstructions, topicOverride })
    if (!validation.valid) {
      const validationError = validation.error || 'Validation failed'
      notify.warning(validationError)
      options.onError?.(validationError)
      return { success: false, error: validation.error }
    }

    // Build simple request - backend handles prompt construction
    const outputLanguages = diagramGenerationLanguages()
    const language = outputLanguages.language
    const override = typeof topicOverride === 'string' ? topicOverride.trim() : ''
    const baseTopic = override || extractMainTopic() || ''
    const instructions = (generationInstructions ?? '').trim()
    // Backend appends generation_instructions with the locale marker.
    // Do not also splice them into prompt — that duplicated 【用户要求】.
    const topic = `${baseTopic}${promptSuffix ?? ''}`

    const secondaryLanguage = outputLanguages.secondaryLanguage
    const requestBody: Record<string, unknown> = {
      prompt: topic,
      diagram_type: diagramStore.type,
      language,
      request_type: 'autocomplete',
      ...(secondaryLanguage ? { secondary_language: secondaryLanguage } : {}),
    }
    if (baseTopic && diagramStore.type !== 'concept_map') {
      requestBody.locked_topic = baseTopic
    }
    if (instructions) {
      requestBody.generation_instructions = instructions
    }
    const activeId = savedDiagramsStore.activeDiagramId
    if (activeId) {
      requestBody.diagram_id = activeId
    }
    if (packageIdForGenerate.value !== null) {
      requestBody.knowledge_package_id = packageIdForGenerate.value
    }

    // Add bridge map specific data
    if (diagramStore.type === 'bridge_map') {
      const analogies = extractBridgeMapAnalogies()
      if (analogies.length > 0) {
        requestBody.existing_analogies = analogies
      }
    }

    // Add dimension if specified
    const dimension = extractFixedDimension()
    if (dimension) {
      requestBody.fixed_dimension = dimension

      if (!topic && (diagramStore.type === 'tree_map' || diagramStore.type === 'brace_map')) {
        requestBody.dimension_only_mode = true
      }
    }

    // Generate session ID
    const newSessionId = `gen_${Date.now()}`

    // Normalize diagram type
    let diagramType = diagramStore.type || 'mindmap'
    if (diagramType === 'mind_map') {
      diagramType = 'mindmap'
    }

    // Start generation before font wait so the topic LlmPhaseRing shows immediately.
    llmResultsStore.startGeneration(newSessionId, diagramType, modelsToRun, baseTopic || null)
    const generationSessionId = llmResultsStore.sessionId

    eventBus.emit('llm:generation_started', {
      models: modelsToRun,
      diagramType,
      mainTopic: topic,
      language,
    })

    try {
      await ensureFontsForLanguageCode(language)
      if (secondaryLanguage) {
        await ensureFontsForLanguageCode(secondaryLanguage)
      }

      const abortControllers = modelsToRun.map(() => new AbortController())
      abortControllers.forEach((controller) => llmResultsStore.addAbortController(controller))

      let firstResultHandled = false

      // Process each LLM result as soon as it arrives (first-result-wins), don't wait for all 3
      const processPromises = modelsToRun.map(async (model, index) => {
        try {
          const result = await generateFromSingleLLM(
            requestBody,
            model,
            abortControllers[index].signal
          )

          if (result.success && result.spec) {
            const rendered = await llmResultsStore.handleModelSuccess(
              model,
              result.spec,
              result.diagramType || diagramType,
              result.elapsed,
              generationSessionId
            )

            if (rendered && !firstResultHandled) {
              firstResultHandled = true
              onFirstResult?.(model)
              options.onSuccess?.()

              eventBus.emit('llm:first_result_available', {
                model,
                elapsedTime: result.elapsed,
              })
            }

            eventBus.emit('llm:model_completed', {
              model,
              success: true,
              rendered,
            })
          } else {
            const displayError = formatModelFailureMessage(
              result.error || 'Unknown error',
              result.errorType
            )
            llmResultsStore.handleModelError(
              model,
              displayError,
              result.elapsed,
              result.errorType,
              generationSessionId
            )
            eventBus.emit('llm:model_completed', { model, success: false })
            if (
              import.meta.env.DEV &&
              shouldNotifyGenerateGraphError(result.error || '', result.errorType)
            ) {
              console.warn(`[AutoComplete] ${model} failed: ${displayError}`)
            }
          }
        } catch (err) {
          const reason = err instanceof Error ? err.message : 'Request failed'
          llmResultsStore.handleModelError(model, reason, 0, undefined, generationSessionId)
          eventBus.emit('llm:model_completed', { model, success: false })
          if (import.meta.env.DEV) {
            console.warn(`[AutoComplete] ${model} rejected:`, err)
          }
        } finally {
          llmResultsStore.removeAbortController(abortControllers[index])
        }
      })

      await Promise.allSettled(processPromises)

      llmResultsStore.completeGeneration()

      const successCount = llmResultsStore.runSuccessCount(modelsToRun)
      const totalCount = modelsToRun.length

      eventBus.emit('llm:generation_completed', {
        successCount,
        totalCount,
        allFailed: successCount === 0,
      })

      onAllComplete?.(successCount, totalCount)

      if (successCount === 0) {
        const failedModel = modelsToRun.find((model) => llmResultsStore.runErrorFor(model))
        const failedResult = failedModel ? llmResultsStore.runErrorFor(failedModel) : null
        const firstModelError = failedResult?.error
        const firstModelErrorType = failedResult?.errorType
        const errorMsg =
          typeof firstModelError === 'string' && firstModelError.trim()
            ? firstModelError
            : t('autoComplete.generationFailedRetry')
        if (shouldNotifyGenerateGraphError('', firstModelErrorType)) {
          notify.error(errorMsg)
        }
        options.onError?.(errorMsg)
        return { success: false, error: firstModelError || 'All models failed' }
      } else {
        const msg = t('autoComplete.modelsReadyCount', {
          success: successCount,
          total: totalCount,
        })
        notify.success(msg)
        return { success: true }
      }
    } catch (error) {
      console.error('[AutoComplete] Unexpected error:', error)
      llmResultsStore.completeGeneration()

      const errorMessage = error instanceof Error ? error.message : 'Generation failed'
      notify.error(errorMessage)
      options.onError?.(errorMessage)

      eventBus.emit('llm:generation_failed', { error: errorMessage })

      return { success: false, error: errorMessage }
    }
  }

  /**
   * Switch to a different model's cached result
   * Saves current diagram (including learning sheet state) before replacing
   */
  async function switchToModel(model: string): Promise<boolean> {
    const switched = await llmResultsStore.switchToModel(model)
    if (switched) {
      eventBus.emit('llm:result_rendered', {
        model,
        diagramType: diagramStore.type,
        nodeCount: diagramStore.nodeCount,
      })
    }
    return switched
  }

  /**
   * Cancel all active generation requests
   */
  function cancelGeneration(): void {
    llmResultsStore.cancelAllRequests()
    notify.infoKey('notification.generationCancelled')
  }

  return {
    // State
    isGenerating,
    selectedModel,
    modelStates,
    hasAnyResults,
    readyModels,

    // Methods
    extractMainTopic,
    validateForAutoComplete,
    autoComplete,
    switchToModel,
    cancelGeneration,

    // Utilities
    isPlaceholderText,
    extractFixedDimension,
    extractBridgeMapAnalogies,
  }
}

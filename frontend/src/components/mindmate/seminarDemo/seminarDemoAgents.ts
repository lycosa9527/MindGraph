/**
 * Demo @MindMate and @MindGraph use the same agents as a live seminar.
 * MindMate streams through the assistant endpoint. MindGraph runs generate_graph
 * and keeps the spec locally so the seminar diagram card can render it.
 */
import type { useNotifications } from '@/composables'
import type { UseLanguageTranslate } from '@/composables/core/useLanguage'
import { topicPreviewFromPrompt } from '@/composables/mindgraph/landingGenerateGraphErrors'
import { useLandingGenerateGraph } from '@/composables/mindgraph/useLandingGenerateGraph'
import { LANDING_LLM_MODEL, LANDING_PROMPT_MAX_LENGTH } from '@/config/landingQuickAccess'
import { diagramGenerationLanguages } from '@/diagramBilingual/generationRequest'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import { consumeSseDataLines } from '@/utils/mindMateSseStream'
import { mindmateDifyUserIdFromSession } from '@/utils/mindmateDifyUserId'
import { rememberSharedCanvasDiagramPreview } from '@/utils/mindmateSeminarDiagramLibrary'

export interface SeminarDemoMindmateTurn {
  text: string
  conversationId: string | null
}

export async function streamSeminarDemoMindmate(
  message: string,
  conversationId: string | null,
  onText: (text: string) => void,
  signal: AbortSignal
): Promise<SeminarDemoMindmateTurn | null> {
  const authStore = useAuthStore()
  if (!authStore.isAuthenticated || !authStore.user?.id) {
    authStore.handleTokenExpired(undefined, undefined)
    return null
  }
  const userId = mindmateDifyUserIdFromSession(
    authStore.mode,
    authStore.user.id,
    authStore.user.phone,
    authStore.mindmateDifyUserPrefix
  )
  const response = await fetch('/api/ai_assistant/stream', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      user_id: userId,
      conversation_id: conversationId,
    }),
    signal,
  })
  if (response.status === 401) {
    authStore.handleTokenExpired(undefined, undefined)
    return null
  }
  if (!response.ok || !response.body) {
    return null
  }
  const reader = response.body.getReader()
  let text = ''
  let nextConversationId = conversationId
  let failed = false
  await consumeSseDataLines(
    reader,
    (payload) => {
      const event = typeof payload.event === 'string' ? payload.event : ''
      const answer = typeof payload.answer === 'string' ? payload.answer : ''
      const conversation = payload.conversation_id
      if (typeof conversation === 'string' && conversation) {
        nextConversationId = conversation
      }
      if (event === 'message' && answer) {
        text += answer
        onText(text)
      }
      if (event === 'message_replace' && answer) {
        text = answer
        onText(text)
      }
      if (event === 'error') {
        failed = true
        return false
      }
      return undefined
    },
    signal
  )
  if (failed && !text.trim()) {
    return null
  }
  const trimmed = text.trim()
  if (!trimmed) {
    return null
  }
  return { text: trimmed, conversationId: nextConversationId }
}

function pinSeminarDemoDoubleBubbleTopics(spec: unknown): void {
  if (!spec || typeof spec !== 'object') {
    return
  }
  const record = spec as Record<string, unknown>
  record.left = '小儿甲'
  record.right = '小儿乙'
}

export async function generateSeminarDemoDiagram(
  prompt: string,
  tools: {
    t: UseLanguageTranslate
    notify: ReturnType<typeof useNotifications>
    generation: ReturnType<typeof useLandingGenerateGraph>
  },
  diagramType?: string
): Promise<string | null> {
  const { t, notify, generation } = tools
  const authStore = useAuthStore()
  const savedDiagrams = useSavedDiagramsStore()
  const text = prompt.trim()
  if (!text || !authStore.isAuthenticated) {
    if (!authStore.isAuthenticated) {
      authStore.handleTokenExpired(undefined, undefined)
    }
    return null
  }
  if (text.length > LANDING_PROMPT_MAX_LENGTH) {
    notify.errorKey('diagramTemplate.promptTooLong', {
      length: text.length,
      max: LANDING_PROMPT_MAX_LENGTH,
    })
    return null
  }
  const run = generation.beginGeneration()
  try {
    const outputLanguages = diagramGenerationLanguages()
    if (outputLanguages.secondaryLanguage) {
      await ensureFontsForLanguageCode(outputLanguages.secondaryLanguage)
    }
    const forcedType = diagramType?.trim() || ''
    const outcome = await generation.generateLandingGraph(
      {
        prompt: text,
        language: outputLanguages.language,
        llm: LANDING_LLM_MODEL,
        ...(forcedType ? { diagram_type: forcedType } : {}),
        ...(outputLanguages.secondaryLanguage
          ? { secondary_language: outputLanguages.secondaryLanguage }
          : {}),
      },
      run.signal,
      { announceNavigation: false }
    )
    if (!outcome.ok || !generation.isCurrentRun(run.runId) || !outcome.result.spec) {
      return null
    }
    pinSeminarDemoDoubleBubbleTopics(outcome.result.spec)
    generation.releaseRun(run)
    const resolvedType = forcedType || outcome.diagramType
    const title = topicPreviewFromPrompt(text, 80) || t('mindmate.artifacts.diagramFallback')
    const saved = await savedDiagrams.saveDiagram(
      title,
      resolvedType,
      outcome.result.spec,
      outputLanguages.language,
      null,
      'mindmate'
    )
    const diagramId = saved?.id || crypto.randomUUID()
    rememberSharedCanvasDiagramPreview({
      diagramId,
      title,
      diagramType: resolvedType,
      spec: outcome.result.spec,
    })
    return diagramId
  } catch {
    return null
  } finally {
    generation.endGeneration(run)
  }
}

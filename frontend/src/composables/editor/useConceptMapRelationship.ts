/**
 * useConceptMapRelationship - AI-generated relationship labels for concept map links
 *
 * Streams Express labels via SSE.
 * Shows first 5; user uses - and = for prev/next page. On next page when at end,
 * fetches more via next_batch and filters duplicates.
 *
 * Label agent: Invoked from DiagramCanvas only when node:text_updated reflects a real
 * text change (!alreadyUpdated). Regenerates edges with empty labels for that node.
 */
import { ref } from 'vue'

import { isCollabGuestAiBlocked } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { isPlaceholderText } from '@/composables/editor/placeholderText'
import { registerLocaleLabelCacheInvalidator } from '@/i18n/localeLabelCache'
import { useConceptMapRelationshipStore } from '@/stores/conceptMapRelationship'
import { useDiagramStore } from '@/stores/diagram'
import { getAllTopicRootRelationshipLabels } from '@/stores/diagram/diagramDefaultLabels'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import { isTopicToRootConceptConnection } from '@/utils/conceptMapTopicRootEdge'

import { RELATIONSHIP_LABELS_NEXT, RELATIONSHIP_LABELS_START } from '../aiBrainstorm/constants'

export const CONCEPT_MAP_GENERATING_KEY = Symbol('conceptMapRelationshipGenerating')
export const CONCEPT_MAP_OPTIONS_KEY = Symbol('conceptMapRelationshipOptions')

let cachedTemplateDefaultLabels: Set<string> | null = null

function getTemplateDefaultLabels(): Set<string> {
  if (cachedTemplateDefaultLabels === null) {
    cachedTemplateDefaultLabels = new Set<string>([
      '关联',
      '包含',
      '导致',
      ...getAllTopicRootRelationshipLabels(),
      'related to',
      'includes',
      'causes',
    ])
  }
  return cachedTemplateDefaultLabels
}

registerLocaleLabelCacheInvalidator(() => {
  cachedTemplateDefaultLabels = null
})

/** Edge label is empty, placeholder, or template default—safe to regenerate */
function isLabelEmptyOrPlaceholder(label: string | undefined | null): boolean {
  if (!label || !label.trim()) return true
  const t = label.trim()
  if (
    t === '输入关系...' ||
    t === 'Enter relationship...' ||
    t.toLowerCase() === 'enter relationship...'
  ) {
    return true
  }
  return getTemplateDefaultLabels().has(t) || getTemplateDefaultLabels().has(t.toLowerCase())
}

async function streamRelationshipLabels(
  url: string,
  payload: Record<string, unknown>,
  onLabel: (label: string) => void,
  onError?: (msg: string) => void,
  signal?: AbortSignal
): Promise<number> {
  const diagramId = useSavedDiagramsStore().activeDiagramId
  const body =
    diagramId && payload.diagram_id == null ? { ...payload, diagram_id: diagramId } : payload
  const response = await authFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!response.ok) {
    const msg = `Request failed: ${response.status}`
    onError?.(msg)
    return 0
  }
  const reader = response.body?.getReader()
  if (!reader) {
    onError?.('No response body')
    return 0
  }
  const decoder = new TextDecoder()
  let buffer = ''
  let count = 0
  try {
    while (true) {
      if (signal?.aborted) break
      let chunk: ReadableStreamReadResult<Uint8Array>
      try {
        chunk = await reader.read()
      } catch (e) {
        if (e instanceof Error && e.name === 'AbortError') break
        throw e
      }
      const { done, value } = chunk
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        try {
          const data = JSON.parse(line.slice(6)) as {
            event?: string
            label?: string
            message?: string
          }
          if (data.event === 'label_generated' && data.label) {
            onLabel(data.label)
            count++
          } else if (data.event === 'error' && data.message) {
            onError?.(data.message)
          }
        } catch {
          // Skip malformed lines
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
  return count
}

export function useConceptMapRelationship() {
  const diagramStore = useDiagramStore()
  const relationshipStore = useConceptMapRelationshipStore()
  const llmResultsStore = useLLMResultsStore()
  const { t, promptLanguage } = useLanguage()
  const notify = useNotifications()

  const generatingConnectionIds = ref<Set<string>>(new Set())
  const loadingMoreConnectionIds = ref<Set<string>>(new Set())

  function isGeneratingFor(connectionId: string): boolean {
    return generatingConnectionIds.value.has(connectionId)
  }

  function isLoadingMoreFor(connectionId: string): boolean {
    return loadingMoreConnectionIds.value.has(connectionId)
  }

  function getNodeText(nodeId: string): string {
    const nodes = diagramStore.data?.nodes ?? []
    const node = nodes.find((n) => n.id === nodeId)
    return (node?.text ?? '').trim()
  }

  function isLinkingPhraseId(nodeId: string): boolean {
    const node = diagramStore.data?.nodes?.find((n) => n.id === nodeId)
    return node?.type === 'linking_phrase' || node?.data?.novakRole === 'linking_phrase'
  }

  function conceptNeighborsOfPhrase(phraseId: string): string[] {
    const connections = diagramStore.data?.connections ?? []
    const ids: string[] = []
    for (const conn of connections) {
      const other =
        conn.source === phraseId ? conn.target : conn.target === phraseId ? conn.source : ''
      if (!other || isLinkingPhraseId(other) || ids.includes(other)) continue
      ids.push(other)
    }
    return ids
  }

  function resolveProposition(
    connectionId: string,
    sourceId: string,
    targetId: string
  ): { phraseId: string | null; conceptA: string; conceptB: string } {
    if (isLinkingPhraseId(connectionId)) {
      const neighbors = conceptNeighborsOfPhrase(connectionId)
      return {
        phraseId: connectionId,
        conceptA: getNodeText(neighbors[0] ?? ''),
        conceptB: getNodeText(neighbors[1] ?? ''),
      }
    }
    if (isLinkingPhraseId(sourceId) || isLinkingPhraseId(targetId)) {
      const phraseId = isLinkingPhraseId(sourceId) ? sourceId : targetId
      const neighbors = conceptNeighborsOfPhrase(phraseId)
      return {
        phraseId,
        conceptA: getNodeText(neighbors[0] ?? sourceId),
        conceptB: getNodeText(neighbors[1] ?? targetId),
      }
    }
    return {
      phraseId: null,
      conceptA: getNodeText(sourceId),
      conceptB: getNodeText(targetId),
    }
  }

  function getLinkDirection(connectionId: string): string {
    const conn = diagramStore.data?.connections?.find((c) => c.id === connectionId)
    const dir = conn?.arrowheadDirection ?? 'none'
    if (dir === 'target') return 'source_to_target'
    if (dir === 'source') return 'target_to_source'
    if (dir === 'both') return 'both'
    return 'none'
  }

  async function generateRelationship(
    connectionId: string,
    sourceId: string,
    targetId: string
  ): Promise<{ success: boolean; error?: string }> {
    if (
      isCollabGuestAiBlocked(diagramStore.collabSessionActive, diagramStore.collabIsDiagramOwner)
    ) {
      notify.warningKey('canvas.toolbar.collabAiBlocked')
      return { success: false, error: 'collab_guest' }
    }
    if (generatingConnectionIds.value.has(connectionId)) {
      return { success: false, error: 'Already generating' }
    }

    const conn = diagramStore.data?.connections?.find((c) => c.id === connectionId)
    if (conn && isTopicToRootConceptConnection(conn, diagramStore.data?.nodes)) {
      return { success: false, error: 'Fixed relationship label' }
    }

    const proposition = resolveProposition(connectionId, sourceId, targetId)
    const conceptA = proposition.conceptA
    const conceptB = proposition.conceptB
    const optionKey = proposition.phraseId ?? connectionId

    if (isPlaceholderText(conceptA) || isPlaceholderText(conceptB)) {
      return { success: false, error: 'Placeholder text' }
    }

    generatingConnectionIds.value = new Set([...generatingConnectionIds.value, optionKey])
    const topicNode = diagramStore.data?.nodes?.find(
      (n) => n.id === 'focus-question' || n.id === 'topic' || n.type === 'topic'
    )
    const topic = (topicNode?.text ?? '').trim()
    const language = promptLanguage.value
    const linkDirection = getLinkDirection(connectionId)

    const payload = {
      session_id: optionKey,
      concept_a: conceptA,
      concept_b: conceptB,
      topic,
      link_direction: linkDirection,
      language,
    }

    try {
      const controller = new AbortController()
      relationshipStore.setStreamAbortController(controller)
      const labels: string[] = []
      const onLabel = (label: string) => {
        labels.push(label)
        if (labels.length === 1) {
          if (proposition.phraseId) {
            diagramStore.updateNode(proposition.phraseId, { text: label })
          } else {
            diagramStore.updateConnectionLabel(connectionId, label)
          }
          diagramStore.pushHistory('AI relationship')
        }
        relationshipStore.setOptions(optionKey, labels, labels.length > 1)
      }
      const onError = (msg: string) => {
        notify.error(`${t('notification.relationshipGenerationFailed')}: ${msg}`)
      }

      const count = await streamRelationshipLabels(
        RELATIONSHIP_LABELS_START,
        payload,
        onLabel,
        onError,
        controller.signal
      )

      const phraseStillExists = proposition.phraseId
        ? diagramStore.data?.nodes?.some((n) => n.id === proposition.phraseId)
        : true
      const connStillExists = diagramStore.data?.connections?.some((c) => c.id === connectionId)
      if (!phraseStillExists || (!proposition.phraseId && !connStillExists)) {
        return { success: false, error: 'Connection deleted' }
      }

      if (count > 0) {
        return { success: true }
      }
      return { success: false, error: 'No labels generated' }
    } catch (error) {
      const isAbort = error instanceof Error && error.name === 'AbortError'
      if (isAbort) return { success: false, error: 'Aborted' }
      const errMsg = error instanceof Error ? error.message : 'Unknown error'
      notify.error(`${t('notification.relationshipGenerationFailed')}: ${errMsg}`)
      return { success: false, error: errMsg }
    } finally {
      relationshipStore.setStreamAbortController(null)
      generatingConnectionIds.value = new Set(
        [...generatingConnectionIds.value].filter((id) => id !== optionKey)
      )
    }
  }

  /** Fetch next batch when user presses = and we're at the end of current labels */
  async function fetchNextBatch(connectionId: string): Promise<boolean> {
    if (
      isCollabGuestAiBlocked(diagramStore.collabSessionActive, diagramStore.collabIsDiagramOwner)
    ) {
      notify.warningKey('canvas.toolbar.collabAiBlocked')
      return false
    }
    const conn = diagramStore.data?.connections?.find((c) => c.id === connectionId)
    const proposition = resolveProposition(
      connectionId,
      conn?.source ?? connectionId,
      conn?.target ?? connectionId
    )
    if (!proposition.phraseId && !conn) return false

    const conceptA = proposition.conceptA
    const conceptB = proposition.conceptB
    if (isPlaceholderText(conceptA) || isPlaceholderText(conceptB)) return false

    const optionKey = proposition.phraseId ?? connectionId
    if (loadingMoreConnectionIds.value.has(optionKey)) return false
    loadingMoreConnectionIds.value = new Set([...loadingMoreConnectionIds.value, optionKey])
    const topicNode = diagramStore.data?.nodes?.find(
      (n) => n.id === 'focus-question' || n.id === 'topic' || n.type === 'topic'
    )
    const topic = (topicNode?.text ?? '').trim()
    const language = promptLanguage.value
    const linkDirection = getLinkDirection(conn?.id ?? connectionId)

    const payload = {
      session_id: optionKey,
      concept_a: conceptA,
      concept_b: conceptB,
      topic,
      link_direction: linkDirection,
      language,
    }

    try {
      const controller = new AbortController()
      relationshipStore.setStreamAbortController(controller)
      const newLabels: string[] = []
      await streamRelationshipLabels(
        RELATIONSHIP_LABELS_NEXT,
        payload,
        (label) => newLabels.push(label),
        (msg) => notify.error(msg),
        controller.signal
      )
      if (newLabels.length > 0) {
        relationshipStore.appendLabels(optionKey, newLabels)
      }
      return newLabels.length > 0
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') {
        return false
      }
      throw error
    } finally {
      relationshipStore.setStreamAbortController(null)
      loadingMoreConnectionIds.value = new Set(
        [...loadingMoreConnectionIds.value].filter((id) => id !== optionKey)
      )
    }
  }

  /**
   * Label agent: When a concept node's text changes, regenerate only edges with
   * empty labels. Skips edges that already have content (user or AI).
   */
  function regenerateForNodeIfNeeded(nodeId: string): void {
    if (!llmResultsStore.selectedModel) return
    const connections = diagramStore.data?.connections ?? []
    const nodes = diagramStore.data?.nodes ?? []
    const phraseIds = new Set<string>()
    for (const conn of connections) {
      if (conn.source !== nodeId && conn.target !== nodeId) continue
      const otherId = conn.source === nodeId ? conn.target : conn.source
      if (isLinkingPhraseId(otherId)) phraseIds.add(otherId)
    }
    for (const phraseId of phraseIds) {
      const phrase = nodes.find((node) => node.id === phraseId)
      if (phrase && isLabelEmptyOrPlaceholder(phrase.text)) {
        void generateRelationship(phraseId, phraseId, phraseId)
      }
    }
    const affected = connections.filter(
      (c) =>
        (c.source === nodeId || c.target === nodeId) &&
        isLabelEmptyOrPlaceholder(c.label) &&
        !isTopicToRootConceptConnection(c, nodes) &&
        !isLinkingPhraseId(c.source) &&
        !isLinkingPhraseId(c.target)
    )
    for (const conn of affected) {
      if (conn.id) {
        generateRelationship(conn.id, conn.source, conn.target)
      }
    }
  }

  function dismissOptionsForConnection(connectionId: string): void {
    relationshipStore.clearConnection(connectionId)
  }

  /** Clear all relationship options (on pane click) */
  function dismissAllOptions(): void {
    relationshipStore.clearAll()
  }

  /** Switch displayed label by number (1–5). Picker stays visible until canvas click. */
  function selectOption(connectionId: string, index: number): boolean {
    const opts = relationshipStore.options[connectionId]
    if (!opts || index < 0 || index >= opts.length) return false
    if (isLinkingPhraseId(connectionId)) {
      diagramStore.updateNode(connectionId, { text: opts[index] })
    } else {
      diagramStore.updateConnectionLabel(connectionId, opts[index])
    }
    diagramStore.pushHistory('AI relationship')
    return true
  }

  /** Go to previous page (- key) */
  function prevPage(connectionId: string): boolean {
    return relationshipStore.prevPage(connectionId)
  }

  /** Go to next page (= key). Fetches more when at end. */
  async function nextPage(connectionId: string): Promise<boolean> {
    if (relationshipStore.nextPage(connectionId)) return true
    const fetched = await fetchNextBatch(connectionId)
    if (fetched) {
      return relationshipStore.nextPage(connectionId)
    }
    return false
  }

  return {
    generateRelationship,
    generatingConnectionIds,
    isLoadingMoreFor,
    isGeneratingFor,
    regenerateForNodeIfNeeded,
    dismissOptionsForConnection,
    dismissAllOptions,
    selectOption,
    prevPage,
    nextPage,
    fetchNextBatch,
  }
}

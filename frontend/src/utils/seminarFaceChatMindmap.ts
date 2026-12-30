/**
 * Hand the face-chat transcript to MindGraph document summary and keep the mind-map spec.
 */
import { withMindMapAudienceContext } from '@/composables/mindMap/audience/withMindMapAudienceContext'
import {
  DOC_SUMMARY_API_BASE,
  DOC_SUMMARY_MAX_INPUT_CHARS,
  DOC_SUMMARY_PACKAGES_BASE,
} from '@/config/docSummaryApi'
import { apiRequest, apiRequestJson } from '@/utils/apiClient'
import { faceChatPromptTranscript } from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export type FaceChatMindmapSpec = {
  spec: Record<string, unknown>
  diagramType: string
}

export function faceChatMindmapSourceText(
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): string {
  return faceChatPromptTranscript(turns, labelForSpeakerId)
    .trim()
    .slice(0, DOC_SUMMARY_MAX_INPUT_CHARS)
}

function asSpec(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function asBranchList(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) return []
  return value.filter(
    (item): item is Record<string, unknown> =>
      Boolean(item) && typeof item === 'object' && !Array.isArray(item)
  )
}

function clockwiseBranches(spec: Record<string, unknown>): Record<string, unknown>[] {
  const right = asBranchList(spec.rightBranches).length
    ? asBranchList(spec.rightBranches)
    : asBranchList(spec.right)
  const left = asBranchList(spec.leftBranches).length
    ? asBranchList(spec.leftBranches)
    : asBranchList(spec.left)
  if (right.length || left.length) return [...right, ...left.slice().reverse()]
  return asBranchList(spec.children)
}

/** Face-chat mind maps always hang every top-level branch on the right. */
export function faceChatMindmapRightOnly(spec: Record<string, unknown>): Record<string, unknown> {
  const next: Record<string, unknown> = { ...spec }
  next.leftBranches = []
  next.rightBranches = clockwiseBranches(spec)
  next.preserveLeftRight = true
  delete next.left
  delete next.right
  delete next.children
  return next
}

export function faceChatMindmapSpecRightOnly(input: FaceChatMindmapSpec): FaceChatMindmapSpec {
  return {
    spec: faceChatMindmapRightOnly(input.spec),
    diagramType: input.diagramType,
  }
}

async function dropPackage(packageId: number): Promise<void> {
  try {
    await apiRequest(`${DOC_SUMMARY_PACKAGES_BASE}/${packageId}`, { method: 'DELETE' })
  } catch {
    /* The next generate creates a fresh package. */
  }
}

/** Create a private summary package, ingest the transcript, and ask MindGraph for a mind map. */
export async function requestFaceChatMindmapSummary(input: {
  transcript: string
  title: string
  language: string
  signal?: AbortSignal
}): Promise<FaceChatMindmapSpec> {
  const transcript = input.transcript.trim()
  if (!transcript) {
    throw new Error('empty_transcript')
  }
  const title = input.title.trim().slice(0, 200) || '面聊记录'
  const created = await apiRequestJson<{ id?: unknown }>(`${DOC_SUMMARY_API_BASE}/packages`, {
    method: 'POST',
    body: JSON.stringify({ name: title }),
    signal: input.signal,
  })
  const packageId = typeof created.id === 'number' ? created.id : Number(created.id)
  if (!Number.isInteger(packageId) || packageId <= 0) {
    throw new Error('package_failed')
  }
  try {
    await apiRequestJson(`${DOC_SUMMARY_PACKAGES_BASE}/${packageId}/documents/ingest-text`, {
      method: 'POST',
      body: JSON.stringify({
        content: transcript,
        title,
        language: input.language,
        source_kind: 'paste',
      }),
      signal: input.signal,
    })
    const result = await apiRequestJson<{
      success?: unknown
      spec?: unknown
      diagram_type?: unknown
      error?: unknown
    }>('/api/canvas/generate_mindmap_from_package', {
      method: 'POST',
      body: JSON.stringify(
        withMindMapAudienceContext(
          {
            package_id: packageId,
            topic_hint: title,
            language: input.language,
            diagram_type: 'mindmap',
            generation_instructions: input.language.toLowerCase().startsWith('zh')
              ? '根据这场对话的逐字稿生成思维导图摘要。中心是谈话主题，全部分支放在右侧，写已经谈到的要点、结论和待办。不要编造逐字稿里没有的内容。'
              : 'Summarize this conversation transcript as a mind map. Put the topic in the center, with every branch on the right. Branches hold the points, conclusions, and follow-ups that were actually said. Do not invent content.',
          },
          input.language
        )
      ),
      signal: input.signal,
    })
    const spec = asSpec(result.spec)
    if (result.success === false || !spec) {
      throw new Error(typeof result.error === 'string' ? result.error : 'mindmap_failed')
    }
    const diagramType =
      typeof result.diagram_type === 'string' && result.diagram_type.trim()
        ? result.diagram_type.trim()
        : 'mindmap'
    return faceChatMindmapSpecRightOnly({ spec, diagramType })
  } finally {
    await dropPackage(packageId)
  }
}

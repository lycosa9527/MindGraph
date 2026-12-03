/** Room-level seminar artifacts collected from persisted chat text. */
import { parseMindmateDiagramLibraryId } from '@/utils/mindmateDiagramMeta'
import { sameOriginTempImageFetchUrl } from '@/utils/mindmateTempImageUrl'

const LIBRARY_ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const MARKDOWN_IMAGE_RE = /!\[([^\]]*)]\(([^)\s]+)\)/gi
/** DingTalk generate previews and seminar canvas-share PNGs, query string kept. */
const TEMP_PREVIEW_RE =
  /\/temp_images\/((?:dingtalk_([a-f0-9]{8})_\d+|diagram_[a-f0-9]{32})\.png)(?![A-Za-z0-9])/i

/** Markdown links / bare URLs for docs produced during the seminar chat. */
const DOC_LINK_RE =
  /\[([^\]]+)\]\(([^)\s]+)\)|(https?:\/\/[^\s<>"']+\.(?:pdf|docx?|pptx?|xlsx?|md|txt)(?:\?[^\s<>"']*)?)/gi

const DOC_EXT_RE = /\.(pdf|docx?|pptx?|xlsx?|md|txt)(?:$|\?)/i
const LIBRARY_PREVIEW_RE = /\/api\/diagrams\/([0-9a-f-]{36})\/preview/i

export interface SeminarDiagramArtifact {
  previewId: string
  label: string
  messageId: number | null
  /**
   * Same-origin `/api/temp_images/...` path.
   * Signed canvas previews keep `sig` and `exp` so a cleaned local file can hydrate from COS.
   */
  imagePath: string
  /** Library id embedded in the same message, when the line is a shared canvas diagram. */
  diagramId: string | null
}

export interface SeminarDocumentArtifact {
  id: string
  title: string
  url: string
  messageId: number | null
  /** Conversation attachment stored with the seminar, not a remote link. */
  backgroundFileId?: string
}

/** Library id in a `/api/diagrams/{id}/preview` path. Temp PNGs return an empty string. */
function seminarLibraryPreviewId(imagePath: string): string {
  return LIBRARY_PREVIEW_RE.exec(imagePath || '')?.[1]?.toLowerCase() || ''
}

/**
 * Open the shared canvas whenever the row names a library diagram.
 * A temp PNG with no library id stays an image.
 */
export function seminarDiagramCanvasId(item: SeminarDiagramArtifact): string {
  const libraryId = (item.diagramId || '').trim().toLowerCase()
  if (LIBRARY_ID_RE.test(libraryId)) {
    return libraryId
  }
  const fromPath = seminarLibraryPreviewId(item.imagePath)
  if (!item.imagePath || fromPath) {
    return fromPath || item.previewId
  }
  return ''
}

/** Library copy when the row names a canvas; otherwise the 8-hex temp preview. */
export function seminarDiagramSaveTarget(
  item: SeminarDiagramArtifact
): { kind: 'canvas' | 'preview'; id: string } | null {
  const canvasId = seminarDiagramCanvasId(item)
  if (LIBRARY_ID_RE.test(canvasId)) {
    return { kind: 'canvas', id: canvasId }
  }
  const previewId = (canvasId || item.previewId).trim().toLowerCase()
  if (/^[a-f0-9]{8}$/.test(previewId)) {
    return { kind: 'preview', id: previewId }
  }
  return null
}

function diagramCaption(raw: string, diagramId: string | null): string {
  const label = raw.trim()
  if (diagramId && label.toLowerCase() === `mg:${diagramId}`) {
    return ''
  }
  return label
}

function firstMarkdownImage(source: string): { label: string; url: string } | null {
  MARKDOWN_IMAGE_RE.lastIndex = 0
  const match = MARKDOWN_IMAGE_RE.exec(source)
  if (!match) {
    return null
  }
  return { label: (match[1] || '').trim(), url: match[2] || '' }
}

interface SeminarTranscriptDiagramRaw {
  preview_id?: string
  label?: string
  message_id?: number | null
  image_path?: string
  diagram_id?: string | null
}

interface SeminarTranscriptDocumentRaw {
  id?: string
  title?: string
  url?: string
  message_id?: number | null
}

function mapSeminarTranscriptDiagram(
  raw: SeminarTranscriptDiagramRaw
): SeminarDiagramArtifact | null {
  const previewId = (raw.preview_id || '').trim().toLowerCase()
  if (!previewId) {
    return null
  }
  const diagramId = (raw.diagram_id || '').trim().toLowerCase() || null
  return {
    previewId,
    label: diagramCaption(raw.label || '', diagramId),
    messageId: typeof raw.message_id === 'number' ? raw.message_id : null,
    imagePath: sameOriginTempImageFetchUrl(raw.image_path || ''),
    diagramId,
  }
}

export interface SeminarReplyArtifactPayload {
  diagrams?: SeminarTranscriptDiagramRaw[]
  documents?: SeminarTranscriptDocumentRaw[]
}

export function seminarTranscriptVisuals(payload: SeminarReplyArtifactPayload): {
  diagrams: SeminarDiagramArtifact[]
  documents: SeminarDocumentArtifact[]
} {
  const diagrams = (payload.diagrams || [])
    .map(mapSeminarTranscriptDiagram)
    .filter((item): item is SeminarDiagramArtifact => item !== null)
  const documents = (payload.documents || [])
    .map(mapSeminarTranscriptDocument)
    .filter((item): item is SeminarDocumentArtifact => item !== null)
  return { diagrams, documents }
}

function mapSeminarTranscriptDocument(
  raw: SeminarTranscriptDocumentRaw
): SeminarDocumentArtifact | null {
  const url = (raw.url || '').trim()
  const id = (raw.id || url).trim()
  if (!id) {
    return null
  }
  return {
    id,
    title: (raw.title || '').trim() || id,
    url,
    messageId: typeof raw.message_id === 'number' ? raw.message_id : null,
  }
}

function diagramKeys(item: SeminarDiagramArtifact): string[] {
  return [item.previewId, item.diagramId || '']
    .map((key) => key.trim().toLowerCase())
    .filter(Boolean)
}

/**
 * Keep a conversation diagram in 产物 when it is also filed under 资源.
 * Removing it from 资源 leaves 产物. Removing it from 产物 drops the row.
 */
export function seminarShelfKeepsArtifact(
  destination: 'resource' | 'artifact' | 'removed',
  file: { artifact: boolean },
  shelf?: 'resource' | 'artifact'
): boolean {
  if (!file.artifact) {
    return false
  }
  if (destination !== 'removed') {
    return true
  }
  return shelf === 'resource'
}

/** Shelved files first. Transcript and loaded-page rows fill anything still missing. */
export function mergeSeminarDiagramArtifacts(
  shelved: readonly SeminarDiagramArtifact[],
  extras: readonly SeminarDiagramArtifact[]
): SeminarDiagramArtifact[] {
  const imageByDiagram = new Map<string, string>()
  for (const item of extras) {
    const diagramId = (item.diagramId || '').toLowerCase()
    if (diagramId && item.imagePath && !imageByDiagram.has(diagramId)) {
      imageByDiagram.set(diagramId, item.imagePath)
    }
  }
  const seen = new Set<string>()
  const merged: SeminarDiagramArtifact[] = []
  for (const item of shelved) {
    const diagramId = (item.diagramId || '').toLowerCase()
    const row: SeminarDiagramArtifact = {
      ...item,
      diagramId: diagramId || null,
      imagePath: item.imagePath || (diagramId ? imageByDiagram.get(diagramId) || '' : ''),
    }
    for (const key of diagramKeys(row)) {
      seen.add(key)
    }
    merged.push(row)
  }
  for (const item of extras) {
    if (diagramKeys(item).some((key) => seen.has(key))) {
      continue
    }
    for (const key of diagramKeys(item)) {
      seen.add(key)
    }
    merged.push(item)
  }
  return merged
}

/** Archived files first. Chat links fill URLs that are not already on the shelf. */
export function mergeSeminarDocumentArtifacts(
  archived: readonly SeminarDocumentArtifact[],
  extras: readonly SeminarDocumentArtifact[]
): SeminarDocumentArtifact[] {
  const fileIds = new Set(
    archived.map((doc) => doc.backgroundFileId).filter((id): id is string => Boolean(id))
  )
  const urls = new Set(archived.map((doc) => doc.url.trim().toLowerCase()).filter(Boolean))
  const extra: SeminarDocumentArtifact[] = []
  for (const doc of extras) {
    if (doc.backgroundFileId && fileIds.has(doc.backgroundFileId)) {
      continue
    }
    const key = (doc.url || doc.id).trim().toLowerCase()
    if (!key || urls.has(key)) {
      continue
    }
    urls.add(key)
    extra.push(doc)
  }
  return [...archived, ...extra]
}

export function collectSeminarDiagramArtifacts(
  messages: ReadonlyArray<{ id?: number; content: string }>
): SeminarDiagramArtifact[] {
  const seen = new Set<string>()
  const found: SeminarDiagramArtifact[] = []
  for (const message of messages) {
    const source = message.content || ''
    const parsedId = (parseMindmateDiagramLibraryId(source) || '').trim().toLowerCase()
    const diagramId = LIBRARY_ID_RE.test(parsedId) ? parsedId : null
    MARKDOWN_IMAGE_RE.lastIndex = 0
    let match: RegExpExecArray | null
    let matchedPreview = false
    while ((match = MARKDOWN_IMAGE_RE.exec(source)) !== null) {
      const url = match[2] || ''
      const named = TEMP_PREVIEW_RE.exec(url)
      if (!named) {
        continue
      }
      const hash = named[2]?.toLowerCase() || ''
      const previewId = hash || diagramId || named[1].replace(/\.png$/i, '').toLowerCase()
      if (seen.has(previewId) || (diagramId !== null && seen.has(diagramId))) {
        continue
      }
      seen.add(previewId)
      if (diagramId) {
        seen.add(diagramId)
      }
      matchedPreview = true
      found.push({
        previewId,
        label: diagramCaption(match[1] || '', diagramId),
        messageId: message.id ?? null,
        imagePath: sameOriginTempImageFetchUrl(url),
        diagramId,
      })
    }
    if (matchedPreview || !diagramId || seen.has(diagramId)) {
      continue
    }
    seen.add(diagramId)
    const image = firstMarkdownImage(source)
    found.push({
      previewId: diagramId,
      label: diagramCaption(image?.label || '', diagramId),
      messageId: message.id ?? null,
      imagePath: image?.url ? sameOriginTempImageFetchUrl(image.url) : '',
      diagramId,
    })
  }
  return found
}

function looksLikeDocumentUrl(url: string): boolean {
  return DOC_EXT_RE.test(url)
}

function basenameFromUrl(url: string): string {
  try {
    const path = new URL(url, 'http://local').pathname
    const base = path.split('/').pop() || url
    return decodeURIComponent(base)
  } catch {
    return url
  }
}

/**
 * Document links written in the chat.
 * Files people drop into the conversation stay on the message until someone shelves them.
 */
export function collectSeminarDocumentArtifacts(
  messages: ReadonlyArray<{ id?: number; content: string }>
): SeminarDocumentArtifact[] {
  const seen = new Set<string>()
  const found: SeminarDocumentArtifact[] = []
  for (const message of messages) {
    const source = message.content || ''
    DOC_LINK_RE.lastIndex = 0
    let match: RegExpExecArray | null
    while ((match = DOC_LINK_RE.exec(source)) !== null) {
      const label = (match[1] || '').trim()
      const linked = (match[2] || match[3] || '').trim()
      if (!linked || !looksLikeDocumentUrl(linked)) {
        continue
      }
      const key = linked.toLowerCase()
      if (seen.has(key)) {
        continue
      }
      seen.add(key)
      found.push({
        id: key,
        title: label || basenameFromUrl(linked),
        url: linked,
        messageId: message.id ?? null,
      })
    }
  }
  return found
}

/**
 * Format seminar transcript lines for the share-message-record sheet.
 */
import type { UseLanguageTranslate } from '@/composables/core/useLanguage'
import {
  hasGeneratedDiagramImage,
  parseMindmateDiagramLibraryId,
  stripLibrarySaveSkipNotices,
  stripMindmateDiagramIdComments,
} from '@/utils/mindmateDiagramMeta'
import { stripHomeLibraryHandoff } from '@/utils/mindmateHomeLibraryHandoff'
import {
  type SeminarSummaryCardModel,
  parseSeminarBriefCard,
  parseSeminarSummaryCard,
  seminarBriefPlainText,
} from '@/utils/mindmateSeminarCards'
import { isSeminarVoiceFilename, splitSeminarMessageFiles } from '@/utils/mindmateSeminarFolder'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'

export type SeminarShareLineKind =
  'text' | 'summary' | 'brief' | 'diagram' | 'image' | 'file' | 'voice'

export interface SeminarShareFormatted {
  kind: SeminarShareLineKind
  /** Shown above the bubble for card-like lines. */
  badge: string
  content: string
  /** Library uuid kept after the visible markdown drops the HTML comment. */
  libraryDiagramId?: string
}

export interface SeminarShareFormatOptions {
  /** When set, seminar image attachments render as pictures instead of labels. */
  sessionId?: string
}

type Translate = UseLanguageTranslate

const IMAGE_EXT = new Set(['png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'svg'])

function isImageFilename(filename: string): boolean {
  const ext = filename.split('.').pop()?.toLowerCase() || ''
  return IMAGE_EXT.has(ext)
}

function looksLikeHashFilename(filename: string): boolean {
  const base = filename.replace(/\.[^.]+$/, '')
  return /^[a-f0-9]{16,}$/i.test(base)
}

function sectionBlock(title: string, rows: string[]): string {
  if (!rows.length) {
    return ''
  }
  return `${title}\n${rows.map((item) => `· ${item}`).join('\n')}`
}

function summaryShareText(model: SeminarSummaryCardModel, t: Translate): string {
  if (!model.structured) {
    return [model.scope, model.body].filter(Boolean).join('\n\n')
  }
  const speakers = model.speakers
    .map((row) => (row.role ? `${row.name}（${row.role}）` : row.name))
    .filter(Boolean)
  const goals = model.goals.map((row) => row.goal.trim()).filter(Boolean)
  const materials = model.materials.filter((item) => item && !item.includes('[object Object]'))
  return [
    model.topic.trim(),
    model.scope.trim(),
    model.timeRange ? `${t('mindmate.summary.covered')} ${model.timeRange}` : '',
    speakers.length ? `${t('mindmate.summary.speakers')} ${speakers.join('、')}` : '',
    model.observers.length
      ? `${t('mindmate.summary.observers')} ${model.observers.join('、')}`
      : '',
    sectionBlock(t('mindmate.summary.section.goals'), goals),
    sectionBlock(t('mindmate.summary.section.consensus'), model.consensus),
    sectionBlock(t('mindmate.summary.section.open'), model.open),
    sectionBlock(t('mindmate.summary.section.materials'), materials),
    sectionBlock(t('mindmate.summary.section.tasks'), model.tasks),
    sectionBlock(t('mindmate.summary.section.quotes'), model.quotes),
    model.body.trim(),
  ]
    .filter(Boolean)
    .join('\n\n')
}

function fileLabel(filename: string, t: Translate): string {
  if (isSeminarVoiceFilename(filename)) {
    return t('mindmate.shareSheet.voiceAttachment')
  }
  if (isImageFilename(filename)) {
    return looksLikeHashFilename(filename)
      ? t('mindmate.shareSheet.imageAttachment')
      : t('mindmate.shareSheet.imageNamed', { name: filename })
  }
  return t('mindmate.shareSheet.fileAttachment', {
    name: filename || t('mindmate.shareSheet.fileFallback'),
  })
}

function seminarShareImageMarkdown(sessionId: string, fileId: string, filename: string): string {
  const alt = looksLikeHashFilename(filename) ? '' : filename.replace(/[[\]]/g, '')
  const src =
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}` +
    `/content?session_id=${encodeURIComponent(sessionId)}`
  return `![${alt}](${src})`
}

function shareFileLines(
  files: Array<{ id: string; filename: string }>,
  t: Translate,
  sessionId?: string
): string[] {
  return files.map((file) => {
    if (sessionId && isImageFilename(file.filename)) {
      return seminarShareImageMarkdown(sessionId, file.id, file.filename)
    }
    return fileLabel(file.filename, t)
  })
}

function hasMarkdownImage(content: string): boolean {
  return /!\[[^\]]*]\([^)]+\)/.test(content)
}

/** Turn a raw seminar message into share-sheet copy (no markers / JSON dumps). */
export function formatSeminarShareLine(
  content: string,
  t: Translate,
  options?: SeminarShareFormatOptions
): SeminarShareFormatted {
  const raw = stripHomeLibraryHandoff(stripTeachingDesignFlags((content || '').trim()))
  if (!raw) {
    return { kind: 'text', badge: '', content: '' }
  }

  const summary = parseSeminarSummaryCard(raw)
  if (summary) {
    return {
      kind: 'summary',
      badge: summary.fileId ? t('mindmate.faceChat.cardKind') : t('mindmate.summary.cardKicker'),
      content: summaryShareText(summary, t),
    }
  }

  const brief = parseSeminarBriefCard(raw)
  if (brief) {
    return {
      kind: 'brief',
      badge: t('mindmate.briefCard.kicker'),
      content: seminarBriefPlainText(brief),
    }
  }

  const diagramId = parseMindmateDiagramLibraryId(raw)
  if (diagramId || hasGeneratedDiagramImage(raw)) {
    const split = splitSeminarMessageFiles(raw)
    const visible = stripLibrarySaveSkipNotices(stripMindmateDiagramIdComments(split.text))
      .replace(/\n{3,}/g, '\n\n')
      .trim()
    const hasImage = hasMarkdownImage(visible)
    return {
      kind: 'diagram',
      badge: hasImage ? '' : t('mindmate.shareSheet.diagramAttachment'),
      content: visible || t('mindmate.artifacts.diagramFallback'),
      libraryDiagramId: diagramId || undefined,
    }
  }

  const split = splitSeminarMessageFiles(raw)
  const text = stripMindmateDiagramIdComments(split.text)
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  const sessionId = options?.sessionId?.trim()
  const fileLines = shareFileLines(split.files, t, sessionId)
  const onlyFiles = !text && fileLines.length > 0
  const onlyImages = onlyFiles && split.files.every((file) => isImageFilename(file.filename))
  const kind: SeminarShareLineKind = onlyFiles
    ? isSeminarVoiceFilename(split.files[0]?.filename || '')
      ? 'voice'
      : onlyImages
        ? 'image'
        : 'file'
    : hasMarkdownImage(text)
      ? 'image'
      : 'text'
  return {
    kind,
    badge: '',
    content: [text, ...fileLines].filter(Boolean).join('\n'),
  }
}

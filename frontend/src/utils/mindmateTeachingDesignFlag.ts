/** Parse and hide MindMate teaching-instruction reply markers. */

export const TEACHING_INSTRUCTION_KIND = 'teaching_instruction' as const

const COMMENT_RE = /<!--\s*mg-reply-kind:\s*([a-z0-9_-]+)\s*-->/i
const COMMENT_STRIP_RE = /<!--\s*mg-reply-kind:[^>]+-->\s*/gi
const BRACKET_RE = /\[\s*mg-reply-kind:\s*([a-z0-9_-]+)\s*\]/i
const BRACKET_STRIP_RE = /\[\s*mg-reply-kind:[^\]]+\]\s*/gi
const INCOMPLETE_COMMENT_RE = /<!--\s*mg-reply-kind:[\s\S]*$/i
const INCOMPLETE_BRACKET_RE = /\[\s*mg-reply-kind:[^\]]*$/i
const IDENTITY_LABEL_RE = /(?:课例名称|课题名称|课程名称)\s*[：:]/
const HEADING_MARK_RE = /^#{1,6}\s+/
const BOLD_LINE_RE = /^\*\*(.+)\*\*$/
const OUTLINE_PREFIX_RE = /^(?:[0-9]{1,2}|[一二三四五六七八九十]+)[、.．)）]\s*/
const CORE_SECTIONS = new Set([
  '教学内容分析',
  '学习者分析',
  '学情分析',
  '教材分析',
  '学习目标及重难点',
  '学习目标',
  '教学目标',
  '教学重难点',
  '学习活动设计',
  '教学过程',
  '思维训练点',
  '课例结构',
  '板书设计',
  '作业与拓展学习设计',
  '作业与拓展',
])

function normalizeKind(raw: string | undefined | null): string | null {
  if (!raw) {
    return null
  }
  const kind = raw.trim().toLowerCase().replace(/-/g, '_')
  return kind === TEACHING_INSTRUCTION_KIND ? TEACHING_INSTRUCTION_KIND : null
}

export function stripTeachingDesignFlags(content: string): string {
  return (content || '')
    .replace(COMMENT_STRIP_RE, '')
    .replace(BRACKET_STRIP_RE, '')
    .replace(INCOMPLETE_COMMENT_RE, '')
    .replace(INCOMPLETE_BRACKET_RE, '')
    .trim()
}

export function parseTeachingInstructionKind(content: string): string | null {
  const comment = COMMENT_RE.exec(content || '')
  const fromComment = normalizeKind(comment?.[1])
  if (fromComment) {
    return fromComment
  }
  const bracket = BRACKET_RE.exec(content || '')
  return normalizeKind(bracket?.[1])
}

export function isTeachingInstructionReply(content: string): boolean {
  return parseTeachingInstructionKind(content) === TEACHING_INSTRUCTION_KIND
}

function sectionLabel(line: string): string {
  let label = line.trim()
  label = label.replace(HEADING_MARK_RE, '')
  const bold = BOLD_LINE_RE.exec(label)
  if (bold?.[1]) {
    label = bold[1].trim()
  }
  label = label.replace(OUTLINE_PREFIX_RE, '')
  return label.split(/[：:]/, 1)[0]?.trim() ?? ''
}

/** True when the reply is a complete teaching-design document, not a follow-up fragment. */
export function isTeachingDesignDocument(content: string): boolean {
  const text = stripTeachingDesignFlags(content)
  if (!text) {
    return false
  }
  const labels = text.split('\n').map(sectionLabel).filter((label) => label.length > 0)
  const hasIdentity = labels.includes('基本信息') || IDENTITY_LABEL_RE.test(text)
  if (!hasIdentity) {
    return false
  }
  const coreHits = new Set(labels.filter((label) => CORE_SECTIONS.has(label)))
  return coreHits.size >= 2
}

/** Marker plus a complete teaching-design document. Follow-up refinements stay unmarked. */
export function isTeachingDesignReply(content: string): boolean {
  return isTeachingInstructionReply(content) && isTeachingDesignDocument(content)
}

export function isTeachingDesignAssistantMessage(message: {
  role?: string
  content?: string
  isStreaming?: boolean
  streaming?: boolean
  replyKind?: string | null
  exportWordTemplate?: boolean
}): boolean {
  if (message.role !== 'assistant') {
    return false
  }
  if (message.isStreaming || message.streaming) {
    return false
  }
  if (!isTeachingDesignDocument(message.content || '')) {
    return false
  }
  if (message.replyKind === TEACHING_INSTRUCTION_KIND || message.exportWordTemplate) {
    return true
  }
  return isTeachingInstructionReply(message.content || '')
}

export function isTeachingInstructionOutputs(outputs: unknown): boolean {
  if (!outputs || typeof outputs !== 'object') {
    return false
  }
  const record = outputs as Record<string, unknown>
  const kind = record.mg_reply_kind ?? record.reply_kind
  if (typeof kind === 'string' && normalizeKind(kind)) {
    return true
  }
  const flag = record.export_word_template
  if (flag === true || flag === 1) {
    return true
  }
  return (
    typeof flag === 'string' &&
    ['1', 'true', 'yes', 'on', TEACHING_INSTRUCTION_KIND].includes(flag.trim().toLowerCase())
  )
}

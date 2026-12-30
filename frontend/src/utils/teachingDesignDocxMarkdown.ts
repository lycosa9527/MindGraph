/**
 * Rebuild Markdown from an archived teaching-design Word file for in-page preview.
 */
import { unzipSync } from 'fflate'

import { maybeGunzipLearningSheetBytes } from '@/utils/libraryLearningSheetPreview'

const HEADING_RE = /^heading\s*([1-6])$/i
const BULLET_RE = /^[•●▪]\s+/
const ORDERED_RE = /^(\d{1,3}[.)])\s+/

function localName(node: Element): string {
  return (node.localName || node.nodeName.replace(/^.*:/, '')).toLowerCase()
}

function childElements(node: Element): Element[] {
  return Array.from(node.children)
}

function firstChild(node: Element, name: string): Element | null {
  return childElements(node).find((child) => localName(child) === name) ?? null
}

function attr(node: Element | null, name: string): string {
  if (!node) {
    return ''
  }
  return node.getAttribute(name) || node.getAttribute(`w:${name}`) || ''
}

function escapeMarkdown(text: string): string {
  return text.replace(/([\\`*_{}[\]])/g, '\\$1')
}

function runEnabled(run: Element, tag: string): boolean {
  const props = firstChild(run, 'rpr')
  if (!props) {
    return false
  }
  const mark = firstChild(props, tag)
  if (!mark) {
    return false
  }
  const value = attr(mark, 'val').toLowerCase()
  return value !== '0' && value !== 'false' && value !== 'off'
}

function runText(run: Element): string {
  const parts: string[] = []
  for (const child of childElements(run)) {
    const name = localName(child)
    if (name === 't') {
      parts.push(child.textContent || '')
    }
    if (name === 'tab') {
      parts.push('\t')
    }
    if (name === 'br' || name === 'cr') {
      parts.push('\n')
    }
  }
  return parts.join('')
}

function paragraphText(paragraph: Element): string {
  const parts: string[] = []
  for (const child of childElements(paragraph)) {
    const name = localName(child)
    if (name === 'r') {
      let text = escapeMarkdown(runText(child))
      if (!text) {
        continue
      }
      if (runEnabled(child, 'i')) {
        text = `*${text}*`
      }
      if (runEnabled(child, 'b')) {
        text = `**${text}**`
      }
      parts.push(text)
      continue
    }
    if (name === 'hyperlink') {
      parts.push(paragraphText(child))
    }
  }
  return parts.join('').replace(/\n+/g, ' ').trim()
}

function headingLevel(paragraph: Element): number {
  const props = firstChild(paragraph, 'ppr')
  const style = attr(firstChild(props ?? paragraph, 'pstyle'), 'val')
  const match = HEADING_RE.exec(style.replace(/\s+/g, ''))
  if (match) {
    return Number(match[1])
  }
  const spaced = HEADING_RE.exec(style)
  return spaced ? Number(spaced[1]) : 0
}

function paragraphMarkdown(paragraph: Element): string {
  const text = paragraphText(paragraph)
  if (!text) {
    return ''
  }
  const level = headingLevel(paragraph)
  if (level > 0) {
    return `${'#'.repeat(level)} ${text}`
  }
  if (BULLET_RE.test(text)) {
    return `- ${text.replace(BULLET_RE, '')}`
  }
  const ordered = ORDERED_RE.exec(text)
  if (ordered) {
    return `${ordered[1]} ${text.slice(ordered[0].length)}`
  }
  return text
}

function cellText(cell: Element): string {
  return childElements(cell)
    .filter((child) => localName(child) === 'p')
    .map((paragraph) => paragraphText(paragraph))
    .filter((text) => text.length > 0)
    .join(' ')
    .replace(/\|/g, '\\|')
}

function tableMarkdown(table: Element): string {
  const rows = childElements(table)
    .filter((child) => localName(child) === 'tr')
    .map((row) =>
      childElements(row)
        .filter((child) => localName(child) === 'tc')
        .map((cell) => cellText(cell))
    )
    .filter((row) => row.length > 0)
  if (rows.length === 0) {
    return ''
  }
  const width = Math.max(...rows.map((row) => row.length))
  const padded = rows.map((row) => {
    const next = [...row]
    while (next.length < width) {
      next.push('')
    }
    return next
  })
  const header = `| ${padded[0].join(' | ')} |`
  const divider = `| ${padded[0].map(() => '---').join(' | ')} |`
  const body = padded.slice(1).map((row) => `| ${row.join(' | ')} |`)
  return [header, divider, ...body].join('\n')
}

function documentMarkdown(xml: string): string {
  const parsed = new DOMParser().parseFromString(xml, 'application/xml')
  if (parsed.querySelector('parsererror')) {
    return ''
  }
  const body =
    Array.from(parsed.getElementsByTagName('*')).find((node) => localName(node) === 'body') ??
    parsed.documentElement
  const blocks: string[] = []
  for (const child of childElements(body)) {
    const name = localName(child)
    if (name === 'p') {
      const line = paragraphMarkdown(child)
      if (line) {
        blocks.push(line)
      }
      continue
    }
    if (name === 'tbl') {
      const table = tableMarkdown(child)
      if (table) {
        blocks.push(table)
      }
    }
  }
  return blocks.join('\n\n').trim()
}

export function teachingDesignMarkdownFromDocx(bytes: Uint8Array): string {
  const payload = maybeGunzipLearningSheetBytes(bytes)
  if (payload.byteLength < 4 || payload[0] !== 0x50 || payload[1] !== 0x4b) {
    return ''
  }
  let files: Record<string, Uint8Array>
  try {
    files = unzipSync(payload)
  } catch {
    return ''
  }
  const documentXml = files['word/document.xml']
  if (!documentXml) {
    return ''
  }
  return documentMarkdown(new TextDecoder('utf-8').decode(documentXml))
}

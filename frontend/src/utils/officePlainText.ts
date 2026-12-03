/**
 * Plain text from OOXML bytes when the server PDF preview is unavailable.
 * Each paragraph keeps only its own runs, so a text box is its own line.
 */
import { unzipSync } from 'fflate'

function decodeXml(value: string): string {
  return value
    .replace(/&#x([0-9a-fA-F]+);/g, (_, hex: string) =>
      String.fromCodePoint(Number.parseInt(hex, 16))
    )
    .replace(/&#(\d+);/g, (_, dec: string) => String.fromCodePoint(Number.parseInt(dec, 10)))
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&amp;/g, '&')
}

function isNameEnd(xml: string, index: number): boolean {
  const ch = xml[index]
  return (
    ch === undefined ||
    ch === '>' ||
    ch === '/' ||
    ch === ' ' ||
    ch === '\t' ||
    ch === '\n' ||
    ch === '\r'
  )
}

function collectBlocks(xml: string, block: string, text: string): string {
  const slots: string[] = []
  const stack: number[] = []
  let index = 0
  const blockOpen = `<${block}`
  const blockClose = `</${block}>`
  const textOpen = `<${text}`
  const textClose = `</${text}>`

  while (index < xml.length) {
    const start = xml.indexOf('<', index)
    if (start < 0) break
    if (xml.startsWith(blockOpen, start) && isNameEnd(xml, start + blockOpen.length)) {
      const end = xml.indexOf('>', start)
      if (end < 0) break
      if (xml[end - 1] !== '/') {
        stack.push(slots.length)
        slots.push('')
      }
      index = end + 1
      continue
    }
    if (stack.length > 0 && xml.startsWith(blockClose, start)) {
      stack.pop()
      index = start + blockClose.length
      continue
    }
    if (
      stack.length > 0 &&
      xml.startsWith(textOpen, start) &&
      isNameEnd(xml, start + textOpen.length)
    ) {
      const end = xml.indexOf('>', start)
      if (end < 0) break
      if (xml[end - 1] === '/') {
        index = end + 1
        continue
      }
      const close = xml.indexOf(textClose, end + 1)
      if (close < 0) break
      const slot = stack[stack.length - 1]
      slots[slot] = `${slots[slot] || ''}${decodeXml(xml.slice(end + 1, close))}`
      index = close + textClose.length
      continue
    }
    index = start + 1
  }
  const lines: string[] = []
  for (const slot of slots) {
    const line = slot.trim()
    if (line) lines.push(line)
  }
  return lines.join('\n')
}

function decodeEntry(files: Record<string, Uint8Array>, name: string): string {
  const bytes = files[name]
  if (!bytes) return ''
  return new TextDecoder('utf-8').decode(bytes)
}

function docxText(files: Record<string, Uint8Array>): string {
  return collectBlocks(decodeEntry(files, 'word/document.xml'), 'w:p', 'w:t')
}

function pptxText(files: Record<string, Uint8Array>): string {
  const names = Object.keys(files)
    .filter((name) => name.startsWith('ppt/slides/slide') && name.endsWith('.xml'))
    .sort()
  const chunks: string[] = []
  for (const name of names) {
    const text = collectBlocks(decodeEntry(files, name), 'a:p', 'a:t')
    if (text) chunks.push(text)
  }
  return chunks.join('\n\n')
}

function xlsxText(files: Record<string, Uint8Array>): string {
  return collectBlocks(decodeEntry(files, 'xl/sharedStrings.xml'), 'si', 't')
}

export function officePlainTextFromBytes(filename: string, data: Uint8Array): string {
  const ext = filename.split('.').pop()?.toLowerCase() || ''
  if (ext !== 'docx' && ext !== 'pptx' && ext !== 'xlsx') return ''
  if (data.byteLength < 4 || data[0] !== 0x50 || data[1] !== 0x4b) return ''
  let files: Record<string, Uint8Array>
  try {
    files = unzipSync(data)
  } catch {
    return ''
  }
  if (ext === 'docx') return docxText(files).trim()
  if (ext === 'pptx') return pptxText(files).trim()
  return xlsxText(files).trim()
}

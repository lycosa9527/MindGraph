import { unzipSync } from 'fflate'

import { fitSkillGuidance } from './skillGuidance'

export interface ImportedSkill {
  name: string
  guidance: string
  styles: ImportedStyle[]
}

export interface ImportedStyle {
  name: string
  guidance: string
  palette: { primary: string; accent: string; background: string; text: string }
}

const MAX_ARCHIVE = 64 * 1024 * 1024
const MAX_ENTRIES = 2048
const MAX_DOCUMENT = 256 * 1024
const MAX_TOTAL = 2 * 1024 * 1024
const MAX_GUIDANCE = 21_000
const MAX_STYLES = 48
const MAX_REFERENCES = 10
const decoder = new TextDecoder('utf-8', { fatal: true })

interface Entry {
  name: string
  size: number
  originalSize: number
}

function invalid(): never {
  throw new Error('Invalid presentation skill')
}

function pathOf(name: string): string {
  const path = name.replaceAll('\\', '/')
  if (
    path.length > 512 ||
    /[:\p{Cc}\p{Cf}]/u.test(path) ||
    path
      .replace(/\/$/, '')
      .split('/')
      .some((part) => !part || part === '.' || part === '..')
  ) {
    invalid()
  }
  return path.toLowerCase()
}

const privateFile =
  /secrets?|credentials?|configs?|configuration|settings|passwords?|api[-_]?key|密钥|密码|配置|(?:^|[./_-])(?:env|tokens?|keys?|auth)(?:[./_-]|$)/
const referenceTopics = [
  /design|visual|设计/,
  /layout|版式|布局/,
  /generat|生成/,
  /style|theme|风格/,
  /typograph|fonts?|color|palette|字体|配色/,
  /slides?|story|critique|animation|motion|故事|动画|图表|可视化|互动/,
]

function referencePriority(path: string): number {
  if (!/^references\/[\p{L}\p{N}_-]+\.md$/u.test(path)) return -1
  return referenceTopics.findIndex((topic) => topic.test(path))
}

function selectEntries(entries: Entry[], standalone: boolean) {
  const paths = new Map<string, Entry>()
  for (const entry of entries) {
    const path = pathOf(entry.name)
    if (path.endsWith('/') || /(^|\/)(?:__macosx|\.[^/]*)(\/|$)/.test(path)) continue
    if (paths.has(path)) invalid()
    paths.set(path, entry)
  }
  const mains = [...paths.keys()].filter((path) =>
    standalone ? path.endsWith('.md') && !privateFile.test(path) : /(^|\/)skill\.md$/.test(path)
  )
  if (!mains.length) invalid()
  const depth = (path: string) => path.split('/').length
  const shallowest = Math.min(...mains.map(depth))
  const chosen = mains.filter((path) => depth(path) === shallowest)
  if (chosen.length !== 1) invalid()
  const main = chosen[0]
  const root = main.slice(0, main.lastIndexOf('/') + 1)
  const references: string[] = []
  const styles: string[] = []
  for (const path of paths.keys()) {
    if (!path.startsWith(root)) continue
    const relative = path.slice(root.length)
    if (privateFile.test(relative)) continue
    if (referencePriority(relative) >= 0) references.push(relative)
    if (/^references\/styles\/(?!index\.json$)[\p{L}\p{N}_-]+\.json$/u.test(relative)) {
      styles.push(relative)
    }
  }
  if (styles.length > MAX_STYLES) invalid()
  references.sort((a, b) => referencePriority(a) - referencePriority(b) || a.localeCompare(b))
  references.splice(MAX_REFERENCES)
  styles.sort()

  const selected = new Map<string, Entry>()
  let total = 0
  for (const path of [main.slice(root.length), ...references, ...styles]) {
    const entry = paths.get(root + path)
    if (!entry) invalid()
    const { size, originalSize } = entry
    total += originalSize
    if (
      !Number.isSafeInteger(originalSize) ||
      originalSize <= 0 ||
      originalSize > MAX_DOCUMENT ||
      !Number.isSafeInteger(size) ||
      size <= 0 ||
      size > MAX_DOCUMENT + 1024 ||
      originalSize > Math.max(64 * 1024, size * 200) ||
      total > MAX_TOTAL
    ) {
      invalid()
    }
    selected.set(path, entry)
  }
  return { main: main.slice(root.length), references, styles, selected }
}

function decode(bytes: Uint8Array, entry: Entry): string {
  if (bytes.length !== entry.originalSize) invalid()
  const text = decoder.decode(bytes).replace(/\r\n?/g, '\n').trim()
  if (!text || text.includes('\0')) invalid()
  return text
}

function cleanName(value: unknown): string {
  if (typeof value !== 'string') return ''
  return value
    .replace(/[^\p{L}\p{M}\p{N} ._()（）·-]+/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 80)
}

function hex(value: unknown): string {
  if (typeof value !== 'string' || !/^#?[a-f\d]{6}$/i.test(value.trim())) invalid()
  return `#${value.trim().replace(/^#/, '').toUpperCase()}`
}

function styleDetails(data: Record<string, unknown>) {
  const fields = {
    fonts: ['heading_ea', 'body_ea', 'heading_latin', 'body_latin', 'display_latin'],
    shape: ['radius', 'shadow', 'card_alpha', 'depth'],
    decor: ['number_style', 'bullet', 'emphasis', 'chrome'],
    forbid: ['pure_black', 'shadow'],
  }
  const details: string[] = []
  for (const [group, keys] of Object.entries(fields)) {
    const source = data[group]
    if (!source || typeof source !== 'object') continue
    for (const key of keys) {
      const value = (source as Record<string, unknown>)[key]
      if (
        typeof value === 'boolean' ||
        typeof value === 'number' ||
        (typeof value === 'string' && value.length <= 80 && cleanName(value) === value)
      ) {
        details.push(`${group}.${key}: ${value}`)
      }
    }
  }
  return details
}

function parseStyle(text: string, path: string): ImportedStyle {
  const data = JSON.parse(text) as Record<string, unknown>
  const colors = data?.palette as Record<string, unknown> | undefined
  if (!colors) invalid()
  const palette = {
    primary: hex(colors.primary),
    accent: hex(colors.accent),
    background: hex(colors.background ?? colors.bg_top),
    text: hex(colors.text),
  }
  const name =
    cleanName(data.label) || cleanName(data.name) || cleanName(path.split('/')[2].slice(0, -5))
  const rules = data.rules ?? []
  if (!name || !Array.isArray(rules) || rules.some((rule) => typeof rule !== 'string')) invalid()
  const guidance = fitSkillGuidance(
    [name, JSON.stringify(palette), ...rules, ...styleDetails(data)].join('\n'),
    2000
  )
  return { name, guidance, palette }
}

// Read scalar name and description. Discard tool configuration and other front matter.
function markdown(text: string) {
  const header = /^---[ \t]*\n([\s\S]*?)\n---[ \t]*(?:\n|$)/.exec(text)
  const name = cleanName(header?.[1].match(/^name:[ \t]*(.+)$/im)?.[1])
  const description = cleanName(header?.[1].match(/^description:[ \t]*(.+)$/im)?.[1])
  const body = text.slice(header?.[0].length ?? 0).trim()
  if (!body) invalid()
  return { name, description, body }
}

export async function importPresentationSkill(
  input: readonly File[] | Uint8Array,
  signal?: AbortSignal
): Promise<ImportedSkill> {
  signal?.throwIfAborted()
  const files = input instanceof Uint8Array ? [] : input
  if (!input.length || files.length > MAX_ENTRIES) invalid()
  const single = files.length === 1 && !files[0].webkitRelativePath
  const entries: Entry[] = []
  const local = new Map<string, File>()
  let archive = input instanceof Uint8Array ? input : undefined
  if (single && /\.zip$/i.test(files[0].name)) {
    if (files[0].size > MAX_ARCHIVE) invalid()
    archive = new Uint8Array(await files[0].arrayBuffer())
    signal?.throwIfAborted()
  }
  if (archive) {
    if (archive.length > MAX_ARCHIVE) invalid()
    // Inventory first, without inflating anything. Apply the same root and size
    // checks as folder imports before allowing fflate to allocate output buffers.
    unzipSync(archive, {
      filter(entry) {
        if (entries.length >= MAX_ENTRIES) invalid()
        entries.push(entry)
        return false
      },
    })
  } else {
    for (const file of files) {
      const name = file.webkitRelativePath || file.name
      entries.push({ name, size: file.size, originalSize: file.size })
      local.set(name, file)
    }
  }

  const { main, references, styles, selected } = selectEntries(entries, single && !archive)
  const names = new Set([...selected.values()].map((entry) => entry.name))
  const extracted = archive && unzipSync(archive, { filter: (entry) => names.has(entry.name) })
  const documents = new Map<string, string>()
  for (const [path, entry] of selected) {
    const bytes = extracted
      ? extracted[entry.name]
      : new Uint8Array(await (local.get(entry.name) ?? invalid()).arrayBuffer())
    signal?.throwIfAborted()
    documents.set(path, decode(bytes, entry))
  }

  const source = markdown(documents.get(main) ?? invalid())
  const name =
    source.name ||
    cleanName(source.body.match(/^#[ \t]+(.+)$/m)?.[1]) ||
    cleanName(selected.get(main)?.name.split(/[/\\]/).pop()?.slice(0, -3))
  if (!name) invalid()

  let guidance = source.description ? `${source.description}\n\n${source.body}` : source.body
  for (const path of references) {
    const { body } = markdown(documents.get(path) ?? invalid())
    guidance += `\n\n## ${path}\n${body}`
  }
  return {
    name,
    guidance: fitSkillGuidance(guidance, MAX_GUIDANCE),
    styles: styles.map((path) => parseStyle(documents.get(path) ?? invalid(), path)),
  }
}

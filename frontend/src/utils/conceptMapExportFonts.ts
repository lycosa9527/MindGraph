/**
 * Fast, cached WebFont CSS builder for concept-map html-to-image exports.
 *
 * Why this exists:
 * MindGraph eagerly loads Noto Sans SC & TC (400 & 600, both .woff2 and .woff = ~9.7 MB
 * binary, ~19 MB URL-encoded inside SVG) plus KaTeX fonts. html-to-image@1.11.11 embeds
 * EVERY @font-face rule across all stylesheets on EVERY toSvg() call with no pruning.
 *
 * For concept-map learning sheet captures:
 * 1. On Windows / macOS where native system CJK fonts (Microsoft YaHei / PingFang SC) are
 *    installed, Chrome's SVG rasterizer renders CJK natively in milliseconds without
 *    stuffing 10 MB of Noto Sans SC/TC font payloads into the SVG data URL.
 * 2. When a font IS embedded (e.g. KaTeX formulas, headless Linux without local CJK fonts,
 *    or Latin subsets), only `.woff2` is embedded (stripping redundant `.woff`/`.ttf`),
 *    KaTeX is skipped unless `.katex` exists, unicode-range is matched against actual
 *    rendered characters, and every fetched `.woff2` data URL is cached for the session.
 */

interface UnicodeRangeInterval {
  start: number
  end: number
}

const fontDataUrlCache = new Map<string, Promise<string | null>>()
let cachedLocalCjkFontAvailable: boolean | null = null

const HEAVY_CJK_FALLBACK_FAMILIES = new Set(['noto sans sc', 'noto sans tc'])

/** Parse a CSS `unicode-range` descriptor (e.g. `U+4E00-9FFF, U+30??, U+0020`). */
export function parseUnicodeRange(rangeStr: string): UnicodeRangeInterval[] {
  const trimmed = rangeStr.trim()
  if (!trimmed) return []
  const intervals: UnicodeRangeInterval[] = []
  for (const rawToken of trimmed.split(',')) {
    const token = rawToken.trim().toUpperCase()
    if (!token.startsWith('U+')) continue
    const body = token.slice(2)
    if (body.includes('?')) {
      const startHex = body.replace(/\?/g, '0')
      const endHex = body.replace(/\?/g, 'F')
      const start = Number.parseInt(startHex, 16)
      const end = Number.parseInt(endHex, 16)
      if (Number.isFinite(start) && Number.isFinite(end) && start <= end) {
        intervals.push({ start, end })
      }
      continue
    }
    const dashIdx = body.indexOf('-')
    if (dashIdx >= 0) {
      const start = Number.parseInt(body.slice(0, dashIdx), 16)
      const end = Number.parseInt(body.slice(dashIdx + 1), 16)
      if (Number.isFinite(start) && Number.isFinite(end) && start <= end) {
        intervals.push({ start, end })
      }
    } else {
      const cp = Number.parseInt(body, 16)
      if (Number.isFinite(cp)) {
        intervals.push({ start: cp, end: cp })
      }
    }
  }
  return intervals
}

export function unicodeRangeMatchesCodePoints(
  rangeStr: string,
  codePoints: ReadonlySet<number>
): boolean {
  const intervals = parseUnicodeRange(rangeStr)
  if (intervals.length === 0) return true
  for (const cp of codePoints) {
    for (const iv of intervals) {
      if (cp >= iv.start && cp <= iv.end) {
        return true
      }
    }
  }
  return false
}

export function collectTextCodePoints(text: string): Set<number> {
  const set = new Set<number>()
  for (const ch of text) {
    const cp = ch.codePointAt(0)
    if (cp !== undefined) {
      set.add(cp)
    }
  }
  return set
}

function hasCjkCodePoint(codePoints: ReadonlySet<number>): boolean {
  for (const cp of codePoints) {
    if ((cp >= 0x3000 && cp <= 0x9fff) || (cp >= 0xf900 && cp <= 0xfaff)) {
      return true
    }
  }
  return false
}

/**
 * Probe via Canvas 2D whether the host OS has a native CJK UI font installed
 * (Microsoft YaHei on Windows, PingFang SC / Hiragino Sans GB on macOS).
 */
export function hasLocalSystemCjkFont(): boolean {
  if (cachedLocalCjkFontAvailable !== null) {
    return cachedLocalCjkFontAvailable
  }
  if (typeof document === 'undefined') {
    cachedLocalCjkFontAvailable = false
    return false
  }
  try {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      cachedLocalCjkFontAvailable = false
      return false
    }
    const sample = '概念图测试微软雅黑学习单'
    ctx.font = '24px monospace'
    const baseWidth = ctx.measureText(sample).width
    for (const family of ['Microsoft YaHei', 'PingFang SC', 'Hiragino Sans GB']) {
      ctx.font = `24px "${family}", monospace`
      if (Math.abs(ctx.measureText(sample).width - baseWidth) > 0.5) {
        cachedLocalCjkFontAvailable = true
        return true
      }
    }
  } catch {
    // Headless or mocked canvas context: fall back to embedding woff2.
  }
  cachedLocalCjkFontAvailable = false
  return false
}

/**
 * When a `@font-face` `src` lists multiple formats (`.woff2` + `.woff`/`.ttf`),
 * keep only the `.woff2` source entry to halve Base64 payload size.
 */
export function preferWoff2SourceCss(cssText: string): string {
  return cssText.replace(/src\s*:\s*([^;]+);/i, (fullMatch, srcBody: string) => {
    const parts = srcBody.split(',').map((p) => p.trim())
    const woff2Only = parts.filter((part) => /\.woff2\b|format\(['"]?woff2['"]?\)/i.test(part))
    if (woff2Only.length === 0 || woff2Only.length === parts.length) {
      return fullMatch
    }
    return `src: ${woff2Only.join(', ')};`
  })
}

function resolveResourceUrl(rawUrl: string, baseHref: string | null): string {
  const cleaned = rawUrl.trim().replace(/^['"]|['"]$/g, '')
  if (/^(data:|https?:|blob:)/i.test(cleaned)) {
    return cleaned
  }
  const base =
    baseHref || (typeof window !== 'undefined' && window.location ? window.location.href : '')
  if (!base) return cleaned
  try {
    return new URL(cleaned, base).href
  } catch {
    return cleaned
  }
}

function fetchFontAsDataUrl(absoluteUrl: string): Promise<string | null> {
  if (absoluteUrl.startsWith('data:')) {
    return Promise.resolve(absoluteUrl)
  }
  const existing = fontDataUrlCache.get(absoluteUrl)
  if (existing) return existing

  const promise = (async (): Promise<string | null> => {
    try {
      const response = await fetch(absoluteUrl)
      if (!response.ok) return null
      const blob = await response.blob()
      return await new Promise<string | null>((resolve) => {
        const reader = new FileReader()
        reader.onloadend = () => {
          resolve(typeof reader.result === 'string' ? reader.result : null)
        }
        reader.onerror = () => resolve(null)
        reader.readAsDataURL(blob)
      })
    } catch {
      return null
    }
  })()

  fontDataUrlCache.set(absoluteUrl, promise)
  return promise
}

async function inlineFontRuleUrls(
  cssText: string,
  baseHref: string | null
): Promise<string | null> {
  const prunedCss = preferWoff2SourceCss(cssText)
  const urlPattern = /url\(\s*(['"]?)([^'")]+)\1\s*\)/g
  const matches: Array<{ full: string; rawUrl: string }> = []
  let match: RegExpExecArray | null
  while ((match = urlPattern.exec(prunedCss)) !== null) {
    matches.push({ full: match[0], rawUrl: match[2] })
  }
  if (matches.length === 0) return null

  const replacements = await Promise.all(
    matches.map(async ({ full, rawUrl }) => {
      if (rawUrl.startsWith('data:')) {
        return { full, dataUrl: rawUrl }
      }
      const absUrl = resolveResourceUrl(rawUrl, baseHref)
      const dataUrl = await fetchFontAsDataUrl(absUrl)
      return { full, dataUrl }
    })
  )

  let inlined = prunedCss
  let embeddedAny = false
  for (const { full, dataUrl } of replacements) {
    if (!dataUrl) continue
    inlined = inlined.replace(full, `url("${dataUrl}")`)
    embeddedAny = true
  }
  return embeddedAny ? inlined : null
}

/** Clear in-memory caches (for unit tests). */
export function clearConceptMapFontEmbedCache(): void {
  fontDataUrlCache.clear()
  cachedLocalCjkFontAvailable = null
}

/**
 * Build a minimal `@font-face` CSS bundle for concept-map exports.
 * Returns `undefined` when stylesheets cannot be inspected so html-to-image falls back safely.
 */
export async function buildMatchedFontEmbedCss(
  root: HTMLElement,
  options?: { hasLocalCjkFont?: boolean; uiLanguage?: string }
): Promise<string | undefined> {
  const doc = root.ownerDocument
  if (!doc || !doc.styleSheets || doc.styleSheets.length === 0) {
    return undefined
  }

  const codePoints = collectTextCodePoints(root.textContent ?? '')
  if (codePoints.size === 0) {
    return ''
  }
  const needsKatex = Boolean(root.querySelector('.katex'))
  const needsCjk = hasCjkCodePoint(codePoints)
  const localCjkAvailable = options?.hasLocalCjkFont ?? hasLocalSystemCjkFont()
  const isTraditionalZh = (options?.uiLanguage ?? '').toLowerCase() === 'zh-tw'

  const matchedRules: Array<{ cssText: string; baseHref: string | null }> = []
  let inspectedAnyFontFace = false

  for (const sheet of Array.from(doc.styleSheets)) {
    let rules: CSSRuleList
    try {
      rules = sheet.cssRules
    } catch {
      continue
    }
    const baseHref = sheet.href ?? null
    for (const rule of Array.from(rules)) {
      if (rule.type !== CSSRule.FONT_FACE_RULE) continue
      inspectedAnyFontFace = true
      const fontRule = rule as CSSFontFaceRule
      const src = fontRule.style.getPropertyValue('src')
      if (!src || !src.includes('url(')) continue

      const family = fontRule.style
        .getPropertyValue('font-family')
        .replace(/['"]/g, '')
        .trim()
        .toLowerCase()

      if (!needsKatex && family.startsWith('katex')) {
        continue
      }
      if (HEAVY_CJK_FALLBACK_FAMILIES.has(family)) {
        if (!needsCjk || localCjkAvailable) {
          continue
        }
        if (family === 'noto sans tc' && !isTraditionalZh) {
          continue
        }
        if (family === 'noto sans sc' && isTraditionalZh) {
          continue
        }
      }

      const unicodeRange = fontRule.style.getPropertyValue('unicode-range')
      if (unicodeRange && !unicodeRangeMatchesCodePoints(unicodeRange, codePoints)) {
        continue
      }

      matchedRules.push({ cssText: fontRule.cssText, baseHref })
    }
  }

  if (!inspectedAnyFontFace) {
    return undefined
  }
  if (matchedRules.length === 0) {
    return ''
  }

  const inlined = await Promise.all(
    matchedRules.map(({ cssText, baseHref }) => inlineFontRuleUrls(cssText, baseHref))
  )
  return inlined.filter((entry): entry is string => Boolean(entry)).join('\n')
}

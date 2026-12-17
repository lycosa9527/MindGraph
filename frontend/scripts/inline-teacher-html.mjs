/**
 * Fold the teacher Vite build into one HTML file a teacher can double-click.
 */
import { existsSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const dist = resolve(dirname(fileURLToPath(import.meta.url)), '../dist-teacher')

/** KaTeX faces are not installed. Formulas use Times / the system serif. */
function stripKatexFontFaces(css) {
  return css.replace(/@font-face\{[^}]*\}/g, (block) => (block.includes('KaTeX_') ? '' : block))
}

const htmlPath = join(dist, 'teacher.html')
if (!existsSync(htmlPath)) {
  throw new Error(`No teacher.html in ${dist}`)
}

const htmlDir = dirname(htmlPath)
let html = readFileSync(htmlPath, 'utf8')

html = html.replace(/<link\b[^>]*\bhref="([^"]+\.css)"[^>]*>/g, (tag, href) => {
  if (/^https?:/i.test(href)) {
    return tag
  }
  const css = stripKatexFontFaces(readFileSync(resolve(htmlDir, href.split('?')[0]), 'utf8'))
  return `<style>${css.replace(/<\/style/gi, '<\\/style')}</style>`
})

html = html.replace(
  /<script\b([^>]*?)\bsrc="([^"]+\.js)"([^>]*)>\s*<\/script>/g,
  (tag, before, src, after) => {
    if (/^https?:/i.test(src)) {
      return tag
    }
    const js = readFileSync(resolve(htmlDir, src.split('?')[0]), 'utf8').replace(
      /<\/script/gi,
      '<\\/script'
    )
    const attrs = `${before} ${after}`.replace(/\s+/g, ' ').trim()
    return `<script ${attrs}>${js}</script>`
  }
)

const out = join(dist, 'mindgraph-teacher.html')
writeFileSync(out, html)
rmSync(join(dist, 'assets'), { recursive: true, force: true })
rmSync(htmlPath, { force: true })
const mb = (statSync(out).size / (1024 * 1024)).toFixed(1)
console.log(`teacher html ${out} (${mb} MB)`)

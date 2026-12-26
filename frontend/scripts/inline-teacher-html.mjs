/**
 * Fold the teacher Vite build into one HTML file a teacher can double-click.
 */
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const canvasOnly = process.env.TEACHER_CANVAS_ONLY === '1'
const dist = resolve(
  dirname(fileURLToPath(import.meta.url)),
  canvasOnly ? '../dist-teacher-canvas' : '../dist-teacher'
)
const inputName = canvasOnly ? 'teacher-canvas.html' : 'teacher.html'
const outputName = canvasOnly ? 'mindgraph-canvas.html' : 'mindgraph-teacher.html'

/** KaTeX faces are not installed. Formulas use Times / the system serif. */
function stripKatexFontFaces(css) {
  return css.replace(/@font-face\{[^}]*\}/g, (block) => (block.includes('KaTeX_') ? '' : block))
}

const htmlPath = join(dist, inputName)
if (!existsSync(htmlPath)) {
  throw new Error(`No ${inputName} in ${dist}`)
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

const out = join(dist, outputName)
writeFileSync(out, html)
rmSync(join(dist, 'assets'), { recursive: true, force: true })
rmSync(htmlPath, { force: true })
const mb = (statSync(out).size / (1024 * 1024)).toFixed(1)
console.log(`teacher html ${out} (${mb} MB)`)

const skillDir = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../openclaw/skills/mindgraph'
)
if (canvasOnly) {
  const skillExamples = join(skillDir, 'examples')
  mkdirSync(skillExamples, { recursive: true })
  const skillCopy = join(skillExamples, 'mindgraph-canvas.html')
  copyFileSync(out, skillCopy)
  console.log(`skill canvas ${skillCopy}`)
} else {
  const skillCopy = join(skillDir, 'mindgraph-teacher.html')
  copyFileSync(out, skillCopy)
  console.log(`skill teacher ${skillCopy}`)
}

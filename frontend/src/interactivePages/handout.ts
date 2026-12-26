import { TEACHER_BOOT_DIAGRAM_ID, TEACHER_BOOT_SCRIPT_ID } from '@/teacher/bootPage'

import type { PageSource, PlayerData } from './deck'
import css from './player.css?raw'
import player from './player.js?raw'

function jsonTag(id: string, payload: unknown): string {
  const text = JSON.stringify(payload).replaceAll('<', '\\u003c')
  return `<script type="application/json" id="${id}">${text}</script>`
}

function withDiagram(template: string, source: PageSource, language: string): string {
  const boot = jsonTag(TEACHER_BOOT_SCRIPT_ID, {
    title: source.title,
    diagram_type: source.type,
    spec: source.spec,
    language,
    diagramId: TEACHER_BOOT_DIAGRAM_ID,
    storageId: crypto.randomUUID(),
    canvasOnly: true,
  })
  const tag = new RegExp(
    `<script\\b[^>]*\\bid=["']${TEACHER_BOOT_SCRIPT_ID}["'][^>]*>[\\s\\S]*?</script>`,
    'i'
  )
  const end = template.lastIndexOf('</body>')
  if (end < 0 || !template.includes('id="app"') || !template.includes('</head>')) {
    throw new Error('Invalid teacher template')
  }
  const body = template.slice(0, end)
  return tag.test(body)
    ? body.replace(tag, () => boot)
    : body.replace('</head>', () => `${boot}</head>`)
}

/** Only trusted player code is executable. All diagram and generated text stays in JSON. */
export function makeHandout(
  template: string,
  source: PageSource | null,
  data: PlayerData,
  language: string
): File {
  const html = source
    ? withDiagram(template, source, language)
    : '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>'
  const presentation = `
    <div id="mg-presentation" tabindex="0" style="position:fixed;inset:0;z-index:2147483647"></div>
    ${jsonTag('mg-presentation-data', data)}
    <script type="module">
      ${player}
      const data = JSON.parse(document.getElementById('mg-presentation-data').textContent)
      document.title = data.deck.title
      const host = document.getElementById('mg-presentation')
      mountPlayer(host, data, ${JSON.stringify(css)}, document.getElementById('app'))
      host.focus()
    </script>`
  const filename =
    data.deck.title
      .replace(/[\\/:*?"<>|]/g, '-')
      .trim()
      .slice(0, 100) || 'MindGraph'
  return new File([html, presentation, '</body></html>'], `${filename}.html`, {
    type: 'text/html',
  })
}

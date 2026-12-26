export const PAGE_HTML_LIMIT = 180_000

export function isPageHtml(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.length > 0 &&
    value.length <= PAGE_HTML_LIMIT &&
    /<html[\s>]/i.test(value) &&
    /<body[\s>]/i.test(value) &&
    /<\/html>/i.test(value)
  )
}

export function pageTitle(html: string, fallback: string) {
  const match = /<title[^>]*>([\s\S]*?)<\/title>/i.exec(html)
  const title = match?.[1]
    .replace(/<[^>]+>/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return (title || fallback || 'MindGraph').slice(0, 200)
}

export function pageFile(html: string, title: string) {
  const name =
    title
      .replace(/[\\/:*?"<>|]/g, '-')
      .trim()
      .slice(0, 100) || 'MindGraph'
  return new File([html], `${name}.html`, { type: 'text/html' })
}

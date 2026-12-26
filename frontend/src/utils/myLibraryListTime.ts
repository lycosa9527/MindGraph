/**
 * Compact timestamps for the 我的成果库 list columns.
 * Chinese UI uses the month-day clock shown on the list; other locales follow Intl.
 */

export function formatMyLibraryListTime(ms: number, locale: string): string {
  if (!ms) {
    return ''
  }
  const date = new Date(ms)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const tag = locale === 'zh' || locale === 'zh-tw' ? 'zh-CN' : locale || 'en'
  return new Intl.DateTimeFormat(tag, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

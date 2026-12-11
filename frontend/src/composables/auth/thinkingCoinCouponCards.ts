/**
 * Helpers for thinking-coin gift-card issuance.
 */

/** Default gift-card expiry: three calendar months from today (Beijing date input). */
export function defaultCouponExpiryIso(months = 3): string {
  const date = new Date()
  date.setHours(0, 0, 0, 0)
  date.setMonth(date.getMonth() + months)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatCouponExpiryLabel(isoDate: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim())
  if (!match) return isoDate
  return `${match[1]}.${match[2]}.${match[3]}`
}

export function formatCouponExpiryFromIso(iso: string | null | undefined): string {
  if (!iso) return '—'
  const day = iso.slice(0, 10)
  if (/^\d{4}-\d{2}-\d{2}$/.test(day)) {
    return formatCouponExpiryLabel(day)
  }
  return iso
}

export function buildCouponBatchCopywriting(input: {
  title: string
  coins: number
  quantity: number
  expiresLabel: string
  codes?: readonly string[]
}): string {
  const title = input.title.trim() || '思维币礼券'
  const expires =
    input.expiresLabel && input.expiresLabel !== '—'
      ? `，有效期至 ${input.expiresLabel}`
      : ''
  const codes = (input.codes ?? []).map((code) => code.trim()).filter(Boolean)
  const codeLine =
    codes.length === 1
      ? `兑换码：${codes[0]}。`
      : codes.length > 1
        ? `兑换码（共 ${codes.length} 个）：\n${codes.join('\n')}\n`
        : ''
  return (
    `感谢您对迈特教研的支持！现赠送您「${title}」思维币礼券，面额 ${input.coins} 思维币` +
    `${expires}。${codeLine}` +
    `请打开 MindGraph，在账户中心 → 思维币 → 卡券兑换 中输入兑换码领取。祝教学顺利！`
  )
}

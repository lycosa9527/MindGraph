/**
 * Test thinking-coin checkout: 1 yuan credits 100 coins.
 */
import { MARKET_PAY_NEED_LOGIN, writeAlipayPagePayForm } from '@/composables/markets/marketPagePay'
import { apiRequest, parseApiErrorDetail } from '@/utils/apiClient'

export const THINKING_COIN_COINS_PER_YUAN = 100
export const THINKING_COIN_YUAN_MIN = 1
export const THINKING_COIN_YUAN_MAX = 100
export const THINKING_COIN_YUAN_PRESETS = [1, 5, 10] as const
/** Alipay asks merchants to query a face-to-face order about every 5 seconds. */
export const THINKING_COIN_QR_POLL_MS = 5000
/** Keep the previous code in the poll briefly so a last-second scan still credits. */
export const THINKING_COIN_QR_GRACE_MS = 60_000
/** Fallback when the server omits expires_in_seconds. Matches the 2-minute Alipay timeout. */
export const THINKING_COIN_QR_TTL_SECONDS = 120

export interface ThinkingCoinTopupOrder {
  order_id: number
  amount_minor: number
  coins: number
  qr_code: string
  expires_in_seconds?: number
}

export function formatQrCountdown(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${minutes}:${rest.toString().padStart(2, '0')}`
}

export type AlipayPaymentToast = {
  type: 'success' | 'info' | 'warning' | 'error'
  key: string
}

/** Toast only for a real Alipay outcome. Waiting for a scan stays quiet. */
export function alipayPaymentToast(state: string | null | undefined): AlipayPaymentToast | null {
  if (state === 'paid') {
    return { type: 'success', key: 'thinkingCoins.personal.toastPaid' }
  }
  if (state === 'pending') {
    return { type: 'info', key: 'thinkingCoins.personal.toastPending' }
  }
  if (state === 'closed') {
    return { type: 'warning', key: 'thinkingCoins.personal.toastClosed' }
  }
  if (state === 'failed') {
    return { type: 'error', key: 'thinkingCoins.personal.toastFailed' }
  }
  return null
}

export function thinkingCoinQrImageUrl(qrCode: string, size = 220): string {
  return `/api/qrcode?data=${encodeURIComponent(qrCode)}&size=${size}`
}

export function parseTopupYuan(raw: string): number | null {
  const text = raw.trim()
  if (!/^\d+$/.test(text)) {
    return null
  }
  const yuan = Number(text)
  if (!Number.isInteger(yuan) || yuan < THINKING_COIN_YUAN_MIN || yuan > THINKING_COIN_YUAN_MAX) {
    return null
  }
  return yuan
}

export function coinsForYuan(yuan: number): number {
  return yuan * THINKING_COIN_COINS_PER_YUAN
}

export async function createThinkingCoinTopup(yuan: number): Promise<ThinkingCoinTopupOrder> {
  const response = await apiRequest('/api/auth/thinking-coins/alipay-topup', {
    method: 'POST',
    body: JSON.stringify({ yuan }),
  })
  if (response.status === 401) {
    throw new Error(MARKET_PAY_NEED_LOGIN)
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, '无法创建订单'))
  }
  return (await response.json()) as ThinkingCoinTopupOrder
}

export async function startThinkingCoinAlipayPay(
  yuan: number,
  renderForm: (html: string) => void = writeAlipayPagePayForm
): Promise<void> {
  const order = await createThinkingCoinTopup(yuan)
  const response = await apiRequest(`/api/markets/orders/${order.order_id}/pay`, { method: 'POST' })
  if (response.status === 401) {
    throw new Error(MARKET_PAY_NEED_LOGIN)
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, '无法发起支付宝支付'))
  }
  const html = await response.text()
  if (!html.includes('<form')) {
    throw new Error('支付宝未返回支付表单')
  }
  renderForm(html)
}

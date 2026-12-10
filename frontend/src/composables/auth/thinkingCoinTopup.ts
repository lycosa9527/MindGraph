/**
 * Fixed thinking-coin pack: 9.9 yuan credits 200 coins.
 */
import { MARKET_PAY_NEED_LOGIN, writeAlipayPagePayForm } from '@/composables/markets/marketPagePay'
import { apiRequest, parseApiErrorDetail } from '@/utils/apiClient'

export const THINKING_COIN_PACK_YUAN = '9.9'
export const THINKING_COIN_PACK_COINS = 200
export const THINKING_COIN_PACK_PRICE_MINOR = 990

export interface ThinkingCoinTopupOrder {
  order_id: number
  amount_minor: number
  coins: number
}

export interface PublishedCoinPlan {
  key: string
  name: string
  note: string
  price_yuan: number
  coins: number
  listed: boolean
  purchasable: boolean
}

export function formatThinkingCoinYuan(value: number): string {
  if (!Number.isFinite(value)) return '0'
  const rounded = Math.round(value * 100) / 100
  if (Number.isInteger(rounded)) return String(rounded)
  return rounded.toFixed(2).replace(/0$/, '')
}

export type AlipayPaymentToast = {
  type: 'success' | 'info' | 'warning' | 'error'
  key: string
}

/** Toast only for a real Alipay outcome. An unpaid order stays quiet. */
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

export async function fetchThinkingCoinPlans(): Promise<PublishedCoinPlan[]> {
  const response = await apiRequest('/api/auth/thinking-coins/plans')
  if (!response.ok) {
    throw new Error('plans')
  }
  const payload = (await response.json()) as { plans?: PublishedCoinPlan[] }
  return Array.isArray(payload.plans) ? payload.plans : []
}

export async function createThinkingCoinTopup(planKey = 'pack'): Promise<ThinkingCoinTopupOrder> {
  const response = await apiRequest('/api/auth/thinking-coins/alipay-topup', {
    method: 'POST',
    body: JSON.stringify({ plan_key: planKey }),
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
  planKey = 'pack',
  renderForm: (html: string) => void = writeAlipayPagePayForm
): Promise<void> {
  const order = await createThinkingCoinTopup(planKey)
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

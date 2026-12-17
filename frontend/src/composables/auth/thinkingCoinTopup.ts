/**
 * Published thinking-coin plans and Alipay checkout.
 */
import {
  MarketPayError,
  paymentRequest,
  writeAlipayPagePayForm,
} from '@/composables/markets/marketPagePay'

// Defaults for the admin catalog editor only; never quote these to buyers.
export const THINKING_COIN_PACK_YUAN = '9.9'
export const THINKING_COIN_PACK_COINS = 200

interface ThinkingCoinTopupOrder {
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

const PAY_ERROR_KEYS: Record<string, string> = {
  'Plan is not available': 'thinkingCoins.personal.planUnavailable',
  'Missing checkout quote': 'thinkingCoins.personal.planUnavailable',
  'Checkout expired': 'thinkingCoins.personal.toastClosed',
  'Alipay is not configured': 'thinkingCoins.personal.marketsOff',
  'Alipay checkout unavailable': 'thinkingCoins.personal.marketsOff',
}

export function thinkingCoinPayErrorKey(error: unknown): string {
  if (error instanceof MarketPayError && error.status === 401) return 'auth.sessionExpired'
  const message = error instanceof Error ? error.message.trim() : ''
  return Object.prototype.hasOwnProperty.call(PAY_ERROR_KEYS, message)
    ? PAY_ERROR_KEYS[message]
    : 'thinkingCoins.personal.payFailed'
}

export function formatThinkingCoinYuan(value: number): string {
  if (!Number.isFinite(value)) return '0'
  const rounded = Math.round(value * 100) / 100
  if (Number.isInteger(rounded)) return String(rounded)
  return rounded.toFixed(2).replace(/0$/, '')
}

/** Same range and exact whole-fen precision as the published catalog. */
export function validCoinPlanPrice(value: number): boolean {
  return (
    Number.isFinite(value) &&
    value >= 0 &&
    value <= 100_000 &&
    Math.round(value * 100) / 100 === value
  )
}

type AlipayPaymentToast = {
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
  if (state === 'closed' || state === 'cancelled') {
    return { type: 'warning', key: 'thinkingCoins.personal.toastClosed' }
  }
  if (state === 'failed') {
    return { type: 'error', key: 'thinkingCoins.personal.toastFailed' }
  }
  return null
}

export async function fetchThinkingCoinPlans(signal: AbortSignal): Promise<PublishedCoinPlan[]> {
  const response = await paymentRequest('/api/auth/thinking-coins/plans', {
    signal,
    cache: 'no-store',
  })
  const payload = (await response.json()) as { plans?: PublishedCoinPlan[] }
  if (!Array.isArray(payload.plans)) return []
  return payload.plans.filter(
    (plan) =>
      plan &&
      typeof plan.key === 'string' &&
      plan.key.length > 0 &&
      validCoinPlanPrice(plan.price_yuan) &&
      Number.isSafeInteger(plan.coins) &&
      plan.coins >= 0 &&
      plan.coins <= 1_000_000 &&
      (plan.listed === true || plan.key === 'pro' || plan.key === 'annual')
  )
}

export function canPurchasePlan(plan: PublishedCoinPlan): boolean {
  return plan.listed === true && plan.purchasable === true && plan.price_yuan > 0 && plan.coins > 0
}

export async function startThinkingCoinAlipayPay(
  plan: PublishedCoinPlan,
  signal: AbortSignal
): Promise<HTMLFormElement> {
  if (!canPurchasePlan(plan)) throw new Error('Plan is not available')
  const expectedMinor = Math.round(plan.price_yuan * 100)
  const expectedCoins = plan.coins
  const response = await paymentRequest('/api/auth/thinking-coins/alipay-topup', {
    method: 'POST',
    body: JSON.stringify({ plan_key: plan.key }),
    signal,
  })
  const order = (await response.json()) as ThinkingCoinTopupOrder
  signal.throwIfAborted()
  if (!Number.isSafeInteger(order.order_id) || order.order_id < 1) {
    throw new Error('Invalid checkout order')
  }
  // The catalog may have changed between rendering the card and creating the order.
  if (order.amount_minor !== expectedMinor || order.coins !== expectedCoins) {
    throw new Error('Plan is not available')
  }
  const pay = await paymentRequest(`/api/markets/orders/${order.order_id}/pay`, {
    method: 'POST',
    signal,
  })
  const html = await pay.text()
  signal.throwIfAborted()
  return writeAlipayPagePayForm(html)
}

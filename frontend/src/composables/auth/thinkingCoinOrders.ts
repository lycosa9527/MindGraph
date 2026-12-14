/**
 * Personal market orders for the thinking-coins upgrade page.
 */
import type { MarketOrderSnapshot } from '@/composables/markets/marketPagePay'
import { apiRequestJson } from '@/utils/apiClient'

export const ORDER_STATUSES = ['pending', 'paid', 'closed', 'cancelled'] as const

export type OrderFilter = 'org' | 'plan' | 'type' | 'credited' | 'payment' | 'status'

export function orderFilterOptions(
  filter: OrderFilter | null,
  plans: Array<{ key: string; label_key: string }>
): [string, string][] {
  switch (filter) {
    case 'plan':
      return [
        ['', 'thinkingCoins.admin.orderProductAll'],
        ...plans.map<[string, string]>(({ key, label_key }) => [key, label_key]),
      ]
    case 'type':
      return [
        ['', 'thinkingCoins.admin.orderTypeAll'],
        ['topup', 'thinkingCoins.orders.type.topup'],
        ['subscription', 'thinkingCoins.orders.type.subscription'],
        ['other', 'thinkingCoins.admin.orderTypeOther'],
      ]
    case 'credited':
      return [
        ['', 'thinkingCoins.admin.orderCreditAll'],
        ['yes', 'thinkingCoins.admin.orderCredited'],
        ['no', 'thinkingCoins.admin.orderNotCredited'],
      ]
    case 'payment':
      return [
        ['', 'thinkingCoins.admin.orderPayAll'],
        ['alipay', 'thinkingCoins.admin.orderPaymentAlipay'],
        ['none', 'thinkingCoins.admin.orderPayNone'],
      ]
    case 'status':
      return [
        ['', 'thinkingCoins.admin.orderFilterAll'],
        ...ORDER_STATUSES.map<[string, string]>((name) => [
          name,
          `thinkingCoins.orders.status.${name}`,
        ]),
      ]
    default:
      return []
  }
}

export function orderStatusKey(status: string): string | null {
  return ORDER_STATUSES.some((name) => name === status)
    ? `thinkingCoins.orders.status.${status}`
    : null
}

export function formatOrderPrice(amountMinor: number, currency: string): string {
  const amount = (amountMinor / 100).toFixed(2)
  return currency === 'CNY' ? `¥${amount}` : `${currency} ${amount}`
}

export async function fetchMyMarketOrders(signal: AbortSignal): Promise<MarketOrderSnapshot[]> {
  const rows = await apiRequestJson<MarketOrderSnapshot[]>(
    '/api/auth/thinking-coins/orders?limit=100',
    {
      signal,
      cache: 'no-store',
    }
  )
  if (!Array.isArray(rows)) throw new Error('Invalid order list')
  return rows
}

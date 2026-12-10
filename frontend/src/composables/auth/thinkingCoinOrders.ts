/**
 * Personal market orders for the thinking-coins upgrade page.
 */
import { apiRequest, parseApiErrorDetail } from '@/utils/apiClient'

export interface ThinkingCoinMarketOrder {
  id: number
  listing_id: number
  listing_slug?: string | null
  listing_title?: string | null
  listing_kind?: string | null
  out_trade_no: string
  status: string
  amount_minor: number
  currency: string
  subscription_id?: number | null
  payment_method?: string | null
  created_at: string
  paid_at?: string | null
  alipay_state?: string | null
}

export function formatOrderYuan(amountMinor: number): string {
  return (amountMinor / 100).toFixed(2)
}

export async function fetchMyMarketOrders(limit = 50): Promise<ThinkingCoinMarketOrder[]> {
  const response = await apiRequest(`/api/auth/thinking-coins/orders?limit=${limit}`)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, '无法加载订单'))
  }
  const rows = (await response.json()) as ThinkingCoinMarketOrder[]
  return Array.isArray(rows) ? rows : []
}

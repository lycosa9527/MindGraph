/**
 * Alipay PC page-pay checkout for Market listings (电脑网站支付).
 */
import { apiRequest, parseApiErrorDetail } from '@/utils/apiClient'

const GATEWAYS = ['https://openapi.alipay.com', 'https://openapi-sandbox.dl.alipaydev.com']

export interface MarketOrderSnapshot {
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
  created_at: string
  payment_method?: string | null
  paid_at?: string | null
  alipay_state?: string | null
}

export class MarketPayError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message)
  }
}

export function parseAlipayReturnOrderId(query: Record<string, unknown>): number | null {
  if (query.alipay !== 'return') return null
  const raw = query.order_id
  const value = Array.isArray(raw) && raw.length === 1 ? raw[0] : raw
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return null
  const parsed = Number(value)
  return Number.isSafeInteger(parsed) ? parsed : null
}

/** Only copy the gateway URL and SDK fields, not its auto-submit script or target. */
export function writeAlipayPagePayForm(html: string): HTMLFormElement {
  const source = new DOMParser().parseFromString(html, 'text/html').querySelector('form')
  const action = source?.getAttribute('action')
  if (!source || !action || source.method.toLowerCase() !== 'post') {
    throw new Error('Invalid checkout form')
  }
  const url = new URL(action)
  if (!GATEWAYS.includes(url.origin) || url.pathname !== '/gateway.do') {
    throw new Error('Invalid checkout gateway')
  }
  const form = document.createElement('form')
  form.method = 'post'
  form.action = action
  form.target = '_self'
  for (const field of source.querySelectorAll<HTMLInputElement>('input[name]')) {
    const input = document.createElement('input')
    input.type = 'hidden'
    input.name = field.name
    input.value = field.value
    form.appendChild(input)
  }
  if (!form.childElementCount) throw new Error('Empty checkout form')
  form.hidden = true
  document.body.appendChild(form)
  try {
    HTMLFormElement.prototype.submit.call(form)
    return form
  } catch (error) {
    form.remove()
    throw error
  }
}

export async function paymentRequest(path: string, options: RequestInit): Promise<Response> {
  const response = await apiRequest(path, options)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new MarketPayError(response.status, parseApiErrorDetail(payload, response.statusText))
  }
  return response
}

export async function fetchMarketOrder(
  orderId: number,
  signal: AbortSignal
): Promise<MarketOrderSnapshot> {
  const response = await paymentRequest(`/api/markets/orders/${orderId}`, {
    signal,
    cache: 'no-store',
  })
  return response.json()
}

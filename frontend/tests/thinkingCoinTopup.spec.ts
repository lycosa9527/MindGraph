import { describe, expect, it, vi } from 'vitest'

import {
  alipayPaymentToast,
  startThinkingCoinAlipayPay,
  thinkingCoinPayErrorKey,
} from '@/composables/auth/thinkingCoinTopup'
import { MarketPayError } from '@/composables/markets/marketPagePay'
import { apiRequest } from '@/utils/apiClient'

vi.mock('@/utils/apiClient', () => ({ apiRequest: vi.fn() }))

const plan = {
  key: 'weekly',
  name: 'Weekly',
  note: '',
  price_yuan: 12.99,
  coins: 270,
  listed: true,
  purchasable: true,
}

describe('thinking coin pack', () => {
  it('submits the published quote only after the order matches it', async () => {
    const submit = vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => undefined)
    const { signal } = new AbortController()
    vi.mocked(apiRequest)
      .mockResolvedValueOnce(Response.json({ order_id: 42, amount_minor: 1299, coins: 270 }))
      .mockResolvedValueOnce(
        new Response(
          '<form method="post" action="https://openapi.alipay.com/gateway.do?charset=utf-8"><input name="biz_content" value="data"></form>'
        )
      )
    const form = await startThinkingCoinAlipayPay(plan, signal)
    expect(apiRequest).toHaveBeenNthCalledWith(1, '/api/auth/thinking-coins/alipay-topup', {
      method: 'POST',
      body: JSON.stringify({ plan_key: 'weekly' }),
      signal,
    })
    expect(apiRequest).toHaveBeenNthCalledWith(2, '/api/markets/orders/42/pay', {
      method: 'POST',
      signal,
    })
    expect(submit).toHaveBeenCalledOnce()
    expect(form.action).toContain('?charset=utf-8')
    form.remove()
  })

  it.each([
    { order_id: 4, amount_minor: 1300, coins: 270 },
    { order_id: 4, amount_minor: 1299, coins: 220 },
    { order_id: 0, amount_minor: 1299, coins: 270 },
  ])('does not pay a malformed or repriced order: %o', async (order) => {
    vi.mocked(apiRequest).mockResolvedValueOnce(Response.json(order))
    await expect(startThinkingCoinAlipayPay(plan, new AbortController().signal)).rejects.toThrow()
    expect(apiRequest).toHaveBeenCalledOnce()
  })

  it('never starts checkout for disabled plans', async () => {
    await expect(
      startThinkingCoinAlipayPay({ ...plan, purchasable: false }, new AbortController().signal)
    ).rejects.toThrow('Plan is not available')
    expect(apiRequest).not.toHaveBeenCalled()
  })

  it('maps a refused plan and a missing Alipay config to translated messages', () => {
    expect(thinkingCoinPayErrorKey(new Error('Plan is not available'))).toBe(
      'thinkingCoins.personal.planUnavailable'
    )
    expect(thinkingCoinPayErrorKey(new Error('Alipay is not configured'))).toBe(
      'thinkingCoins.personal.marketsOff'
    )
    expect(thinkingCoinPayErrorKey(new MarketPayError(401, 'Unauthorized'))).toBe(
      'auth.sessionExpired'
    )
    expect(thinkingCoinPayErrorKey(new Error('network'))).toBe('thinkingCoins.personal.payFailed')
  })

  it('toasts paid, pending, closed, and failed, and stays quiet before payment', () => {
    expect(alipayPaymentToast('waiting')).toBeNull()
    expect(alipayPaymentToast(null)).toBeNull()
    expect(alipayPaymentToast('paid')?.type).toBe('success')
    expect(alipayPaymentToast('pending')?.type).toBe('info')
    expect(alipayPaymentToast('closed')?.type).toBe('warning')
    expect(alipayPaymentToast('failed')?.type).toBe('error')
  })
})

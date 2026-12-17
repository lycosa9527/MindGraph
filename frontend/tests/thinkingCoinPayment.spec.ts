import { effectScope, nextTick, reactive } from 'vue'

import { afterEach, assert, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  useThinkingCoinCheckout,
  useThinkingCoinReturn,
} from '@/composables/auth/useThinkingCoinPayment'
import { apiRequest } from '@/utils/apiClient'

const route = reactive({
  path: '/thinking-coins/upgrade',
  hash: '#plans',
  query: { alipay: 'return', order_id: '7', tab: 'personal', source: 'wallet', sign: 'test' },
})
const replace = vi.fn()
const notify = {
  successKey: vi.fn(),
  infoKey: vi.fn(),
  errorKey: vi.fn(),
  warningKey: vi.fn(),
}
vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ replace }),
}))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => notify }))
vi.mock('@/composables/core/useFeatureFlags', () => ({
  useFeatureFlags: () => ({
    featureThinkingCoins: { value: true },
    featureMarkets: { value: false },
    isLoading: { value: false },
  }),
}))
vi.mock('@/utils/apiClient', () => ({
  apiRequest: vi.fn(),
  parseApiErrorDetail: (body: { detail: string }) => body.detail,
}))

const plan = {
  key: 'pack',
  name: 'Pack',
  note: '',
  coins: 200,
  price_yuan: 9.9,
  listed: true,
  purchasable: true,
}
const order = { id: 7, listing_kind: 'thinking_coin_topup' }
const request = vi.mocked(apiRequest)
const credited = vi.fn()
let scope: ReturnType<typeof effectScope>

beforeEach(() => {
  request.mockReset()
  scope = effectScope()
  route.query.order_id = '7'
  vi.useFakeTimers()
})

afterEach(() => {
  scope.stop()
  vi.useRealTimers()
})

describe('thinking coin payment return', () => {
  it('retries transient reads and waits for the stored paid status before crediting once', async () => {
    request
      .mockRejectedValueOnce(new TypeError('network'))
      .mockResolvedValueOnce(Response.json({ ...order, status: 'pending', alipay_state: 'paid' }))
      .mockResolvedValueOnce(Response.json({ ...order, status: 'paid' }))
    scope.run(() => useThinkingCoinReturn(credited))
    const checkout = scope.run(() => useThinkingCoinCheckout(vi.fn()))
    assert.isDefined(checkout)
    expect(checkout.disabled.value).toBe(true)
    await vi.advanceTimersByTimeAsync(2999)
    expect(credited).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(request).toHaveBeenCalledTimes(3)
    expect(credited).toHaveBeenCalledOnce()
    expect(notify.successKey).toHaveBeenCalledExactlyOnceWith('thinkingCoins.personal.toastPaid')
    expect(replace).toHaveBeenCalledExactlyOnceWith({
      query: { tab: 'personal', source: 'wallet' },
      hash: '#plans',
    })
    expect(checkout.disabled.value).toBe(false)
  })

  it.each(['closed', 'cancelled', 'failed'])(
    'stops on terminal %s without alipay_state',
    async (status) => {
      request.mockResolvedValueOnce(Response.json({ ...order, status }))
      scope.run(() => useThinkingCoinReturn(credited))
      await vi.runAllTimersAsync()
      expect(request).toHaveBeenCalledOnce()
      expect(credited).not.toHaveBeenCalled()
      expect(notify.infoKey).not.toHaveBeenCalled()
      if (status === 'failed')
        expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.personal.toastFailed')
      else expect(notify.warningKey).toHaveBeenCalledWith('thinkingCoins.personal.toastClosed')
    }
  )

  it.each(['waiting', 'pending', null])('bounds polling for %s', async (state) => {
    request.mockImplementation(async () =>
      Response.json({ ...order, status: 'pending', alipay_state: state })
    )
    scope.run(() => useThinkingCoinReturn(credited))
    await vi.runAllTimersAsync()
    expect(request).toHaveBeenCalledTimes(5)
    expect(credited).not.toHaveBeenCalled()
    expect(notify.infoKey).toHaveBeenCalledTimes(state === 'pending' ? 1 : 0)
    if (state === null) {
      expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.orders.loadFailed')
      expect(replace).not.toHaveBeenCalled()
    } else {
      expect(replace).toHaveBeenCalledOnce()
    }
  })

  it('does not credit an unrelated paid order', async () => {
    request.mockResolvedValueOnce(
      Response.json({ ...order, status: 'paid', listing_kind: 'subscription_plan' })
    )
    scope.run(() => useThinkingCoinReturn(credited))
    await vi.runAllTimersAsync()
    expect(credited).not.toHaveBeenCalled()
    expect(notify.successKey).not.toHaveBeenCalled()
  })

  it('ignores late responses for a different return and aborts on disposal', async () => {
    let resolveFirst!: (value: Response) => void
    request
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveFirst = resolve
        })
      )
      .mockResolvedValueOnce(Response.json({ ...order, id: 9, status: 'pending' }))
    scope.run(() => useThinkingCoinReturn(credited))
    route.query.order_id = '9'
    await nextTick()
    expect(request.mock.calls[0][1]?.signal?.aborted).toBe(true)
    resolveFirst(Response.json({ ...order, status: 'paid' }))
    await vi.advanceTimersByTimeAsync(100)
    scope.stop()
    await vi.runAllTimersAsync()
    expect(request).toHaveBeenCalledTimes(2)
    expect(replace).not.toHaveBeenCalled()
    expect(credited).not.toHaveBeenCalled()
  })

  it('aborts a stuck request and leaves the return available for retry', async () => {
    request.mockReturnValueOnce(new Promise(() => {}))
    scope.run(() => useThinkingCoinReturn(credited))
    await vi.advanceTimersByTimeAsync(30_000)
    expect(request.mock.calls[0][1]?.signal?.aborted).toBe(true)
    expect(replace).not.toHaveBeenCalled()
    expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.orders.loadFailed')
  })
})

describe('thinking coin cashier lifecycle', () => {
  it('allows coins without the market catalog, locks all buttons and resets on pagehide', async () => {
    const submit = vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => undefined)
    request
      .mockResolvedValueOnce(Response.json({ order_id: 7, amount_minor: 990, coins: 200 }))
      .mockResolvedValueOnce(
        new Response(
          '<form method="post" action="https://openapi.alipay.com/gateway.do"><input name="biz_content" value="data"></form>'
        )
      )
    const first = scope.run(() => useThinkingCoinCheckout(vi.fn()))
    const second = scope.run(() => useThinkingCoinCheckout(vi.fn()))
    assert.isDefined(first)
    assert.isDefined(second)
    await Promise.all([first.pay(plan), second.pay(plan)])
    expect(request).toHaveBeenCalledTimes(2)
    expect(submit).toHaveBeenCalledOnce()
    expect(second.disabled.value).toBe(true)
    window.dispatchEvent(new Event('pagehide'))
    expect(document.querySelector('form')).toBeNull()
    expect(first.paying.value).toBe(false)
    expect(second.disabled.value).toBe(false)
    await vi.runAllTimersAsync()
    expect(notify.errorKey).not.toHaveBeenCalled()
  })

  it('does not launch the cashier after leaving the payment panel', async () => {
    request.mockResolvedValueOnce(Response.json({ order_id: 7, amount_minor: 990, coins: 200 }))
    const checkout = scope.run(() => useThinkingCoinCheckout(vi.fn()))
    assert.isDefined(checkout)
    const result = checkout.pay(plan)
    scope.stop()
    await result
    expect(request).toHaveBeenCalledOnce()
    expect(notify.errorKey).not.toHaveBeenCalled()
  })

  it('releases the checkout lock when submission never leaves the page', async () => {
    vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => undefined)
    request
      .mockResolvedValueOnce(Response.json({ order_id: 7, amount_minor: 990, coins: 200 }))
      .mockResolvedValueOnce(
        new Response(
          '<form method="post" action="https://openapi.alipay.com/gateway.do"><input name="biz_content" value="data"></form>'
        )
      )
    const checkout = scope.run(() => useThinkingCoinCheckout(vi.fn()))
    assert.isDefined(checkout)
    await checkout.pay(plan)
    expect(checkout.disabled.value).toBe(true)
    await vi.runAllTimersAsync()
    expect(checkout.disabled.value).toBe(false)
    expect(document.querySelector('form')).toBeNull()
    expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.personal.payFailed')
  })

  it('refreshes the catalog on a refused order and allows retry', async () => {
    request.mockResolvedValueOnce(
      Response.json({ detail: 'Plan is not available' }, { status: 400 })
    )
    const refresh = vi.fn()
    const checkout = scope.run(() => useThinkingCoinCheckout(refresh))
    assert.isDefined(checkout)
    await checkout.pay(plan)
    expect(refresh).toHaveBeenCalledOnce()
    expect(checkout.disabled.value).toBe(false)
    expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.personal.planUnavailable')
  })
})

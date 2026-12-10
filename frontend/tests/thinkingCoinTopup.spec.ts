import { describe, expect, it } from 'vitest'

import {
  THINKING_COIN_PACK_COINS,
  THINKING_COIN_PACK_PRICE_MINOR,
  THINKING_COIN_PACK_YUAN,
  alipayPaymentToast,
} from '@/composables/auth/thinkingCoinTopup'

describe('thinking coin pack', () => {
  it('quotes 9.9 yuan for 200 coins', () => {
    expect(THINKING_COIN_PACK_YUAN).toBe('9.9')
    expect(THINKING_COIN_PACK_COINS).toBe(200)
    expect(THINKING_COIN_PACK_PRICE_MINOR).toBe(990)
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

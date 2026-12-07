import { describe, expect, it } from 'vitest'

import {
  alipayPaymentToast,
  coinsForYuan,
  parseTopupYuan,
} from '@/composables/auth/thinkingCoinTopup'

describe('thinking coin test top-up', () => {
  it('credits 100 coins per yuan', () => {
    expect(coinsForYuan(1)).toBe(100)
    expect(coinsForYuan(10)).toBe(1000)
  })

  it('accepts whole yuan from 1 to 100', () => {
    expect(parseTopupYuan('1')).toBe(1)
    expect(parseTopupYuan(' 100 ')).toBe(100)
    expect(parseTopupYuan('0')).toBeNull()
    expect(parseTopupYuan('101')).toBeNull()
    expect(parseTopupYuan('1.5')).toBeNull()
    expect(parseTopupYuan('')).toBeNull()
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

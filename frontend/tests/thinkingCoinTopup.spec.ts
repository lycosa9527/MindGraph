import { describe, expect, it } from 'vitest'

import {
  alipayPaymentToast,
  coinsForYuan,
  formatQrCountdown,
  parseTopupYuan,
  thinkingCoinQrImageUrl,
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

  it('formats the two-minute Alipay countdown', () => {
    expect(formatQrCountdown(120)).toBe('2:00')
    expect(formatQrCountdown(90)).toBe('1:30')
    expect(formatQrCountdown(0)).toBe('0:00')
  })

  it('toasts paid, pending, closed, and failed, and stays quiet before a scan', () => {
    expect(alipayPaymentToast('waiting')).toBeNull()
    expect(alipayPaymentToast(null)).toBeNull()
    expect(alipayPaymentToast('paid')?.type).toBe('success')
    expect(alipayPaymentToast('pending')?.type).toBe('info')
    expect(alipayPaymentToast('closed')?.type).toBe('warning')
    expect(alipayPaymentToast('failed')?.type).toBe('error')
  })

  it('builds the in-app QR image from the Alipay code', () => {
    expect(thinkingCoinQrImageUrl('https://qr.alipay.com/bax123')).toBe(
      '/api/qrcode?data=https%3A%2F%2Fqr.alipay.com%2Fbax123&size=220'
    )
  })
})

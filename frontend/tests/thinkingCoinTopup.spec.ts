import { describe, expect, it } from 'vitest'

import {
  coinsForYuan,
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

  it('builds the in-app QR image from the Alipay code', () => {
    expect(thinkingCoinQrImageUrl('https://qr.alipay.com/bax123')).toBe(
      '/api/qrcode?data=https%3A%2F%2Fqr.alipay.com%2Fbax123&size=220'
    )
  })
})

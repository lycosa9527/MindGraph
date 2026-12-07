import { describe, expect, it } from 'vitest'

import {
  formatListingYuan,
  isAlipayReturnQuery,
  parseAlipayReturnOrderId,
  writeAlipayPagePayForm,
} from '@/composables/markets/marketPagePay'

describe('marketPagePay', () => {
  it('formats fen as yuan', () => {
    expect(formatListingYuan(1990)).toBe('¥19.90')
    expect(formatListingYuan(1)).toBe('¥0.01')
  })

  it('reads order_id from Alipay return query', () => {
    expect(parseAlipayReturnOrderId({ order_id: '42' })).toBe(42)
    expect(parseAlipayReturnOrderId({ order_id: ['7'] })).toBe(7)
    expect(parseAlipayReturnOrderId({ order_id: 'nope' })).toBeNull()
    expect(parseAlipayReturnOrderId({})).toBeNull()
  })

  it('detects the return landing query', () => {
    expect(isAlipayReturnQuery({ alipay: 'return' })).toBe(true)
    expect(isAlipayReturnQuery({ order_id: '3' })).toBe(true)
    expect(isAlipayReturnQuery({})).toBe(false)
  })

  it('submits the cashier form in the current page', () => {
    document.body.innerHTML = '<div id="app">stay</div>'
    const submitted: HTMLFormElement[] = []
    const original = HTMLFormElement.prototype.submit
    HTMLFormElement.prototype.submit = function submit(this: HTMLFormElement) {
      submitted.push(this)
    }
    try {
      writeAlipayPagePayForm(
        '<form action="https://openapi.alipay.com/gateway.do" method="POST">' +
          '<input name="sign" value="x">' +
          '<script>document.forms[0].submit()</script></form>'
      )
    } finally {
      HTMLFormElement.prototype.submit = original
    }
    expect(document.getElementById('app')?.textContent).toBe('stay')
    expect(submitted).toHaveLength(1)
    expect(submitted[0].action).toContain('https://openapi.alipay.com/gateway.do')
    expect(submitted[0].querySelector('script')).toBeNull()
  })
})

import { describe, expect, it } from 'vitest'

import { formatOrderPrice, orderStatusKey } from '@/composables/auth/thinkingCoinOrders'
import {
  parseAlipayReturnOrderId,
  writeAlipayPagePayForm,
} from '@/composables/markets/marketPagePay'

describe('marketPagePay', () => {
  it('formats fen as yuan', () => {
    expect(formatOrderPrice(1990, 'CNY')).toBe('¥19.90')
    expect(formatOrderPrice(1, 'CNY')).toBe('¥0.01')
    expect(formatOrderPrice(150, 'USD')).toBe('USD 1.50')
    expect(orderStatusKey('paid')).toBe('thinkingCoins.orders.status.paid')
    expect(orderStatusKey('unknown')).toBeNull()
  })

  it('reads order_id from Alipay return query', () => {
    expect(parseAlipayReturnOrderId({ alipay: 'return', order_id: '42' })).toBe(42)
    expect(parseAlipayReturnOrderId({ alipay: 'return', order_id: ['7'] })).toBe(7)
    expect(parseAlipayReturnOrderId({ order_id: '42' })).toBeNull()
    for (const id of ['nope', '1e3', '0', '-2', '9007199254740992', ['3', '4']]) {
      expect(parseAlipayReturnOrderId({ alipay: 'return', order_id: id })).toBeNull()
    }
    expect(parseAlipayReturnOrderId({})).toBeNull()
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
    expect(new FormData(submitted[0]).get('sign')).toBe('x')
    expect(submitted[0].target).toBe('_self')
    expect(submitted[0].querySelector('script')).toBeNull()
    submitted[0].remove()
  })
})

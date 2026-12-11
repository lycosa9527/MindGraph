import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { installPromiseTryPolyfill } from '@/utils/promiseTryPolyfill'

type PromiseWithTry = PromiseConstructor & {
  try?: <T>(callback: (...args: unknown[]) => T, ...args: unknown[]) => Promise<T>
}

const ctor = Promise as PromiseWithTry
let original: PromiseWithTry['try']

describe('installPromiseTryPolyfill', () => {
  beforeEach(() => {
    original = ctor.try
    Reflect.deleteProperty(Promise, 'try')
  })

  afterEach(() => {
    if (original) {
      Object.defineProperty(Promise, 'try', { value: original, configurable: true, writable: true })
    } else {
      Reflect.deleteProperty(Promise, 'try')
    }
  })

  it('resolves with the callback result and forwards arguments', async () => {
    installPromiseTryPolyfill()
    await expect(ctor.try?.((a, b) => Number(a) + Number(b), 2, 3)).resolves.toBe(5)
  })

  it('turns a synchronous throw into a rejection', async () => {
    installPromiseTryPolyfill()
    const failing = (): never => {
      throw new Error('boom')
    }
    await expect(ctor.try?.(failing)).rejects.toThrow('boom')
  })

  it('keeps a native implementation', () => {
    const native = (): Promise<string> => Promise.resolve('native')
    Object.defineProperty(Promise, 'try', { value: native, configurable: true, writable: true })
    installPromiseTryPolyfill()
    expect(ctor.try).toBe(native)
  })
})

import { createRequire } from 'node:module'
import { rolldown } from 'rolldown'
import { describe, expect, it } from 'vitest'

import { vodSdkConstructor } from '@/composables/admin/uploadVodFile'

const require = createRequire(import.meta.url)

describe('vod-js-sdk-v6 uuid compat', () => {
  it('keeps uuid/v4 callable after the uuid 11 override', () => {
    const uuidv4 = require('uuid/v4') as () => string
    expect(typeof uuidv4).toBe('function')
    expect(uuidv4()).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
    )
  })

  it('loads the Tencent VOD SDK constructor', async () => {
    const loaded = await import('vod-js-sdk-v6')
    const Ctor = vodSdkConstructor(loaded)
    expect(typeof Ctor).toBe('function')
  })

  it('resolves the browser UUID implementation without Node crypto', async () => {
    const bundle = await rolldown({ input: require.resolve('uuid/v4'), platform: 'browser' })
    try {
      const { output } = await bundle.generate({ format: 'es' })
      const entry = output[0]
      expect(entry.imports).toEqual([])
      expect(entry.code).toContain('getRandomValues')
      expect(entry.code).not.toContain('randomFillSync')
    } finally {
      await bundle.close()
    }
  })
})

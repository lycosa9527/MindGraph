import { afterEach, describe, expect, it } from 'vitest'

import {
  MINDGRAPH_HEADLESS_EXPORT_KEY,
  isMindgraphHeadlessExportSession,
  isMindgraphHeadlessExportSurface,
} from '@/utils/headlessExportSession'

describe('headless export session', () => {
  afterEach(() => {
    sessionStorage.clear()
  })

  it('treats /export-render as a headless surface even before the session flag is set', () => {
    expect(isMindgraphHeadlessExportSurface('/export-render')).toBe(true)
    expect(isMindgraphHeadlessExportSurface('/canvas')).toBe(false)
    expect(isMindgraphHeadlessExportSession()).toBe(false)
  })

  it('treats the Playwright session flag as a headless surface on any path', () => {
    sessionStorage.setItem(MINDGRAPH_HEADLESS_EXPORT_KEY, '1')
    expect(isMindgraphHeadlessExportSession()).toBe(true)
    expect(isMindgraphHeadlessExportSurface('/canvas')).toBe(true)
  })
})

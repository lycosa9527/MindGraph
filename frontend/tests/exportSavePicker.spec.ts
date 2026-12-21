import { afterEach, describe, expect, it, vi } from 'vitest'

import { writeAskDownloadLocation } from '@/utils/askDownloadLocationPref'
import {
  beginExportSavePrompt,
  canAskDownloadLocation,
  canvasExportSuggestedFilename,
  clearPendingExportSave,
  takePendingExportSaveHandle,
} from '@/utils/exportSavePicker'

const DESKTOP_UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

describe('exportSavePicker', () => {
  afterEach(() => {
    clearPendingExportSave()
    writeAskDownloadLocation(false)
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('builds a dated filename for each canvas format', () => {
    expect(canvasExportSuggestedFilename('光合作用', 'png').startsWith('光合作用_')).toBe(true)
    expect(canvasExportSuggestedFilename('光合作用', 'png').endsWith('.png')).toBe(true)
    expect(canvasExportSuggestedFilename('a/b', 'worksheet_docx').endsWith('.docx')).toBe(true)
    expect(canvasExportSuggestedFilename('   ', 'pdf_landscape').startsWith('diagram_')).toBe(true)
    expect(canvasExportSuggestedFilename('map', 'pdf_portrait').endsWith('.pdf')).toBe(true)
    expect(canvasExportSuggestedFilename('map', 'docx').endsWith('.docx')).toBe(true)
  })

  it('opens the save picker when the account toggle is on', async () => {
    writeAskDownloadLocation(true)
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 })
    const handle = { name: 'map.png' } as FileSystemFileHandle
    const showSaveFilePicker = vi.fn().mockResolvedValue(handle)
    vi.stubGlobal('navigator', { userAgent: DESKTOP_UA })
    vi.stubGlobal('showSaveFilePicker', showSaveFilePicker)
    window.showSaveFilePicker = showSaveFilePicker

    await expect(beginExportSavePrompt('map.png')).resolves.toBe('proceed')
    expect(showSaveFilePicker).toHaveBeenCalledOnce()
    expect(takePendingExportSaveHandle()).toBe(handle)
  })

  it('stops the export when the save picker is dismissed', async () => {
    writeAskDownloadLocation(true)
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 })
    const showSaveFilePicker = vi
      .fn()
      .mockRejectedValue(new DOMException('cancelled', 'AbortError'))
    vi.stubGlobal('navigator', { userAgent: DESKTOP_UA })
    window.showSaveFilePicker = showSaveFilePicker

    await expect(beginExportSavePrompt('map.png')).resolves.toBe('cancelled')
    expect(takePendingExportSaveHandle()).toBeNull()
  })

  it('skips the save picker when the account toggle is off', async () => {
    writeAskDownloadLocation(false)
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 })
    const showSaveFilePicker = vi.fn()
    vi.stubGlobal('navigator', { userAgent: DESKTOP_UA })
    window.showSaveFilePicker = showSaveFilePicker

    await expect(beginExportSavePrompt('map.png')).resolves.toBe('proceed')
    expect(showSaveFilePicker).not.toHaveBeenCalled()
    expect(takePendingExportSaveHandle()).toBeNull()
  })

  it('does not offer a save location on a phone', async () => {
    writeAskDownloadLocation(true)
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 })
    vi.stubGlobal('navigator', {
      userAgent:
        'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    })
    window.showSaveFilePicker = vi.fn()

    expect(canAskDownloadLocation()).toBe(false)
    await expect(beginExportSavePrompt('map.png')).resolves.toBe('proceed')
    expect(window.showSaveFilePicker).not.toHaveBeenCalled()
  })
})

import { afterEach, describe, expect, it, vi } from 'vitest'

import { notifyCanvasExportDelivered } from '@/utils/notifyCanvasExportDelivered'

const { ElNotification } = vi.hoisted(() => ({
  ElNotification: vi.fn(),
}))

vi.mock('@/composables/core/notifications', () => ({
  getDefaultElNotificationOptions: () => ({
    customClass: 'dark-alert-notification',
    position: 'top-right',
    offset: 16,
    showClose: true,
  }),
  loadElNotification: async () => ElNotification,
}))

vi.mock('@/i18n/bilingualNotifyMessage', () => ({
  bilingualNotifyMessage: (key: string) => key,
}))

const IPHONE_UA =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'

const DESKTOP_UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

describe('notifyCanvasExportDelivered', () => {
  afterEach(() => {
    ElNotification.mockReset()
    vi.unstubAllGlobals()
  })

  it('skips the hint when the user chose a save location', () => {
    notifyCanvasExportDelivered('saved')
    expect(ElNotification).not.toHaveBeenCalled()
  })

  it('skips the hint when the user cancelled', () => {
    notifyCanvasExportDelivered('cancelled')
    expect(ElNotification).not.toHaveBeenCalled()
  })

  it('tells desktop users to open the browser downloads list', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 })
    vi.stubGlobal('navigator', { userAgent: DESKTOP_UA })

    notifyCanvasExportDelivered('downloaded')
    await vi.waitFor(() => {
      expect(ElNotification).toHaveBeenCalledOnce()
    })
    expect(ElNotification.mock.calls[0]?.[0]).toMatchObject({
      message: 'canvas.export.checkBrowserDownloads',
    })
  })

  it('tells phone users to check Files after a download fallback', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 })
    vi.stubGlobal('navigator', { userAgent: IPHONE_UA })

    notifyCanvasExportDelivered('downloaded')
    await vi.waitFor(() => {
      expect(ElNotification).toHaveBeenCalledOnce()
    })
    expect(ElNotification.mock.calls[0]?.[0]).toMatchObject({
      message: 'canvas.export.checkMobileDownloads',
    })
  })

  it('tells phone users where a shared file can be found', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 })
    vi.stubGlobal('navigator', { userAgent: IPHONE_UA })

    notifyCanvasExportDelivered('shared')
    await vi.waitFor(() => {
      expect(ElNotification).toHaveBeenCalledOnce()
    })
    expect(ElNotification.mock.calls[0]?.[0]).toMatchObject({
      message: 'canvas.export.checkShareSheet',
    })
  })
})

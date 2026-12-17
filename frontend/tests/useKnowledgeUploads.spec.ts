import { createApp, effectScope, ref } from 'vue'

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'

import { notify } from '@/composables/core/notifications'
import { useFileCenterMutations } from '@/composables/fileCenter/useFileCenter'
import { useKnowledgeUploads } from '@/composables/fileCenter/useKnowledgeUploads'
import { apiRequestJson, apiUpload } from '@/utils/apiClient'

vi.mock('@/composables/core/notifications', () => ({
  notify: { error: vi.fn(), errorKey: vi.fn(), success: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/i18n/resolveBilingual', () => ({
  resolveBilingual: (key: string) => ({ primary: key, secondary: null }),
}))
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: vi.fn(), apiUpload: vi.fn() }))

function setupUploads() {
  const app = createApp({})
  const queryClient = new QueryClient()
  app.use(VueQueryPlugin, { queryClient })
  const scope = effectScope()
  onTestFinished(() => {
    scope.stop()
    queryClient.clear()
    queryClient.unmount()
  })
  const uploads = app.runWithContext(() =>
    scope.run(() => useKnowledgeUploads(ref(42), ref([]), useFileCenterMutations()))
  )
  if (!uploads) throw new Error('Upload test scope is inactive')
  return uploads
}

const files = [new File(['a'], 'a.pdf'), new File(['b'], 'b.txt')]

describe('personal knowledge uploads', () => {
  beforeEach(() => {
    vi.mocked(apiUpload).mockImplementation(async () => Response.json({ id: 1 }))
    vi.mocked(apiRequestJson).mockResolvedValue({ processed_count: 2 })
  })

  it('processes successes on both sides of an upload error and warns about the partial batch', async () => {
    vi.mocked(apiUpload)
      .mockResolvedValueOnce(Response.json({ id: 2 }))
      .mockRejectedValueOnce(new Error('Upload interrupted'))
    await setupUploads().storeFiles([...files, new File(['c'], 'c.md')])

    expect(apiUpload).toHaveBeenCalledTimes(3)
    expect(apiRequestJson).toHaveBeenCalledExactlyOnceWith(
      '/api/knowledge-space/packages/42/documents/start-processing',
      { method: 'POST' }
    )
    expect(notify.error).toHaveBeenCalledExactlyOnceWith('Upload interrupted')
    expect(notify.warning).toHaveBeenCalledWith(
      'fileCenter.statusPending: 2/3 · settings.knowledge.process.queued: 2'
    )
    expect(notify.success).not.toHaveBeenCalled()
  })

  it('does not start processing when no file was stored', async () => {
    vi.mocked(apiUpload).mockRejectedValueOnce(new Error('Upload interrupted'))
    await setupUploads().storeFiles([files[0], new File([], 'bad.exe')])
    expect(notify.errorKey).toHaveBeenCalledWith('settings.knowledge.unsupportedType')
    expect(apiRequestJson).not.toHaveBeenCalled()
    expect(notify.success).not.toHaveBeenCalled()
  })

  it.each([0, 1])('reports %i queued without asserting failure or full success', async (queued) => {
    vi.mocked(apiRequestJson).mockResolvedValueOnce({ processed_count: queued })
    await setupUploads().storeFiles(files)
    expect(notify.warning).toHaveBeenCalledWith(
      `fileCenter.statusPending: 2/2 · settings.knowledge.process.queued: ${queued}`
    )
    expect(notify.error).not.toHaveBeenCalled()
    expect(notify.success).not.toHaveBeenCalled()
  })

  it('reports the package count even when older files were queued too', async () => {
    vi.mocked(apiRequestJson).mockResolvedValueOnce({ processed_count: 3 })
    await setupUploads().storeFiles(files)
    expect(notify.success).toHaveBeenCalledWith(
      'fileCenter.statusPending: 2/2 · settings.knowledge.process.queued: 3'
    )
  })

  it('leaves start request errors to the mutation', async () => {
    vi.mocked(apiRequestJson).mockRejectedValueOnce(new Error('Queue unavailable'))
    await setupUploads().storeFiles(files)
    expect(notify.error).toHaveBeenCalledExactlyOnceWith('Queue unavailable')
    expect(notify.success).not.toHaveBeenCalled()
  })
})

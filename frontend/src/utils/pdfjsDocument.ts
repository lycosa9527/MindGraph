import { pdfjsFactoryUrls } from '@/utils/pdfjsFactoryUrls'
import { installPromiseTryPolyfill } from '@/utils/promiseTryPolyfill'

type PdfJsApi = Pick<typeof import('pdfjs-dist'), 'getDocument' | 'GlobalWorkerOptions'>
type PdfDocument = Awaited<ReturnType<PdfJsApi['getDocument']>['promise']>

let pdfJsApi: Promise<PdfJsApi> | null = null
let workerConfigured = false

function loadPdfJs(): Promise<PdfJsApi> {
  if (!pdfJsApi) {
    installPromiseTryPolyfill()
    pdfJsApi = import('pdfjs-dist')
  }
  return pdfJsApi
}

function ensurePdfWorker(GlobalWorkerOptions: PdfJsApi['GlobalWorkerOptions']): void {
  if (workerConfigured) return
  const base = import.meta.env.BASE_URL.replace(/\/?$/, '/')
  GlobalWorkerOptions.workerSrc = `${base}pdf.worker.entry.mjs`
  workerConfigured = true
}

export async function openPdfDocument(
  data: Uint8Array,
  options: { disableAutoFetch?: boolean; signal?: AbortSignal } = {}
): Promise<PdfDocument> {
  const { getDocument, GlobalWorkerOptions } = await loadPdfJs()
  ensurePdfWorker(GlobalWorkerOptions)
  const loadingTask = getDocument({
    data: data.slice(),
    disableAutoFetch: options.disableAutoFetch === true,
    ...pdfjsFactoryUrls(import.meta.env.BASE_URL),
  })
  if (options.signal) {
    if (options.signal.aborted) {
      await loadingTask.destroy()
      throw new DOMException('Aborted', 'AbortError')
    }
    options.signal.addEventListener('abort', () => void loadingTask.destroy(), { once: true })
  }
  return loadingTask.promise
}

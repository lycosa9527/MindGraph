import type {
  FragmentLoaderContext,
  HlsConfig,
  Loader,
  LoaderCallbacks,
  LoaderConfiguration,
  LoaderStats,
} from 'hls.js'

/** Asks the app to stream the segment when the signed CDN fetch cannot be used. */
const ORIGIN_STREAM = 'X-MG-Segment-Source'

function stats(now: number): LoaderStats {
  return {
    aborted: false,
    loaded: 0,
    retry: 0,
    total: 0,
    chunkCount: 0,
    bwEstimate: 0,
    loading: { start: now, first: 0, end: 0 },
    parsing: { start: 0, end: 0 },
    buffering: { start: now, first: now, end: now },
  }
}

function httpsUrl(value: unknown): string {
  if (typeof value !== 'string' || !value.startsWith('https://')) return ''
  try {
    const url = new URL(value)
    if (url.username || url.password) return ''
    return url.toString()
  } catch {
    return ''
  }
}

function rangeHeader(context: FragmentLoaderContext): Record<string, string> {
  // hls.js sets rangeEnd to 0 for a whole segment. A real range end is exclusive.
  if (!context.rangeEnd) return {}
  return { Range: `bytes=${context.rangeStart ?? 0}-${context.rangeEnd - 1}` }
}

function noteFirst(report: LoaderStats) {
  if (!report.loading.first)
    report.loading.first = Math.max(performance.now(), report.loading.start)
}

function noteLoaded(report: LoaderStats, bytes: ArrayBuffer) {
  const end = Math.max(performance.now(), report.loading.first || report.loading.start)
  const elapsed = end - (report.loading.first || report.loading.start)
  report.loading.end = end
  report.loaded = bytes.byteLength
  report.total = bytes.byteLength
  report.chunkCount = bytes.byteLength ? 1 : 0
  report.bwEstimate = elapsed > 0 ? (bytes.byteLength * 8000) / elapsed : 0
  report.parsing = { start: end, end }
  report.buffering = { start: end, first: end, end }
}

/** Loads a segment from this server, or from the signed CDN URL the server returns. */
export class CdnSegmentLoader implements Loader<FragmentLoaderContext> {
  context: FragmentLoaderContext | null = null
  stats: LoaderStats
  private controller: AbortController | null = null
  private callbacks: LoaderCallbacks<FragmentLoaderContext> | null = null
  private timer = 0
  private settled = false

  constructor(_config: HlsConfig) {
    this.stats = stats(0)
  }

  destroy() {
    this.abort()
  }

  abort() {
    if (this.settled) return
    this.settled = true
    this.stats.aborted = true
    this.clearTimer()
    this.controller?.abort()
    if (this.callbacks && this.context) this.callbacks.onAbort?.(this.stats, this.context, null)
  }

  load(
    context: FragmentLoaderContext,
    config: LoaderConfiguration,
    callbacks: LoaderCallbacks<FragmentLoaderContext>
  ) {
    this.context = context
    this.callbacks = callbacks
    this.settled = false
    this.stats = stats(performance.now())
    const controller = new AbortController()
    this.controller = controller
    const limit = config.loadPolicy?.maxLoadTimeMs
    if (limit)
      this.timer = window.setTimeout(() => {
        if (this.settled) return
        this.settled = true
        this.stats.aborted = true
        this.clearTimer()
        controller.abort()
        callbacks.onTimeout(this.stats, context, null)
      }, limit)
    void this.fetchSegment(context, callbacks, controller)
  }

  private clearTimer() {
    if (!this.timer) return
    window.clearTimeout(this.timer)
    this.timer = 0
  }

  private async fetchSegment(
    context: FragmentLoaderContext,
    callbacks: LoaderCallbacks<FragmentLoaderContext>,
    controller: AbortController
  ) {
    try {
      const ticket = await fetch(context.url, {
        credentials: 'include',
        headers: { Accept: 'application/json' },
        redirect: 'manual',
        signal: controller.signal,
      })
      if (this.settled) return
      if (!ticket.ok) {
        this.fail(callbacks, { code: ticket.status, text: 'segment' }, context, ticket)
        return
      }
      const type = ticket.headers.get('content-type') || ''
      let bytes: ArrayBuffer
      let url = context.url
      if (type.includes('application/json')) {
        const body = (await ticket.json()) as { url?: unknown }
        url = httpsUrl(body.url)
        if (!url) {
          this.fail(callbacks, { code: 502, text: 'segment' }, context, ticket)
          return
        }
        const loaded = await this.loadSigned(url, context, controller)
        if (this.settled || !loaded) return
        bytes = loaded.bytes
        url = loaded.url
      } else {
        noteFirst(this.stats)
        bytes = await ticket.arrayBuffer()
      }
      if (this.settled) return
      noteLoaded(this.stats, bytes)
      this.succeed(callbacks, { url, data: bytes, code: 200 }, context)
    } catch {
      if (this.settled) return
      this.fail(callbacks, { code: 0, text: 'segment' }, context, null)
    }
  }

  private async loadSigned(
    url: string,
    context: FragmentLoaderContext,
    controller: AbortController
  ): Promise<{ bytes: ArrayBuffer; url: string } | null> {
    try {
      const file = await fetch(url, {
        credentials: 'omit',
        headers: rangeHeader(context),
        signal: controller.signal,
      })
      if (this.settled) return null
      if (!file.ok) throw new Error('cdn')
      noteFirst(this.stats)
      return { bytes: await file.arrayBuffer(), url }
    } catch {
      if (this.settled) return null
      return this.loadOrigin(context, controller)
    }
  }

  private async loadOrigin(
    context: FragmentLoaderContext,
    controller: AbortController
  ): Promise<{ bytes: ArrayBuffer; url: string } | null> {
    const file = await fetch(context.url, {
      credentials: 'include',
      headers: { Accept: 'video/mp2t', [ORIGIN_STREAM]: 'origin' },
      redirect: 'manual',
      signal: controller.signal,
    })
    if (this.settled) return null
    if (!file.ok) {
      this.fail(this.callbacks, { code: file.status, text: 'segment' }, context, file)
      return null
    }
    noteFirst(this.stats)
    return { bytes: await file.arrayBuffer(), url: context.url }
  }

  private succeed(
    callbacks: LoaderCallbacks<FragmentLoaderContext>,
    response: { url: string; data: ArrayBuffer; code: number },
    context: FragmentLoaderContext
  ) {
    if (this.settled) return
    this.settled = true
    this.clearTimer()
    callbacks.onSuccess(response, this.stats, context, null)
  }

  private fail(
    callbacks: LoaderCallbacks<FragmentLoaderContext> | null,
    error: { code: number; text: string },
    context: FragmentLoaderContext,
    details: Response | null
  ) {
    if (this.settled) return
    this.settled = true
    this.clearTimer()
    callbacks?.onError(error, context, details, this.stats)
  }
}

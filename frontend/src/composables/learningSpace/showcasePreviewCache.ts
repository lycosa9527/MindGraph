/**
 * Loads each submission preview once per stage session.
 * A failed load is not kept, so the next request can try again.
 */

export type ShowcasePreview = {
  spec: Record<string, unknown> | null
  diagramType: string
  title: string
}

export function createPreviewCache(
  load: (submissionId: number) => Promise<ShowcasePreview>,
): { get(submissionId: number): Promise<ShowcasePreview> } {
  const settled = new Map<number, ShowcasePreview>()
  const inflight = new Map<number, Promise<ShowcasePreview>>()

  return {
    get(submissionId: number): Promise<ShowcasePreview> {
      const ready = settled.get(submissionId)
      if (ready) return Promise.resolve(ready)
      const pending = inflight.get(submissionId)
      if (pending) return pending
      const job = load(submissionId).then(
        (value) => {
          settled.set(submissionId, value)
          inflight.delete(submissionId)
          return value
        },
        (error: unknown) => {
          inflight.delete(submissionId)
          throw error
        },
      )
      inflight.set(submissionId, job)
      return job
    },
  }
}

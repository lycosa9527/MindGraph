/**
 * Restack once the canvas font is actually available.
 * A full reload already has that font, so the first measure matches the paint.
 * A live session often measures earlier and then keeps those columns.
 */
type Scheduler = () => void

// Each diagram session owns one stable scheduler. A preview must never consume
// the editor's pending font measurement (or vice versa).
const pending = new WeakSet<Scheduler>()
const fresh = new WeakSet<Scheduler>()

export function peekFreshMindMapWrapStamp(schedule: Scheduler): boolean {
  return fresh.has(schedule)
}

export function clearFreshMindMapWrapStamp(schedule: Scheduler): void {
  fresh.delete(schedule)
}

export function scheduleMindMapRelayoutWhenFontsLoad(schedule: Scheduler): void {
  if (typeof document === 'undefined' || document.fonts == null) return
  if (document.fonts.status === 'loaded' || pending.has(schedule)) return
  pending.add(schedule)
  void document.fonts.ready.then(() => {
    pending.delete(schedule)
    fresh.add(schedule)
    schedule()
  })
}

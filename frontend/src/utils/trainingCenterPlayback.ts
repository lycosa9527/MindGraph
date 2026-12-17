import {
  type BeatResult,
  type CenterLesson,
  beatTrainingLesson,
  jumpTrainingLesson,
} from '@/utils/trainingCenterApi'
import { bookmark } from '@/utils/trainingCenterProgress'
import {
  type WatchedRanges,
  addWatchedSpan,
  notePlayback,
  seekWithinWatched,
} from '@/utils/trainingCenterSeek'

export interface CourseMedia {
  dispose: () => void
  on: (event: string, handler: () => void) => void
  currentTime: (seconds?: number) => number
  duration: () => number
  play: () => Promise<void> | void
  pause: () => void
  playbackRate: (rate?: number) => number
}

interface PlaybackEvents {
  position: (currentMs: number, furthestMs: number, ranges?: WatchedRanges) => void
  saved: (result: BeatResult) => void
  failed: (held: boolean) => void
  ended?: () => void
}

type BeatAction = 'watch' | 'seek' | 'release'

export const COURSE_SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]

/** One clock for native HLS, hls.js and Tencent. Idle visits take no lease. */
export function trackLesson(media: CourseMedia, lesson: CenterLesson, events: PlaybackEvents) {
  const session = crypto.randomUUID()
  let furthest = lesson.max_position_ms
  let ranges = lesson.watched_ranges
  let current = 0
  let speed = 1
  let ready = false
  let seeking: 'anchor' | 'replay' | undefined
  let jumping = false
  let generation = 0
  let unappliedAnchor: number | undefined
  let retrySeek: number | undefined
  let playing = false
  let started = false
  let held = false
  let leaving = false
  let disposed = false
  let timer: ReturnType<typeof setInterval> | undefined
  let pending = Promise.resolve()

  function stopTimer(): void {
    clearInterval(timer)
    timer = undefined
  }

  function publish(): void {
    events.position(current, furthest, ranges)
  }

  function mediaMs(): number {
    return Math.round(media.currentTime() * 1000)
  }

  /** Restoration, snap-back and approved jumps are already anchored by the server. */
  function anchor(ms: number): void {
    current = ms
    if (ready && mediaMs() !== ms) {
      seeking = 'anchor'
      media.currentTime(ms / 1000)
    }
    publish()
  }

  function failed(error: unknown): void {
    held = error instanceof Error && error.message === 'session_held'
    if (disposed) return
    if (held) {
      stopTimer()
      media.pause()
    }
    events.failed(held)
  }

  async function sendBeat(
    action: BeatAction,
    position: number,
    ratePercent: number
  ): Promise<BeatResult> {
    // Never turn a failed seek into a watch across a gap. A newer seek or
    // validated map node supersedes the missing anchor.
    if (action === 'seek' || (action === 'watch' && unappliedAnchor != null)) retrySeek = position
    if (retrySeek != null) {
      const result = await beatTrainingLesson(lesson.id, session, retrySeek, 'seek')
      retrySeek = undefined
      unappliedAnchor = undefined
      if (action === 'seek' || (result.snap_to_ms != null && action === 'watch')) return result
      position = result.snap_to_ms ?? position
    }
    // A jump can finish after navigation. Release its actual server anchor.
    return beatTrainingLesson(lesson.id, session, unappliedAnchor ?? position, action, ratePercent)
  }

  function save(action: BeatAction = 'watch', position = current): Promise<void> {
    if (held || disposed || (leaving && action !== 'release')) return pending
    if (action === 'watch' && (!started || jumping || seeking)) return pending
    const version = generation
    const ratePercent = speed * 100
    // Capture each sample at the event, not when the previous request resolves.
    pending = pending.then(async () => {
      if (held || !started) return
      try {
        const result = await sendBeat(action, position, ratePercent)
        if (disposed) return
        events.saved(result)
        if (version !== generation || leaving) return
        if (result.watched_ranges) {
          // The view may already have advanced while this sample was in flight.
          ranges =
            result.snap_to_ms == null
              ? addWatchedSpan(result.watched_ranges, position, current)
              : result.watched_ranges
        }
        if (result.snap_to_ms != null) {
          furthest = result.max_position_ms
          anchor(result.snap_to_ms)
        } else {
          furthest = Math.max(furthest, result.max_position_ms)
          publish()
        }
      } catch (error) {
        failed(error)
      }
    })
    return pending
  }

  function begin(): void {
    if (!ready || !playing || jumping || seeking || timer || leaving || held) return
    started = true
    void save()
    timer = setInterval(() => void save(), 15_000)
  }

  function restore(): void {
    if (ready || leaving) return
    ready = true
    const duration = media.duration()
    // A map click may have won the race with loadedmetadata.
    const target = started
      ? current
      : bookmark(
          lesson,
          Number.isFinite(duration) && duration > 0
            ? Math.round(duration * 1000)
            : lesson.duration_ms
        )
    anchor(target)
    begin()
  }

  function sample(): void {
    if (!ready || !playing || leaving || jumping || seeking || held) return
    const ms = mediaMs()
    if (!Number.isFinite(ms) || ms === current) return
    // In interval mode the continuity window moves with the playhead, never
    // with the highest position (which could be on the far side of a gap).
    const decision = notePlayback(ms, ranges ? current : furthest)
    if (ranges && ms < current) {
      anchor(current)
      return
    }
    if (decision.snapToMs != null) {
      anchor(decision.snapToMs)
      return
    }
    if (ranges) ranges = addWatchedSpan(ranges, current, ms)
    furthest = Math.max(furthest, ms)
    current = ms
    publish()
  }

  function pause(): void {
    if (!playing || leaving) return
    sample()
    playing = false
    stopTimer()
    void save()
  }

  function leave(): Promise<void> {
    if (leaving) return pending
    sample()
    leaving = true
    generation++
    playing = false
    stopTimer()
    media.pause()
    return save('release')
  }

  function startSeek(): void {
    if (seeking === 'replay' && !jumping) return
    if (playing) void save()
    stopTimer()
    generation++
    jumping = false
    seeking = 'replay'
  }

  function seek(ms: number): void {
    if (!ready || held || leaving) return
    const target = seekWithinWatched(ms, furthest, ranges)
    if (target == null || (target === current && !jumping)) return
    sample()
    startSeek()
    // Explicit replays already have a validated destination. Queue the seek
    // now so a release before the native seeked event cannot credit the skip.
    void save('seek', target)
    seeking = undefined
    anchor(target)
    begin()
  }

  function finishSeek(): void {
    if (!ready || leaving || held) return
    const ms = mediaMs()
    // A running media clock may have advanced before seeked is dispatched.
    // Keep the exact anchor and let the next playback sample measure that run.
    const advanced = playing && ms > current && notePlayback(ms, current).snapToMs == null
    if (seeking === 'anchor' && ms !== current && !advanced) {
      anchor(current)
      return
    }
    if (seeking !== 'anchor' && ms !== current) {
      if (seekWithinWatched(ms, furthest, ranges) == null) {
        anchor(ranges ? current : furthest)
        return
      }
      startSeek()
      current = ms
      publish()
    }
    const replay = seeking === 'replay'
    seeking = undefined
    if (replay) void save('seek')
    begin()
  }

  function jumpToNode(nodeId: string, revision: string): Promise<boolean> {
    if (leaving || held) return Promise.resolve(false)
    if (seeking === 'replay') finishSeek()
    sample()
    if (playing) void save()
    stopTimer()
    jumping = true
    const version = ++generation
    const jump = pending.then(async () => {
      if (held || version !== generation) return false
      try {
        const result = await jumpTrainingLesson(lesson.id, session, nodeId, revision)
        if (!result.accepted) return false
        started = true
        retrySeek = undefined
        if (version !== generation) {
          unappliedAnchor = result.resume_ms
          return false
        }
        unappliedAnchor = undefined
        ranges = result.watched_ranges ?? ranges
        furthest = result.max_position_ms
        events.saved(result)
        anchor(result.resume_ms)
        return true
      } catch (error) {
        if (error instanceof Error && error.message === 'session_held') failed(error)
        // A lost response may still have moved the server clock.
        else if (started && version === generation) retrySeek = current
        return false
      } finally {
        if (version === generation) {
          jumping = false
          begin()
        }
      }
    })
    pending = jump.then(() => undefined)
    return jump
  }

  media.on('loadedmetadata', restore)
  media.on('canplay', restore)
  media.on('seeking', () => {
    if (!ready || leaving || held) return
    const ms = mediaMs()
    if (seeking === 'anchor') {
      if (ms !== current) anchor(current)
      return
    }
    startSeek()
    // Don't wait for an unwatched HLS segment to load before correcting a native scrub.
    if (seekWithinWatched(ms, furthest, ranges) == null && ms !== current) {
      current = ranges ? current : furthest
      media.currentTime(current / 1000)
      publish()
    }
  })
  media.on('seeked', finishSeek)
  media.on('playing', () => {
    if (disposed) return
    if (leaving || held || document.hidden) {
      media.pause()
      return
    }
    playing = true
    restore()
    begin()
  })
  media.on('pause', pause)
  media.on('ended', () => {
    if (leaving || held || disposed) return
    // Native playback can fire pause first. Flush once, but only ended opens the quiz.
    pause()
    events.ended?.()
  })
  media.on('timeupdate', sample)
  media.on('ratechange', () => {
    if (disposed || leaving) return
    const next = media.playbackRate()
    if (next === speed) return
    if (!ranges || !COURSE_SPEEDS.includes(next)) {
      media.playbackRate(speed)
      return
    }
    // Close the previous run at its own speed, including when its request is queued.
    if (playing) {
      sample()
      void save()
    }
    speed = next
  })

  return {
    jumpToNode,
    seek,
    leave,
    retrySave: () => save(),
    hide() {
      if (!disposed) media.pause()
      pause()
    },
    dispose() {
      if (disposed) return
      void leave()
      disposed = true
      media.dispose()
    },
  }
}

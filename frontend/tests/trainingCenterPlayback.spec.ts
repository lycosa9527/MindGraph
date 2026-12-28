import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { BeatResult, CenterLesson } from '@/utils/trainingCenterApi'
import { type CourseMedia, trackLesson } from '@/utils/trainingCenterPlayback'
import type { WatchedRanges } from '@/utils/trainingCenterSeek'

const post = vi.hoisted(() => vi.fn<(path: string, options: RequestInit) => Promise<BeatResult>>())
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: post }))

function result(resume: number, ranges: WatchedRanges = []): BeatResult {
  return {
    accepted: true,
    snap_to_ms: null,
    resume_ms: resume,
    max_position_ms: Math.max(resume, ranges[ranges.length - 1]?.[1] ?? 0),
    watched_ranges: ranges,
    first_gap_ms: ranges[0]?.[0] === 0 ? ranges[0][1] : 0,
    credited_ms: ranges.reduce((sum, [start, end]) => sum + end - start, 0),
    required_ms: 100_000,
    complete: false,
    last_activity_at: null,
  }
}

function player(progress = result(0)) {
  const lesson: CenterLesson = {
    ...progress,
    id: 'section/1',
    title: 'Section',
    status: 'published',
    duration_ms: 100_000,
    playback: 'file',
    sort_order: 1,
    has_video: true,
    chapters: [],
  }
  let time = 0
  let speed = 1
  const handlers = new Map<string, () => void>()
  const media: CourseMedia = {
    on: (name, handler) => handlers.set(name, handler),
    duration: () => 100,
    currentTime(seconds?: number) {
      if (seconds != null) time = seconds
      return time
    },
    playbackRate(rate) {
      if (rate != null) speed = rate
      return speed
    },
    play: vi.fn(),
    pause: vi.fn(),
    dispose: vi.fn(),
  }
  const events = { position: vi.fn(), saved: vi.fn(), failed: vi.fn() }
  const playback = trackLesson(media, lesson, events)
  const fire = (event: string, seconds?: number) => {
    if (seconds != null) time = seconds
    handlers.get(event)?.()
  }
  return { playback, fire, events, media }
}

function requests() {
  return post.mock.calls.map(([path, options]) => ({
    path,
    body: JSON.parse(String(options.body)),
  }))
}

function holdNextRequest() {
  let finish: (response: BeatResult) => void
  post.mockReturnValueOnce(
    new Promise<BeatResult>((resolve) => {
      finish = resolve
    })
  )
  return (response: BeatResult) => finish(response)
}

beforeEach(() => {
  vi.useFakeTimers()
  post.mockReset().mockResolvedValue(result(0))
})
afterEach(() => vi.useRealTimers())

describe('training center coverage playback', () => {
  it('saves each run at its own rate and restores the last allowed speed', async () => {
    const { playback, fire, media } = player()
    fire('playing')
    fire('timeupdate', 1)
    media.playbackRate(1.5)
    fire('ratechange')
    fire('timeupdate', 2.5)
    media.playbackRate(4)
    fire('ratechange')
    expect(media.playbackRate()).toBe(1.5)
    await playback.leave()
    expect(requests().map(({ body }) => [body.position_ms, body.rate_percent ?? 100])).toEqual([
      [0, 100],
      [1000, 100],
      [2500, 150],
    ])
  })

  it('authorizes a node before metadata, then releases the same lease without recording a watch', async () => {
    const { playback, media, events, fire } = player()
    post.mockResolvedValueOnce(result(80_000))
    expect(await playback.jumpToNode('cue-8', 'rev')).toBe(true)
    expect(post.mock.calls[0][1].method).toBe('POST')
    expect(requests()[0]).toEqual({
      path: '/api/certification/courses/lessons/section%2F1/map-jump',
      body: { session_id: expect.any(String), node_id: 'cue-8', revision: 'rev' },
    })
    fire('loadedmetadata')
    fire('seeking')
    fire('seeked')
    expect(media.currentTime()).toBe(80)
    expect(events.position).toHaveBeenLastCalledWith(80_000, 80_000, [])
    playback.seek(40_000)
    expect(media.currentTime()).toBe(80)
    await playback.leave()
    expect(requests()[1].body).toEqual({
      session_id: requests()[0].body.session_id,
      position_ms: 80_000,
      seek: false,
      release: true,
    })
  })

  it('flushes the old run before a map jump, freezes pending beats, and only extends the new run', async () => {
    const { playback, media, events, fire } = player()
    const finishFirst = holdNextRequest()
    fire('playing')
    fire('timeupdate', 1)
    const jumped = playback.jumpToNode('late', 'r1')
    await vi.advanceTimersByTimeAsync(20_000)
    expect(post).toHaveBeenCalledTimes(1)
    const jumpedResult = result(90_000, [[0, 1_000]])
    post.mockResolvedValueOnce(result(1_000, [[0, 1_000]])).mockResolvedValue(jumpedResult)
    finishFirst(result(0))
    expect(await jumped).toBe(true)
    expect(requests().map(({ body }) => body.position_ms ?? body.node_id)).toEqual([
      0,
      1_000,
      'late',
    ])
    expect(new Set(requests().map(({ body }) => body.session_id)).size).toBe(1)
    expect(media.currentTime()).toBe(90)
    fire('seeking')
    fire('timeupdate', 90)
    fire('seeked', 90.005)
    fire('timeupdate', 91)
    await vi.advanceTimersByTimeAsync(0)
    expect(events.position).toHaveBeenLastCalledWith(91_000, 91_000, [
      [0, 1_000],
      [90_000, 91_000],
    ])
    fire('pause')
    await playback.leave()
    expect(requests().some(({ body }) => body.seek)).toBe(false)
    expect(
      requests()
        .map(({ body }) => body.position_ms)
        .slice(-2)
    ).toEqual([91_000, 91_000])
  })

  it('blocks gap scrubs after refresh, permits native replay and seeks to the first gap on pause', async () => {
    const progress = result(95_000, [
      [0, 5_000],
      [90_000, 95_000],
    ])
    const { playback, fire, media } = player(progress)
    post.mockResolvedValue(progress)
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    fire('seeking', 60)
    expect(media.currentTime()).toBe(95)
    fire('seeked')
    fire('seeking', 92)
    fire('seeked')
    fire('pause')
    playback.seek(50_000)
    expect(media.currentTime()).toBe(92)
    playback.seek(5_000)
    expect(media.currentTime()).toBe(5)
    fire('seeked')
    await playback.leave()
    const beats = requests().map(({ body }) => body)
    expect(beats.some((b) => b.position_ms === 60_000 || b.position_ms === 50_000)).toBe(false)
    expect(beats.filter((b) => b.seek).map((b) => b.position_ms)).toEqual(
      expect.arrayContaining([92_000, 5_000])
    )
  })

  it('does not credit large timeupdate jumps below a later bookmark or movement while idle', async () => {
    const progress = result(1_000, [
      [0, 1_000],
      [90_000, 95_000],
    ])
    const { playback, fire, media, events } = player(progress)
    fire('loadedmetadata')
    fire('seeked')
    fire('timeupdate', 2)
    expect(events.position).toHaveBeenLastCalledWith(1_000, 95_000, progress.watched_ranges)
    fire('playing', 1)
    fire('timeupdate', 8)
    expect(media.currentTime()).toBe(1)
    fire('seeked')
    fire('timeupdate', 2)
    expect(events.position).toHaveBeenLastCalledWith(2_000, 95_000, [
      [0, 2_000],
      [90_000, 95_000],
    ])
    await playback.leave()
    expect(requests().some(({ body }) => body.position_ms === 8_000)).toBe(false)
  })

  it('honors a new node after ending and returns to zero as a replay even before seeked', async () => {
    const { playback, fire, media } = player(result(99_000, [[90_000, 99_000]]))
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    fire('ended', 100)
    post.mockResolvedValue(result(70_000, [[90_000, 100_000]]))
    expect(await playback.jumpToNode('late', 'rev')).toBe(true)
    expect(media.currentTime()).toBe(70)
    fire('seeked')
    playback.seek(0)
    expect(media.currentTime()).toBe(0)
    await playback.leave()
    expect(
      requests()
        .slice(-2)
        .map(({ body }) => [body.position_ms, body.seek, body.release])
    ).toEqual([
      [0, true, false],
      [0, false, true],
    ])
  })

  it('does not let a superseded server reply seek the media or overwrite a newer node', async () => {
    const { playback, fire, media, events } = player()
    fire('loadedmetadata')
    const resolveFirst = holdNextRequest()
    const first = playback.jumpToNode('one', 'rev')
    await vi.advanceTimersByTimeAsync(0)
    const second = playback.jumpToNode('two', 'rev')
    post.mockResolvedValueOnce(result(70_000))
    resolveFirst(result(80_000))
    expect(await first).toBe(false)
    expect(await second).toBe(true)
    expect(media.currentTime()).toBe(70)
    expect(events.saved).toHaveBeenCalledTimes(1)
    expect(events.position.mock.calls.some(([ms]) => ms === 80_000)).toBe(false)
    await playback.leave()
  })

  it('allows a watched replay to supersede a pending map request', async () => {
    const progress = result(0, [[0, 5_000]])
    const { playback, media, fire } = player(progress)
    fire('loadedmetadata')
    const resolveJump = holdNextRequest()
    const jump = playback.jumpToNode('slow', 'rev')
    await vi.advanceTimersByTimeAsync(0)
    playback.seek(3_000)
    fire('seeked')
    resolveJump(result(80_000))
    expect(await jump).toBe(false)
    await playback.leave()
    expect(media.currentTime()).toBe(3)
    expect(requests()[1].body).toMatchObject({ position_ms: 3_000, seek: true })
    expect(requests()[2].body).toMatchObject({ position_ms: 3_000, release: true })
  })

  it('retries a failed replay anchor before allowing watch credit or release', async () => {
    const progress = result(0, [[90_000, 95_000]])
    const { playback, events, fire } = player(progress)
    post.mockResolvedValue(progress)
    fire('playing')
    fire('pause')
    await vi.advanceTimersByTimeAsync(0)
    post.mockRejectedValueOnce(new Error('offline'))
    playback.seek(90_000)
    fire('seeked')
    await vi.advanceTimersByTimeAsync(0)
    expect(events.failed).toHaveBeenCalledWith(false)
    await playback.leave()
    const replay = requests().filter(({ body }) => body.position_ms === 90_000)
    expect(replay.map(({ body }) => [body.seek, body.release])).toEqual([
      [true, false],
      [true, false],
      [false, true],
    ])
  })

  it('reanchors after a lost map response before resuming heartbeats', async () => {
    const progress = result(5_000, [[0, 5_000]])
    const { playback, media, fire } = player(progress)
    post.mockResolvedValue(progress)
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    await vi.advanceTimersByTimeAsync(0)
    post.mockResolvedValueOnce(progress).mockRejectedValueOnce(new Error('timeout'))
    expect(await playback.jumpToNode('late', 'rev')).toBe(false)
    expect(media.currentTime()).toBe(5)
    await playback.leave()
    const afterJump = requests().slice(3)
    expect(afterJump[0].body).toMatchObject({ position_ms: 5_000, seek: true })
    expect(afterJump[1].body).toMatchObject({ position_ms: 5_000, seek: false })
  })

  it('ignores a late snap for the old playhead after a replay', async () => {
    const progress = result(0, [[0, 5_000]])
    const { playback, media, fire } = player(progress)
    const finishFirst = holdNextRequest()
    fire('playing')
    playback.seek(4_000)
    fire('seeked')
    finishFirst({ ...progress, snap_to_ms: 0 })
    await vi.advanceTimersByTimeAsync(0)
    expect(media.currentTime()).toBe(4)
    await playback.leave()
  })

  it('releases an in-flight jump at its server anchor after disposal, without seeking', async () => {
    const { playback, fire, media, events } = player()
    fire('loadedmetadata')
    const resolveJump = holdNextRequest()
    const jump = playback.jumpToNode('one', 'rev')
    await vi.advanceTimersByTimeAsync(0)
    playback.dispose()
    resolveJump(result(70_000))
    expect(await jump).toBe(false)
    await playback.leave()
    expect(events.saved).not.toHaveBeenCalled()
    expect(media.currentTime()).toBe(0)
    expect(requests()[1].body).toMatchObject({ position_ms: 70_000, release: true })
  })

  it('rejects a stale revision without a lease and stops on a held session', async () => {
    const { playback, media, events, fire } = player()
    fire('loadedmetadata')
    post.mockRejectedValueOnce(new Error('stale_revision'))
    expect(await playback.jumpToNode('cue', 'old')).toBe(false)
    expect(media.currentTime()).toBe(0)
    expect(events.failed).not.toHaveBeenCalled()
    post.mockRejectedValueOnce(new Error('session_held'))
    expect(await playback.jumpToNode('cue', 'rev')).toBe(false)
    expect(events.failed).toHaveBeenCalledWith(true)
    expect(media.pause).toHaveBeenCalled()
    await playback.leave()
    expect(post).toHaveBeenCalledTimes(2)
  })
})

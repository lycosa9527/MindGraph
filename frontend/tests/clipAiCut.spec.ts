import { describe, expect, it, vi } from 'vitest'

import { apiRequest } from '@/utils/apiClient'
import { activityRanges, suggestCuts } from '@/utils/clipAiCut'
import { useClipEditor } from '@/utils/clipEditor'
import { scanClipSpeech } from '@/utils/clipTeachingApi'
import { clipSequence } from '@/utils/clipTeachingTimeline'

vi.mock('@/utils/apiClient', () => ({ apiRequest: vi.fn() }))

const full = { id: 'one', title: 'Class', start_ms: 0, end_ms: null }
const scan = { source_version: 2, has_speech: true, gaps: [{ start_ms: 10000, end_ms: 30000 }] }

describe('AI Cut', () => {
  it('reads split progress frames and rejects a truncated stream', async () => {
    const response = (parts: string[]) =>
      new Response(
        new ReadableStream({
          start(controller) {
            for (const text of parts) controller.enqueue(new TextEncoder().encode(text))
            controller.close()
          },
        })
      )
    vi.mocked(apiRequest)
      .mockResolvedValueOnce(response(['{"scan', 'ned_ms":14000}\n' + JSON.stringify(scan) + '\n']))
      .mockResolvedValueOnce(response(['{"scanned_ms":14000}\n']))
    const progress = vi.fn()
    const signal = new AbortController().signal
    await expect(scanClipSpeech('lesson', 2, signal, progress)).resolves.toEqual(scan)
    expect(progress).toHaveBeenCalledWith(14000)
    await expect(scanClipSpeech('lesson', 2, signal, progress)).rejects.toThrow('scan_failed')
  })

  it('treats replays separately and bridges contiguous splits before thresholding', () => {
    const editor = useClipEditor(() => 'split')
    const slices = [
      { ...full, end_ms: 20000 },
      { ...full, id: 'two', start_ms: 20000 },
      { ...full, id: 'repeat' },
    ]
    editor.reset('Class', slices, 40000)
    const cuts = suggestCuts(clipSequence(slices, 40000), scan, 15000)
    expect(cuts).toEqual([
      { start: 10750, end: 29250 },
      { start: 50750, end: 69250 },
    ])
    expect(editor.removeGaps(cuts)).toBe(true)
    expect(editor.slices.value).toEqual([
      { ...slices[0], end_ms: 10750 },
      { ...slices[1], start_ms: 29250 },
      { ...slices[2], end_ms: 10750 },
      { ...slices[2], id: 'split', split_from: 'repeat', start_ms: 29250 },
    ])
    editor.travel('undo')
    expect(editor.slices.value).toEqual(slices)
    editor.travel('redo')
    expect(editor.slices.value[3].id).toBe('split')
  })

  it('aligns acoustic activity with trims and replays and keeps merged uncertain gaps opt-in', () => {
    const spans = clipSequence(
      [
        { ...full, start_ms: 10000, end_ms: 20000 },
        { ...full, id: 'b', start_ms: 40000, end_ms: 60000 },
        { ...full, id: 'c', start_ms: 10000, end_ms: 20000 },
      ],
      60000
    )
    const result = {
      ...scan,
      gaps: [...scan.gaps, { start_ms: 40000, end_ms: 50000, review: true }],
      activity: [
        { start_ms: 0, end_ms: 50000, kind: 'pause' as const },
        { start_ms: 50000, end_ms: 60000, kind: 'mixed' as const },
      ],
    }
    const cuts = suggestCuts(spans, result, 15000)
    expect(cuts).toEqual([{ start: 0, end: 19250, review: true }])
    expect(activityRanges(spans, result, cuts)).toEqual([
      { start: 0, end: 20000, kind: 'pause' },
      { start: 20000, end: 30000, kind: 'mixed' },
      { start: 30000, end: 40000, kind: 'pause' },
      { start: 0, end: 19250, kind: 'review', review: true },
    ])
  })

  it('retains saved ancestry for a previously split draft and never cuts all footage', () => {
    let id = 0
    const editor = useClipEditor(() => String(++id))
    editor.reset('Class', [full], 40000)
    editor.sourceMs.value = 5000
    editor.split()
    expect(editor.removeGaps([{ start: 0, end: 40000 }])).toBe(false)
    expect(
      editor.removeGaps([
        { start: 10000, end: 20000 },
        { start: 15000, end: 26000 },
      ])
    ).toBe(false)
    expect(
      editor.removeGaps([
        { start: 10000, end: 20000 },
        { start: 25000, end: 30000 },
      ])
    ).toBe(true)
    expect(editor.slices.value.map((part) => part.split_from)).toEqual([
      undefined,
      'one',
      'one',
      'one',
    ])
    expect(editor.slices.value[3].end_ms).toBeNull()
  })

  it('does not create an unsaveable edit when a batch exceeds the slice limit', () => {
    const editor = useClipEditor()
    editor.reset('Class', [full], 10000000)
    const cuts = Array.from({ length: 500 }, (_, i) => ({
      start: i * 10000 + 500,
      end: i * 10000 + 8000,
    }))
    expect(editor.removeGaps(cuts)).toBe(false)
    expect(editor.canUndo.value).toBe(false)
  })
})

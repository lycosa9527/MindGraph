import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  applyRemoteSeminarHighlight,
  seminarHighlights,
} from '@/composables/mindmate/mindmateSeminarChrome'
import { loadSeminarHighlights } from '@/composables/mindmate/seminarHighlightStore'
import { apiRequestJson } from '@/utils/apiClient'
import {
  MAX_SEMINAR_HIGHLIGHT_TEXT,
  extendsCutHighlight,
  formatSeminarHighlightQuote,
  highlightDedupeKey,
  mapSeminarHighlight,
  resolveSeminarHighlightBodyText,
} from '@/utils/mindmateSeminarHighlights'

vi.mock('@/utils/apiClient', () => ({
  apiRequestJson: vi.fn(),
}))

const own = {
  id: 'hl-own',
  text: 'Keep this',
  authorName: 'MindMate',
  messageId: 18,
  createdAt: '2026-11-11T13:34:00+00:00',
  createdByUserId: 4,
  createdByName: 'Ada',
  messageAt: '2026-11-11T13:30:00+00:00',
}

const other = {
  id: 'hl-other',
  text: 'A second pin',
  authorName: '吴',
  messageId: 19,
  createdAt: '2026-11-11T13:40:00+00:00',
  createdByUserId: 9,
  createdByName: '吴',
  messageAt: '2026-11-11T13:31:00+00:00',
}

describe('MAX_SEMINAR_HIGHLIGHT_TEXT', () => {
  it('keeps a quoted reply well above a single sentence', () => {
    expect(MAX_SEMINAR_HIGHLIGHT_TEXT).toBe(400_000)
  })
})

describe('extendsCutHighlight', () => {
  it('continues a reply that stopped on an old cap', () => {
    const stored = '甲'.repeat(65536)
    expect(extendsCutHighlight(stored, `${stored}后文`)).toBe(true)
  })

  it('leaves a short excerpt in place', () => {
    expect(extendsCutHighlight('只要这一段', '只要这一段以及后面的全文')).toBe(false)
  })
})

describe('resolveSeminarHighlightBodyText', () => {
  it('uses the live bubble when the pin was cut at the old length cap', () => {
    const live = `${'甲'.repeat(16000)}后文`
    const pinned = live.slice(0, 16000)
    expect(resolveSeminarHighlightBodyText(pinned, live)).toBe(live)
  })

  it('uses the live bubble when the pin was cut at the 65536 cap', () => {
    const live = `${'甲'.repeat(65536)}后文`
    const pinned = live.slice(0, 65536)
    expect(resolveSeminarHighlightBodyText(pinned, live)).toBe(live)
  })

  it('keeps a selected opening excerpt', () => {
    const live = '给出三组数据：(3, 4, 5), (5, 12, 13), (6, 8, 10)。'
    expect(resolveSeminarHighlightBodyText(live.slice(0, 18), live)).toBe(live.slice(0, 18))
  })

  it('keeps a selected excerpt that is not a prefix', () => {
    const live = '前言。给出三组数据：(3, 4, 5), (5, 12, 13)。'
    expect(resolveSeminarHighlightBodyText('给出三组数据：(3, 4, 5)', live)).toBe(
      '给出三组数据：(3, 4, 5)'
    )
  })
})

describe('mapSeminarHighlight', () => {
  it('keeps the creator so the drawer can show everyone, not only me', () => {
    expect(
      mapSeminarHighlight({
        id: 'hl-1',
        text: 'Keep this',
        author_name: 'MindMate',
        message_id: 18,
        created_at: '2026-11-11T13:34:00+00:00',
        created_by_user_id: 9,
        created_by_name: '吴',
        message_at: '2026-11-11T13:30:00+00:00',
        topic: '导入环节',
      })
    ).toMatchObject({
      createdByUserId: 9,
      createdByName: '吴',
      authorName: 'MindMate',
      topic: '导入环节',
    })
  })
})

describe('highlightDedupeKey', () => {
  it('matches a pin by message and text', () => {
    expect(highlightDedupeKey(own)).toBe('18|Keep this')
  })
})

const CACHE_KEY = 'mindmate.seminar.highlights.sess-1'

describe('loadSeminarHighlights', () => {
  beforeEach(() => {
    seminarHighlights.value = []
    localStorage.removeItem(CACHE_KEY)
    vi.mocked(apiRequestJson).mockReset()
  })

  it('shows the server list and uploads a leftover cache pin once', async () => {
    localStorage.setItem(CACHE_KEY, JSON.stringify([own]))
    vi.mocked(apiRequestJson)
      .mockResolvedValueOnce({
        items: [
          {
            id: other.id,
            text: other.text,
            author_name: other.authorName,
            message_id: other.messageId,
            created_at: other.createdAt,
            created_by_user_id: other.createdByUserId,
            created_by_name: other.createdByName,
            message_at: other.messageAt,
          },
        ],
      })
      .mockResolvedValueOnce({
        id: 'hl-saved',
        text: own.text,
        author_name: own.authorName,
        message_id: own.messageId,
        created_at: own.createdAt,
        created_by_user_id: own.createdByUserId,
        created_by_name: own.createdByName,
        message_at: own.messageAt,
      })
    await loadSeminarHighlights('sess-1')
    expect(seminarHighlights.value.map((item) => item.id)).toEqual(['hl-saved', 'hl-other'])
    expect(localStorage.getItem(CACHE_KEY)).toBeNull()
    expect(vi.mocked(apiRequestJson)).toHaveBeenCalledTimes(2)
  })

  it('keeps the last server list when the load fails', async () => {
    seminarHighlights.value = [other]
    localStorage.setItem(CACHE_KEY, JSON.stringify([own]))
    vi.mocked(apiRequestJson).mockRejectedValue(new Error('offline'))
    await loadSeminarHighlights('sess-1')
    expect(seminarHighlights.value).toEqual([other])
    expect(localStorage.getItem(CACHE_KEY)).toContain('Keep this')
  })

  it('drops a leftover the server already stored', async () => {
    localStorage.setItem(CACHE_KEY, JSON.stringify([own]))
    vi.mocked(apiRequestJson).mockResolvedValueOnce({
      items: [
        {
          id: own.id,
          text: own.text,
          author_name: own.authorName,
          message_id: own.messageId,
          created_at: own.createdAt,
          created_by_user_id: own.createdByUserId,
          created_by_name: own.createdByName,
          message_at: own.messageAt,
        },
      ],
    })
    await loadSeminarHighlights('sess-1')
    expect(seminarHighlights.value.map((item) => item.id)).toEqual([own.id])
    expect(localStorage.getItem(CACHE_KEY)).toBeNull()
    expect(vi.mocked(apiRequestJson)).toHaveBeenCalledTimes(1)
  })

  it('keeps several excerpts from the same message', async () => {
    const texts = ['先改导入', '板书要留白', '例题留时间']
    vi.mocked(apiRequestJson).mockResolvedValueOnce({
      items: texts.map((text, index) => ({
        id: `hl-${index}`,
        text,
        author_name: own.authorName,
        topic: '导入环节',
        message_id: own.messageId,
        created_at: own.createdAt,
        created_by_user_id: own.createdByUserId,
        created_by_name: own.createdByName,
        message_at: own.messageAt,
      })),
    })
    await loadSeminarHighlights('sess-1')
    expect(seminarHighlights.value.map((item) => item.text)).toEqual(texts)
    expect(seminarHighlights.value.every((item) => item.messageId === own.messageId)).toBe(true)
  })
})

describe('formatSeminarHighlightQuote', () => {
  it('stores speaker and topic with the excerpt', () => {
    expect(
      formatSeminarHighlightQuote({
        authorName: '王雅萱',
        topic: '导入环节',
        text: '先改导入',
      })
    ).toBe('王雅萱 · 导入环节：先改导入')
  })
})

describe('applyRemoteSeminarHighlight', () => {
  beforeEach(() => {
    seminarHighlights.value = []
  })

  it('adds a pin from another participant', () => {
    applyRemoteSeminarHighlight('set', other)
    expect(seminarHighlights.value).toEqual([other])
  })

  it('removes a cancelled pin by id', () => {
    seminarHighlights.value = [own, other]
    applyRemoteSeminarHighlight('cancel', other)
    expect(seminarHighlights.value).toEqual([own])
  })
})

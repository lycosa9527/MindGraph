import { describe, expect, it } from 'vitest'

import {
  SEMINAR_LIBRARY_KINDS,
  matchesSeminarKind,
  seminarIconClass,
  seminarIsCrossSchool,
  seminarIsLive,
  seminarMemberNames,
  seminarModeLabelKey,
} from '@/composables/sidebar/librarySeminarPresentation'
import { membersFromTranscript } from '@/composables/sidebar/librarySeminars'
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'

const liveSchool: LibrarySeminarRow = {
  session_id: 's1',
  title: '校内',
  live: true,
  visibility: 'organization',
  ended_at: null,
}

const liveCross: LibrarySeminarRow = {
  session_id: 's2',
  title: '跨校',
  live: true,
  visibility: 'network',
  ended_at: null,
}

const ended: LibrarySeminarRow = {
  session_id: 's3',
  title: '结束',
  live: false,
  visibility: 'organization',
  ended_at: '2026-12-18T12:00:00Z',
  members: [
    { user_id: 1, name: '王雅萱' },
    { user_id: 2, name: '李老师' },
  ],
}

describe('SEMINAR_LIBRARY_KINDS', () => {
  it('puts all immediately before live and ended', () => {
    expect(SEMINAR_LIBRARY_KINDS).toEqual(['all', 'live', 'ended'])
  })
})

describe('seminar cards', () => {
  it('treats a room without an end time as live', () => {
    expect(seminarIsLive(liveSchool)).toBe(true)
    expect(seminarIsLive(ended)).toBe(false)
  })

  it('marks network rooms as cross-school', () => {
    expect(seminarIsCrossSchool(liveSchool)).toBe(false)
    expect(seminarIsCrossSchool(liveCross)).toBe(true)
  })

  it('uses purple, teal, and black icons', () => {
    expect(seminarIconClass(liveSchool)).toBe('is-seminar-org')
    expect(seminarIconClass(liveCross)).toBe('is-seminar-cross')
    expect(seminarIconClass(ended)).toBe('is-seminar-ended')
  })

  it('labels the mode as school or cross-school', () => {
    expect(seminarModeLabelKey(liveSchool)).toBe('sidebar.mindmateSeminarHistory.visibilityOrg')
    expect(seminarModeLabelKey(liveCross)).toBe('sidebar.mindmateSeminarHistory.visibilityNetwork')
    expect(seminarModeLabelKey(ended)).toBe('sidebar.mindmateSeminarHistory.visibilityOrg')
  })

  it('filters live and ended rooms', () => {
    expect(matchesSeminarKind(liveSchool, 'live')).toBe(true)
    expect(matchesSeminarKind(ended, 'live')).toBe(false)
    expect(matchesSeminarKind(ended, 'ended')).toBe(true)
  })

  it('joins member names for the card', () => {
    expect(seminarMemberNames(ended, 'zh')).toBe('王雅萱、李老师')
    expect(seminarMemberNames(ended, 'en')).toBe('王雅萱, 李老师')
  })

  it('builds a roster from transcript speakers', () => {
    expect(
      membersFromTranscript(2, [
        { role: 'assistant', username: 'MindMate' },
        { role: 'user', sender_user_id: 1, username: '王雅萱' },
        { role: 'user', sender_user_id: 2, username: '李老师' },
        { role: 'user', sender_user_id: 1, username: '王雅萱' },
      ]).map((member) => member.name)
    ).toEqual(['李老师', '王雅萱'])
  })
})

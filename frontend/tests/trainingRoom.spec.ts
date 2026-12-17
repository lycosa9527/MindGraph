import { beforeEach, describe, expect, it } from 'vitest'

import {
  applyRoomSnapshot,
  dismissDanmu,
  flyingDanmu,
  ingestLive,
  openRoomSession,
  parseRoomEvent,
  parseRoomMessage,
  resetTrainingRoom,
  roomHands,
  roomMessages,
  takeDanmuLane,
} from '@/composables/training/trainingRoom'

function message(id: number, kind: 'hand' | 'question' | 'danmu' | 'comment', text = '') {
  return {
    id,
    kind,
    user_id: 4,
    name: '林晓',
    text,
    at: 1,
  }
}

describe('class room', () => {
  beforeEach(() => {
    resetTrainingRoom()
  })

  it('puts the next danmu on the lane that is free first', () => {
    const ready = [0, 0, 0]
    expect(takeDanmuLane(ready, 1000, 4000)).toBe(0)
    expect(takeDanmuLane(ready, 1000, 4000)).toBe(1)
    expect(takeDanmuLane(ready, 1000, 4000)).toBe(2)
    expect(takeDanmuLane(ready, 1000, 4000)).toBe(0)
  })

  it('keeps a question and flies a danmu that arrives while history is loading', () => {
    ingestLive(message(7, 'danmu', '听懂了'), 'sess')
    openRoomSession('sess')
    applyRoomSnapshot('sess', [message(3, 'question', '为什么？')], [])
    expect(roomMessages.value.map((row) => row.kind)).toEqual(['question'])
    expect(flyingDanmu.value.map((row) => row.text)).toEqual(['听懂了'])
  })

  it('flies a danmu and keeps a hand after the history has loaded', () => {
    openRoomSession('sess')
    applyRoomSnapshot('sess', [], [])
    ingestLive(message(8, 'danmu', '好'), 'sess')
    ingestLive(message(9, 'hand'), 'sess')
    ingestLive(message(9, 'hand'), 'sess')
    expect(flyingDanmu.value.map((row) => row.text)).toEqual(['好'])
    expect(roomHands.value).toEqual([{ user_id: 4, name: '林晓' }])
    expect(roomMessages.value.map((row) => row.kind)).toEqual(['hand'])
    dismissDanmu(8)
    expect(flyingDanmu.value).toEqual([])
  })

  it('reads a room event and ignores a broken one', () => {
    expect(
      parseRoomEvent({ session_id: 'sess', ...message(1, 'comment', '在') })?.message.text
    ).toBe('在')
    expect(parseRoomMessage({ kind: 'dance', id: 1, user_id: 2 })).toBeNull()
    expect(parseRoomEvent({ kind: 'danmu', id: 1, user_id: 2, text: '嗨' })).toBeNull()
  })
})

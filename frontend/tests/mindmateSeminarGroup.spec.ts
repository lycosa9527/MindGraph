import { describe, expect, it } from 'vitest'

import {
  type SeminarGroupMember,
  briefCardPeopleFromMembers,
  briefCardUsesLiveRoster,
} from '@/utils/mindmateSeminarGroup'

const labels = {
  roleLabel: (role: string) => {
    if (role === 'leader') return '组长'
    if (role === 'observer') return '观摩学习'
    if (role === 'researcher') return '教研员'
    return role
  },
  pendingConsent: '待对方同意',
}

function member(
  partial: Partial<SeminarGroupMember> & { userId: number; name: string }
): SeminarGroupMember {
  return {
    avatar: null,
    role: 'observer',
    online: false,
    isOwner: false,
    isLeader: false,
    pending: false,
    joinedAt: null,
    lastSeenAt: null,
    organizationId: null,
    organizationName: null,
    ...partial,
  }
}

describe('briefCardUsesLiveRoster', () => {
  it('follows this seminar only after both sides name the same room', () => {
    expect(briefCardUsesLiveRoster('sess-a', 'sess-a')).toBe(true)
    expect(briefCardUsesLiveRoster(' sess-a ', 'sess-a')).toBe(true)
    expect(briefCardUsesLiveRoster('', 'sess-a')).toBe(false)
    expect(briefCardUsesLiveRoster('sess-b', 'sess-a')).toBe(false)
  })
})

describe('briefCardPeopleFromMembers', () => {
  it('puts the leader first and uses live roles instead of the start snapshot', () => {
    const people = briefCardPeopleFromMembers(
      [
        member({
          userId: 2,
          name: '方健姣',
          role: 'observer',
          joinedAt: '2026-11-02T00:00:00+00:00',
        }),
        member({
          userId: 1,
          name: '吴浪松',
          role: 'leader',
          isLeader: true,
          isOwner: true,
          joinedAt: '2026-11-03T00:00:00+00:00',
        }),
        member({
          userId: 3,
          name: '上官建萍',
          role: 'researcher',
          pending: true,
          joinedAt: '2026-11-01T00:00:00+00:00',
        }),
      ],
      labels
    )
    expect(people.map((person) => person.name)).toEqual(['吴浪松', '上官建萍', '方健姣'])
    expect(people[0]).toEqual({ name: '吴浪松', role: '组长' })
    expect(people).toContainEqual({ name: '上官建萍', role: '教研员 · 待对方同意' })
    expect(people).toContainEqual({ name: '方健姣', role: '观摩学习' })
    expect(people).toHaveLength(3)
  })

  it('keeps an unassigned seat off the 观摩学习 label', () => {
    const people = briefCardPeopleFromMembers(
      [member({ userId: 4, name: '林晓', role: 'none', joinedAt: '2026-11-04T00:00:00+00:00' })],
      {
        ...labels,
        roleLabel: (role: string) => (role === 'none' ? '未分配' : labels.roleLabel(role)),
      }
    )
    expect(people).toEqual([{ name: '林晓', role: '未分配' }])
  })
})

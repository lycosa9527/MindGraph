import { describe, expect, it } from 'vitest'

import {
  buildPrivatizedColumnFilters,
  filterOrgByPrivatized,
  isOrgPrivatized,
  isPlatformOrganization,
  isPrivatizedPartnerOrg,
} from '@/utils/orgPrivatization'

describe('isOrgPrivatized', () => {
  it('uses API is_privatized when present', () => {
    expect(isOrgPrivatized({ is_privatized: true })).toBe(true)
    expect(isOrgPrivatized({ is_privatized: false, dify_api_key_masked: '****' })).toBe(false)
  })

  it('falls back to the school version when is_privatized is missing', () => {
    expect(isOrgPrivatized({})).toBe(false)
    expect(isOrgPrivatized({ school_tier: 'trial' })).toBe(false)
    expect(isOrgPrivatized({ school_tier: 'unknown' })).toBe(false)
    expect(
      isOrgPrivatized({
        school_tier: 'trial',
        mindmate_agent_name: '小助手',
        mindmate_agent_avatar_url: '/static/org_mindmate_avatars/1/avatar.png',
      })
    ).toBe(false)
    expect(isOrgPrivatized({ school_tier: 'lite' })).toBe(true)
    expect(isOrgPrivatized({ school_tier: 'standard' })).toBe(true)
    expect(isOrgPrivatized({ school_tier: 'professional' })).toBe(true)
  })
})

describe('isPrivatizedPartnerOrg', () => {
  it('excludes the platform organization from privatized partner counts', () => {
    expect(isPlatformOrganization({ name: '思源智教' })).toBe(true)
    expect(
      isPrivatizedPartnerOrg({
        name: '思源智教',
        display_name: '北师大思维训练中心',
        is_privatized: true,
        school_tier: 'professional',
      })
    ).toBe(false)
    expect(
      isPrivatizedPartnerOrg({
        name: '北京市八一学校',
        is_privatized: true,
        school_tier: 'professional',
      })
    ).toBe(true)
  })
})

describe('buildPrivatizedColumnFilters', () => {
  it('returns string filter values for Element Plus table columns', () => {
    expect(buildPrivatizedColumnFilters('Yes', 'No')).toEqual([
      { text: 'Yes', value: 'yes' },
      { text: 'No', value: 'no' },
    ])
  })
})

describe('filterOrgByPrivatized', () => {
  it('matches privatized and non-privatized rows', () => {
    const privatizedRow = { is_privatized: true }
    const publicRow = { is_privatized: false }

    expect(filterOrgByPrivatized('yes', privatizedRow)).toBe(true)
    expect(filterOrgByPrivatized('yes', publicRow)).toBe(false)
    expect(filterOrgByPrivatized('no', publicRow)).toBe(true)
    expect(filterOrgByPrivatized('no', privatizedRow)).toBe(false)
    expect(filterOrgByPrivatized('unknown', privatizedRow)).toBe(true)
  })
})

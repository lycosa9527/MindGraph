import { describe, expect, it, vi } from 'vitest'

import { resolveAccountLoginIdentity } from '@/utils/accountLoginIdentity'
import { isSchoolSsoPhone } from '@/utils/accountPhone'
import {
  fetchSchoolSsoPortal,
  resumeSchoolSsoSession,
  schoolSsoJoinCallbackUrl,
  schoolSsoJoinJumpUrl,
} from '@/utils/schoolSsoPortal'

describe('school SSO portal helpers', () => {
  it('treats synthetic school phones as school accounts', () => {
    expect(isSchoolSsoPhone('sso.yannan.stu-1')).toBe(true)
    expect(resolveAccountLoginIdentity({ phone: 'sso.yannan.stu-1' })).toEqual({
      kind: 'school',
      labelKey: 'auth.accountIdSchoolSso',
      value: 'sso.yannan.stu-1',
    })
  })

  it('loads origin and the join payload from the portal API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          origin: 'https://www.mindspringedu.com',
          schools: [],
          join: {
            name_key: 'auth.schoolSso.joinUs',
            hint_key: 'auth.schoolSso.joinHint',
            jump_url_template: 'https://www.mindspringedu.com/sso/{slug}',
            callback_url_template: 'https://www.mindspringedu.com/sso/{slug}/callback',
            wecom_qr_url: 'https://cdn.example/wecom.png',
          },
        }),
      })
    )
    const portal = await fetchSchoolSsoPortal()
    expect(portal.origin).toBe('https://www.mindspringedu.com')
    expect(portal.join.jump_url_template).toBe('https://www.mindspringedu.com/sso/{slug}')
    expect(portal.join.callback_url_template).toBe(
      'https://www.mindspringedu.com/sso/{slug}/callback'
    )
    expect(portal.join.wecom_qr_url).toBe('https://cdn.example/wecom.png')
    expect(
      schoolSsoJoinJumpUrl(
        {
          name_key: 'auth.schoolSso.joinUs',
          hint_key: 'auth.schoolSso.joinHint',
          jump_url_template: '',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/{slug}')
    expect(
      schoolSsoJoinCallbackUrl(
        {
          name_key: 'auth.schoolSso.joinUs',
          hint_key: 'auth.schoolSso.joinHint',
          jump_url_template: '',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/{slug}/callback')
    vi.unstubAllGlobals()
  })

  it('resumes when the school cookie restores a session', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ resumed: true, authenticated: true }),
      })
    )
    await expect(resumeSchoolSsoSession()).resolves.toBe(true)
    expect(fetch).toHaveBeenCalledWith('/api/auth/school-sso/resume', {
      method: 'POST',
      credentials: 'same-origin',
    })
    vi.unstubAllGlobals()
  })
})

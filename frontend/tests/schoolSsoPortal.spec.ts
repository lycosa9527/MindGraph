import { describe, expect, it, vi } from 'vitest'

import { resolveAccountLoginIdentity } from '@/utils/accountLoginIdentity'
import { isSchoolSsoPhone } from '@/utils/accountPhone'
import {
  fetchSchoolSsoPortal,
  resumeSchoolSsoSession,
  schoolSsoCallbackUrl,
  schoolSsoJoinCallbackUrl,
  schoolSsoJoinJumpUrl,
  schoolSsoJumpUrl,
  schoolSsoPickHintKey,
  schoolSsoPickToastKey,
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

  it('uses the toast and hint declared by each school adapter', () => {
    expect(
      schoolSsoPickToastKey({
        slug: 'bayi',
        name_key: 'auth.schoolSso.bayiName',
        ready: true,
        jump_path: '/sso/bayi',
        pick_toast_key: 'auth.schoolSso.bayiDingTalkHint',
        pick_hint_key: 'auth.schoolSso.bayiDingTalkHint',
      })
    ).toBe('auth.schoolSso.bayiDingTalkHint')
    expect(
      schoolSsoPickToastKey({
        slug: 'yannan',
        name_key: 'auth.schoolSso.yannanName',
        ready: false,
        jump_path: '/sso/yannan',
        pick_toast_key: null,
        pick_hint_key: 'auth.schoolSso.oauthHint',
        login_mode: 'oauth',
      })
    ).toBeNull()
    expect(
      schoolSsoPickHintKey({
        slug: 'yannan',
        name_key: 'auth.schoolSso.yannanName',
        ready: false,
        jump_path: '/sso/yannan',
        login_mode: 'oauth',
      })
    ).toBe('auth.schoolSso.jumpHint')
  })

  it('loads origin, jump URLs, and the join payload from the portal API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          origin: 'https://www.mindspringedu.com',
          schools: [
            {
              slug: 'bayi',
              name_key: 'auth.schoolSso.bayiName',
              ready: true,
              jump_path: '/sso/bayi',
              jump_url: 'https://www.mindspringedu.com/sso/bayi?token=',
            },
          ],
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
    expect(portal.schools[0]?.jump_url).toBe('https://www.mindspringedu.com/sso/bayi?token=')
    expect(portal.join.jump_url_template).toBe('https://www.mindspringedu.com/sso/{slug}')
    expect(portal.join.callback_url_template).toBe(
      'https://www.mindspringedu.com/sso/{slug}/callback'
    )
    expect(portal.join.wecom_qr_url).toBe('https://cdn.example/wecom.png')
    expect(
      schoolSsoJumpUrl(
        {
          slug: 'yannan',
          name_key: 'auth.schoolSso.yannanName',
          ready: false,
          jump_path: '/sso/yannan',
          login_mode: 'oauth',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/yannan')
    expect(
      schoolSsoCallbackUrl(
        {
          slug: 'yannan',
          name_key: 'auth.schoolSso.yannanName',
          ready: false,
          jump_path: '/sso/yannan',
          login_mode: 'oauth',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/yannan/callback')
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
    vi.unstubAllGlobals()
  })
})

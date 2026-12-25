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
  schoolSsoSchoolName,
  schoolSsoStartUrl,
} from '@/utils/schoolSsoPortal'

describe('school SSO portal helpers', () => {
  it('carries the requested page only on the OAuth start URL', () => {
    const start = 'https://www.mindspringedu.com/sso/gxzh'
    const target = '/mindgraph?diagram=42#node'
    const auth = { path: '/auth', fullPath: '/auth', query: { redirect: target } }
    const overlay = { path: '/mindgraph', fullPath: target, query: {} }
    for (const route of [auth, overlay]) {
      const url = new URL(schoolSsoStartUrl(start, route))
      expect(url.searchParams.get('redirect')).toBe(target)
      expect(url.pathname).toBe('/sso/gxzh')
    }
    for (const redirect of ['//other.example', '/\\other.example', 'https://other.example']) {
      expect(schoolSsoStartUrl(start, { ...auth, query: { redirect } })).toBe(start)
    }
  })

  it('treats synthetic school phones as school accounts', () => {
    expect(isSchoolSsoPhone('sso.yannan.stu-1')).toBe(true)
    expect(resolveAccountLoginIdentity({ phone: 'sso.yannan.stu-1' })).toEqual({
      kind: 'school',
      labelKey: 'auth.accountIdSchoolSso',
      value: 'sso.yannan.stu-1',
    })
  })

  it('prefers the organization display name on the portal row', () => {
    expect(
      schoolSsoSchoolName({
        slug: 'gxzh',
        name: ' 雁南小学实操培训 ',
        name_key: '',
        ready: true,
        jump_path: '/sso/gxzh',
      })
    ).toBe('雁南小学实操培训')
    expect(
      schoolSsoSchoolName({
        slug: 'gxzh',
        name_key: '',
        ready: false,
        jump_path: '/sso/gxzh',
      })
    ).toBe('')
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
        slug: 'gxzh',
        name_key: '',
        ready: false,
        jump_path: '/sso/gxzh',
        pick_toast_key: null,
        pick_hint_key: 'auth.schoolSso.oauthHint',
        login_mode: 'oauth',
      })
    ).toBeNull()
    expect(
      schoolSsoPickHintKey({
        slug: 'gxzh',
        name_key: '',
        ready: false,
        jump_path: '/sso/gxzh',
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
          slug: 'gxzh',
          name_key: '',
          ready: false,
          jump_path: '/sso/gxzh',
          login_mode: 'oauth',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/gxzh')
    expect(
      schoolSsoCallbackUrl(
        {
          slug: 'gxzh',
          name_key: '',
          ready: false,
          jump_path: '/sso/gxzh',
          login_mode: 'oauth',
        },
        'https://www.mindspringedu.com'
      )
    ).toBe('https://www.mindspringedu.com/sso/gxzh/callback')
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

import { createApp } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import SchoolCampusLoginPanel from '@/components/auth/SchoolCampusLoginPanel.vue'

vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

vi.mock('@/components/auth/SchoolSsoJoinModal.vue', () => ({
  default: { template: '<div />' },
}))

describe('SchoolCampusLoginPanel', () => {
  afterEach(() => {
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
  })

  it('shows only the contact join option on 校外登录', async () => {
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
          },
        }),
      })
    )

    const host = document.body.appendChild(document.createElement('div'))
    const app = createApp(SchoolCampusLoginPanel)
    app.mount(host)
    await vi.waitFor(() => {
      expect(host.textContent).toContain('auth.schoolSso.joinUs')
    })
    expect(host.textContent).not.toContain('auth.schoolSso.bayiName')
    expect(host.textContent).not.toContain('北京八一学校')
    expect(host.textContent).not.toContain('雁南小学')
    expect(host.querySelectorAll('.school-sso-panel__join')).toHaveLength(1)

    app.unmount()
  })
})

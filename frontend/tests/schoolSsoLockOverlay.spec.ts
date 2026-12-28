import { createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import SchoolSsoLockOverlay from '@/components/auth/SchoolSsoLockOverlay.vue'

const logout = vi.fn()

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    logout,
  }),
}))

vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

describe('SchoolSsoLockOverlay', () => {
  afterEach(() => {
    document.body.innerHTML = ''
    logout.mockReset()
  })

  it('shows the lock toast and keeps sign-out available', async () => {
    const host = document.body.appendChild(document.createElement('div'))
    const app = createApp(SchoolSsoLockOverlay)
    app.mount(host)
    await nextTick()

    expect(host.textContent).toContain('app.schoolSsoLocked.toast')
    expect(host.textContent).toContain('app.schoolSsoLocked.signOut')
    const overlay = host.querySelector('.sso-lock') as HTMLElement | null
    expect(overlay).not.toBeNull()
    expect(overlay?.getAttribute('role')).toBe('alertdialog')
    const blocked = new MouseEvent('click', { bubbles: true, cancelable: true })
    overlay?.dispatchEvent(blocked)
    expect(blocked.defaultPrevented).toBe(true)

    const signOut = host.querySelector('.sso-lock__signout') as HTMLButtonElement | null
    expect(signOut).not.toBeNull()
    signOut?.click()
    expect(logout).toHaveBeenCalledTimes(1)

    app.unmount()
  })
})

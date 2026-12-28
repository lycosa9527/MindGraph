import { createApp, h, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import AdminSchoolSsoSettings from '@/components/admin/AdminSchoolSsoSettings.vue'

const fetchAdminOrganizationSchoolSso = vi.fn()
const updateAdminOrganizationSchoolSso = vi.fn()

vi.mock('@/composables', () => ({
  useLanguage: () => ({
    t: (key: string) => key,
  }),
  useNotifications: () => ({
    error: vi.fn(),
    successKey: vi.fn(),
  }),
}))

vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

vi.mock('@/composables/queries/adminSchoolSsoApi', () => ({
  fetchAdminOrganizationSchoolSso: (...args: unknown[]) => fetchAdminOrganizationSchoolSso(...args),
  updateAdminOrganizationSchoolSso: (...args: unknown[]) => updateAdminOrganizationSchoolSso(...args),
}))

const loaded = {
  organization_id: 7,
  enabled: false,
  locked: false,
  slug: '',
  authorize_url: '',
  token_url: '',
  userinfo_url: '',
  client_id: '',
  client_secret_set: false,
  scope: 'openid profile',
  jump_url: '',
  login_url: '',
  callback_url: '',
}

describe('AdminSchoolSsoSettings lock', () => {
  afterEach(() => {
    document.body.innerHTML = ''
    fetchAdminOrganizationSchoolSso.mockReset()
    updateAdminOrganizationSchoolSso.mockReset()
  })

  it('saves the SSO lock without a complete OAuth client', async () => {
    fetchAdminOrganizationSchoolSso.mockResolvedValue(loaded)
    updateAdminOrganizationSchoolSso.mockResolvedValue({ ...loaded, locked: true })

    const host = document.body.appendChild(document.createElement('div'))
    let saveConfig: (() => Promise<boolean>) | undefined
    const app = createApp({
      setup() {
        return () =>
          h(AdminSchoolSsoSettings, {
            orgId: 7,
            active: true,
            ref: (el: unknown) => {
              const exposed = el as { saveConfig?: () => Promise<boolean> } | null
              saveConfig = exposed?.saveConfig
            },
          })
      },
    })
    app.component('ElSwitch', {
      props: ['modelValue', 'disabled'],
      emits: ['update:modelValue'],
      template:
        '<input type="checkbox" :checked="modelValue" :disabled="disabled" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
    })
    app.component('ElInput', {
      props: ['modelValue'],
      template: '<input :value="modelValue" />',
    })
    app.mount(host)
    await nextTick()
    await Promise.resolve()
    await nextTick()

    expect(host.textContent).toContain('admin.schoolSso.locked')
    const boxes = host.querySelectorAll('input[type="checkbox"]')
    expect(boxes.length).toBeGreaterThanOrEqual(2)
    const lockBox = boxes[1] as HTMLInputElement
    lockBox.checked = true
    lockBox.dispatchEvent(new Event('change'))
    await nextTick()

    expect(saveConfig).toBeTypeOf('function')
    await saveConfig?.()
    expect(updateAdminOrganizationSchoolSso).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ locked: true, enabled: false })
    )

    app.unmount()
  })
})

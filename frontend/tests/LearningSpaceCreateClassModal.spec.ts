import { createApp, defineComponent, nextTick, ref, type Component } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import LearningSpaceCreateClassModal from '@/components/learningSpace/LearningSpaceCreateClassModal.vue'
import type { LearningPilot } from '@/utils/learningSpaceApi'

const listAdminPilots = vi.hoisted(() => vi.fn())
const createAdminClass = vi.hoisted(() => vi.fn())
const successKey = vi.hoisted(() => vi.fn())
const warningKey = vi.hoisted(() => vi.fn())
const errorKey = vi.hoisted(() => vi.fn())

vi.mock('@/utils/learningSpaceApi', () => ({
  listAdminPilots: (...args: unknown[]) => listAdminPilots(...args),
  createAdminClass: (...args: unknown[]) => createAdminClass(...args),
}))

vi.mock('@/composables', () => ({
  useLanguage: () => ({
    t: (key: string) => key,
  }),
  useNotifications: () => ({
    successKey,
    warningKey,
    errorKey,
  }),
}))

vi.mock('@/components/common/I18nText.vue', () => ({
  default: {
    props: ['k'],
    template: '<span>{{ k }}</span>',
  },
}))

function samplePilots(): LearningPilot[] {
  return [
    {
      id: 1,
      teacher_user_id: 20,
      teacher_name: '张老师',
      organization_id: 1,
      organization_name: 'Demo School',
      enabled: true,
      created_at: null,
    },
    {
      id: 2,
      teacher_user_id: 21,
      teacher_name: 'Disabled',
      organization_id: 1,
      organization_name: 'Demo School',
      enabled: false,
      created_at: null,
    },
  ]
}

describe('LearningSpaceCreateClassModal', () => {
  let host: HTMLDivElement
  let app: ReturnType<typeof createApp> | null = null

  function query<T extends Element>(selector: string): T | null {
    return document.body.querySelector<T>(selector)
  }

  function mountHarness(root: Component): void {
    app = createApp(root)
    app.component('I18nText', {
      props: ['k'],
      template: '<span>{{ k }}</span>',
    })
    app.mount(host)
  }

  beforeEach(() => {
    host = document.createElement('div')
    document.body.appendChild(host)
    app = null
    listAdminPilots.mockReset()
    createAdminClass.mockReset()
    successKey.mockReset()
    warningKey.mockReset()
    errorKey.mockReset()
    listAdminPilots.mockResolvedValue({ items: samplePilots() })
    createAdminClass.mockResolvedValue({
      id: 99,
      name: '高一(1)班',
      class_code: 'AB12',
      teacher_user_id: 20,
    })
  })

  afterEach(() => {
    app?.unmount()
    app = null
    document.body.innerHTML = ''
  })

  async function mountOpen(): Promise<{ open: ReturnType<typeof ref<boolean>> }> {
    const open = ref(true)
    const Harness = defineComponent({
      components: { LearningSpaceCreateClassModal },
      setup() {
        return { open }
      },
      template: '<LearningSpaceCreateClassModal v-model="open" @created="onCreated" />',
      methods: {
        onCreated: vi.fn(),
      },
    })
    mountHarness(Harness)
    await nextTick()
    await vi.waitFor(() => {
      expect(listAdminPilots).toHaveBeenCalled()
    })
    return { open }
  }

  it('does not render when closed', async () => {
    const Harness = defineComponent({
      components: { LearningSpaceCreateClassModal },
      setup() {
        const open = ref(false)
        return { open }
      },
      template: '<LearningSpaceCreateClassModal v-model="open" />',
    })
    mountHarness(Harness)
    await nextTick()
    expect(query('[data-testid="learning-create-class-modal"]')).toBeNull()
    expect(listAdminPilots).not.toHaveBeenCalled()
  })

  it('loads pilots and resets the form when opened', async () => {
    const open = ref(false)
    const Harness = defineComponent({
      components: { LearningSpaceCreateClassModal },
      setup() {
        return { open }
      },
      template:
        '<button type="button" id="toggle-open" @click="open = true">open</button>' +
        '<LearningSpaceCreateClassModal v-model="open" />',
    })
    mountHarness(Harness)
    await nextTick()
    open.value = true
    await vi.waitFor(() => expect(listAdminPilots).toHaveBeenCalledTimes(1))

    const nameInput = query<HTMLInputElement>('[data-testid="learning-create-class-name"]')
    nameInput!.value = '临时班'
    nameInput!.dispatchEvent(new Event('input'))
    await nextTick()

    open.value = false
    await nextTick()
    open.value = true
    await vi.waitFor(() => expect(listAdminPilots).toHaveBeenCalledTimes(2))

    const nameAfter = query<HTMLInputElement>('[data-testid="learning-create-class-name"]')
    expect(nameAfter?.value).toBe('')
    const maxInput = query<HTMLInputElement>('[data-testid="learning-create-class-max"]')
    expect(maxInput?.value).toBe('60')
  })

  it('lists only enabled pilots in the select', async () => {
    await mountOpen()
    const select = query<HTMLSelectElement>('[data-testid="learning-create-class-pilot"]')
    expect(select).toBeTruthy()
    const options = select!.querySelectorAll('option')
    expect(options).toHaveLength(2)
    expect(options[1]?.value).toBe('20')
  })

  it('disables submit until the form is valid', async () => {
    await mountOpen()
    const submit = query<HTMLButtonElement>('[data-testid="learning-create-class-submit"]')
    expect(submit?.disabled).toBe(true)

    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.value = '高一(1)班'
    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.dispatchEvent(new Event('input'))
    await nextTick()
    expect(submit?.disabled).toBe(true)

    const select = query<HTMLSelectElement>('[data-testid="learning-create-class-pilot"]')!
    select.value = '20'
    select.dispatchEvent(new Event('change'))
    await nextTick()
    expect(submit?.disabled).toBe(false)
  })

  it('creates a class, notifies, emits created, and closes on success', async () => {
    const created = vi.fn()
    const open = ref(true)
    const Harness = defineComponent({
      components: { LearningSpaceCreateClassModal },
      setup() {
        return { open, created }
      },
      template: '<LearningSpaceCreateClassModal v-model="open" @created="created" />',
    })
    mountHarness(Harness)
    await vi.waitFor(() => expect(listAdminPilots).toHaveBeenCalled())

    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.value = '高一(1)班'
    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.dispatchEvent(new Event('input'))
    const select = query<HTMLSelectElement>('[data-testid="learning-create-class-pilot"]')!
    select.value = '20'
    select.dispatchEvent(new Event('change'))
    await nextTick()

    query<HTMLButtonElement>('[data-testid="learning-create-class-submit"]')!.click()
    await vi.waitFor(() => expect(createAdminClass).toHaveBeenCalled())

    expect(createAdminClass).toHaveBeenCalledWith({
      name: '高一(1)班',
      teacher_user_id: 20,
      max_students: 60,
    })
    expect(successKey).toHaveBeenCalledWith('learningSpace.classCreated')
    expect(created).toHaveBeenCalledWith({
      id: 99,
      name: '高一(1)班',
      class_code: 'AB12',
      teacher_user_id: 20,
    })
    expect(open.value).toBe(false)
  })

  it('warns when max students is invalid but other fields are filled', async () => {
    await mountOpen()
    const nameInput = query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!
    nameInput.value = '高一(1)班'
    nameInput.dispatchEvent(new Event('input'))
    const select = query<HTMLSelectElement>('[data-testid="learning-create-class-pilot"]')!
    select.value = '20'
    select.dispatchEvent(new Event('change'))
    const maxInput = query<HTMLInputElement>('[data-testid="learning-create-class-max"]')!
    maxInput.value = '0'
    maxInput.dispatchEvent(new Event('input'))
    await nextTick()

    const submit = query<HTMLButtonElement>('[data-testid="learning-create-class-submit"]')
    submit!.disabled = false
    submit!.click()
    await nextTick()
    expect(warningKey).toHaveBeenCalledWith('learningSpace.fillClassFields')
    expect(createAdminClass).not.toHaveBeenCalled()
  })

  it('shows need-enabled-pilot hint when no enabled pilots', async () => {
    listAdminPilots.mockResolvedValue({
      items: [{ ...samplePilots()[1] }],
    })
    await mountOpen()
    expect(document.body.textContent).toContain('learningSpace.needEnabledPilot')
    const submit = query<HTMLButtonElement>('[data-testid="learning-create-class-submit"]')
    expect(submit?.disabled).toBe(true)
  })

  it('notifies on create failure', async () => {
    createAdminClass.mockRejectedValue(new Error('fail'))
    await mountOpen()
    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.value = '高一(1)班'
    query<HTMLInputElement>('[data-testid="learning-create-class-name"]')!.dispatchEvent(new Event('input'))
    const select = query<HTMLSelectElement>('[data-testid="learning-create-class-pilot"]')!
    select.value = '20'
    select.dispatchEvent(new Event('change'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-create-class-submit"]')!.click()
    await vi.waitFor(() => expect(errorKey).toHaveBeenCalled())
    expect(errorKey).toHaveBeenCalledWith('learningSpace.createClassFailed')
  })
})
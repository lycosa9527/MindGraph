import { createApp, defineComponent, nextTick, ref, type Component } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import LearningSpaceImportStudentsModal from '@/components/learningSpace/LearningSpaceImportStudentsModal.vue'
import type { ImportPreviewRow } from '@/utils/learningSpaceApi'

const previewAdminImport = vi.hoisted(() => vi.fn())
const runAdminImport = vi.hoisted(() => vi.fn())
const successKey = vi.hoisted(() => vi.fn())
const warningKey = vi.hoisted(() => vi.fn())
const errorKey = vi.hoisted(() => vi.fn())

vi.mock('@/utils/learningSpaceApi', () => ({
  previewAdminImport: (...args: unknown[]) => previewAdminImport(...args),
  runAdminImport: (...args: unknown[]) => runAdminImport(...args),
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

function samplePreview(): ImportPreviewRow[] {
  return [
    { name: '张三', initial_password: 'zs123', ok: true, error: null },
    { name: '李四', initial_password: 'ls123', ok: true, error: null },
  ]
}

describe('LearningSpaceImportStudentsModal', () => {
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
    previewAdminImport.mockReset()
    runAdminImport.mockReset()
    successKey.mockReset()
    warningKey.mockReset()
    errorKey.mockReset()
    previewAdminImport.mockResolvedValue({ items: samplePreview() })
    runAdminImport.mockResolvedValue({
      created: [
        { name: '张三', initial_password: 'zs123', user_id: 1 },
        { name: '李四', initial_password: 'ls123', user_id: 2 },
      ],
      failed: [],
    })
    vi.stubGlobal('navigator', {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    })
  })

  afterEach(() => {
    app?.unmount()
    app = null
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
  })

  async function mountOpen(
    classId: number | null = 42,
    className = '高一(1)班'
  ): Promise<{ open: ReturnType<typeof ref<boolean>> }> {
    const open = ref(true)
    const Harness = defineComponent({
      components: { LearningSpaceImportStudentsModal },
      setup() {
        return { open, classId, className }
      },
      template:
        '<LearningSpaceImportStudentsModal v-model="open" :class-id="classId" :class-name="className" />',
    })
    mountHarness(Harness)
    await nextTick()
    return { open }
  }

  it('does not render when closed', async () => {
    const Harness = defineComponent({
      components: { LearningSpaceImportStudentsModal },
      setup() {
        const open = ref(false)
        return { open, classId: 42 }
      },
      template: '<LearningSpaceImportStudentsModal v-model="open" :class-id="classId" />',
    })
    mountHarness(Harness)
    await nextTick()
    expect(query('[data-testid="learning-import-students-modal"]')).toBeNull()
  })

  it('resets the textarea when reopened', async () => {
    const open = ref(false)
    const Harness = defineComponent({
      components: { LearningSpaceImportStudentsModal },
      setup() {
        return { open, classId: 42 }
      },
      template:
        '<button type="button" id="toggle" @click="open = true">open</button>' +
        '<LearningSpaceImportStudentsModal v-model="open" :class-id="classId" />',
    })
    mountHarness(Harness)
    open.value = true
    await nextTick()

    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')
    textarea!.value = '张三'
    textarea!.dispatchEvent(new Event('input'))
    await nextTick()

    open.value = false
    await nextTick()
    open.value = true
    await nextTick()

    const textareaAfter = query<HTMLTextAreaElement>(
      '[data-testid="learning-import-students-names"]'
    )
    expect(textareaAfter?.value).toBe('')
  })

  it('disables preview and import until names are entered', async () => {
    await mountOpen()
    const preview = query<HTMLButtonElement>('[data-testid="learning-import-students-preview"]')
    const run = query<HTMLButtonElement>('[data-testid="learning-import-students-run"]')
    expect(preview?.disabled).toBe(true)
    expect(run?.disabled).toBe(true)

    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三\n李四'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    expect(preview?.disabled).toBe(false)
    expect(run?.disabled).toBe(false)
  })

  it('previews import rows for the current class', async () => {
    await mountOpen(99, '试点班')
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三,李四'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()

    query<HTMLButtonElement>('[data-testid="learning-import-students-preview"]')!.click()
    await vi.waitFor(() => expect(previewAdminImport).toHaveBeenCalled())
    await vi.waitFor(() =>
      expect(query('[data-testid="learning-import-students-preview-table"]')).toBeTruthy()
    )

    expect(previewAdminImport).toHaveBeenCalledWith(99, ['张三', '李四'])
    expect(document.body.textContent).toContain('张三')
    expect(document.body.textContent).toContain('zs123')
  })

  it('warns when previewing with no class id', async () => {
    await mountOpen(null)
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-import-students-preview"]')!.click()
    await nextTick()
    expect(warningKey).toHaveBeenCalledWith('learningSpace.importStudentsNeedClass')
    expect(previewAdminImport).not.toHaveBeenCalled()
  })

  it('warns when names are empty', async () => {
    await mountOpen()
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = ' , , '
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-import-students-preview"]')!.click()
    await nextTick()
    expect(warningKey).toHaveBeenCalledWith('learningSpace.enterImportNames')
    expect(previewAdminImport).not.toHaveBeenCalled()
  })

  it('runs import, shows passwords, emits imported, and clears names', async () => {
    const imported = vi.fn()
    const open = ref(true)
    const Harness = defineComponent({
      components: { LearningSpaceImportStudentsModal },
      setup() {
        return { open, classId: 42, imported }
      },
      template:
        '<LearningSpaceImportStudentsModal v-model="open" :class-id="classId" @imported="imported" />',
    })
    mountHarness(Harness)
    await nextTick()

    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三\n李四'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()

    query<HTMLButtonElement>('[data-testid="learning-import-students-run"]')!.click()
    await vi.waitFor(() => expect(runAdminImport).toHaveBeenCalled())
    await vi.waitFor(() =>
      expect(query('[data-testid="learning-import-students-passwords"]')).toBeTruthy()
    )

    expect(runAdminImport).toHaveBeenCalledWith(42, ['张三', '李四'])
    expect(successKey).toHaveBeenCalledWith('learningSpace.importStudentsDone', {
      ok: 2,
      fail: 0,
    })
    expect(imported).toHaveBeenCalled()
    expect(open.value).toBe(true)
    expect(query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')?.value).toBe(
      ''
    )
    expect(query('[data-testid="learning-import-students-preview-table"]')).toBeNull()
  })

  it('copies initial passwords to the clipboard', async () => {
    runAdminImport.mockResolvedValueOnce({
      created: [{ name: '张三', initial_password: 'zs123', user_id: 1 }],
      failed: [],
    })
    await mountOpen()
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-import-students-run"]')!.click()
    await vi.waitFor(() => expect(runAdminImport).toHaveBeenCalled())
    await vi.waitFor(() =>
      expect(query('[data-testid="learning-import-students-copy-passwords"]')).toBeTruthy()
    )

    query<HTMLButtonElement>('[data-testid="learning-import-students-copy-passwords"]')!.click()
    await vi.waitFor(() => expect(successKey).toHaveBeenCalledTimes(2))
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith('张三\tzs123')
    expect(successKey).toHaveBeenLastCalledWith('learningSpace.passwordsCopied')
  })

  it('notifies on preview failure', async () => {
    previewAdminImport.mockRejectedValue(new Error('fail'))
    await mountOpen()
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-import-students-preview"]')!.click()
    await vi.waitFor(() => expect(errorKey).toHaveBeenCalled())
    expect(errorKey).toHaveBeenCalledWith('learningSpace.importStudentsFailed')
  })

  it('notifies on import failure', async () => {
    runAdminImport.mockRejectedValue(new Error('fail'))
    await mountOpen()
    const textarea = query<HTMLTextAreaElement>('[data-testid="learning-import-students-names"]')!
    textarea.value = '张三'
    textarea.dispatchEvent(new Event('input'))
    await nextTick()
    query<HTMLButtonElement>('[data-testid="learning-import-students-run"]')!.click()
    await vi.waitFor(() => expect(errorKey).toHaveBeenCalled())
    expect(errorKey).toHaveBeenCalledWith('learningSpace.importStudentsFailed')
  })
})
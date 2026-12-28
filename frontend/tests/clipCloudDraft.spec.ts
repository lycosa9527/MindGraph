import { type App, createApp, h, nextTick, reactive } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipInlineEditor from '@/components/clipTeaching/ClipInlineEditor.vue'
import { clipDraftKey, saveClipDraft } from '@/utils/clipLocalDraft'
import type { ClipLessonDetail } from '@/utils/clipTeachingApi'

const { request, publish, analyze } = vi.hoisted(() => ({
  request: vi.fn(),
  publish: vi.fn(),
  analyze: vi.fn(),
}))
const auth = reactive({ user: { id: 'teacher' } })
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: request }))
vi.mock('@/utils/clipTeachingApi', () => ({
  saveClipSequence: publish,
  startClipAnalysis: analyze,
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{k}}</span>' },
}))
vi.mock('@/components/clipTeaching/ClipEditorStudio.vue', () => ({
  default: {
    props: ['editor', 'cloudDraft', 'canSave'],
    emits: ['save'],
    template: `<div>
      <button class="edit" @click="editor.rename('New')">{{editor.selected.value.title}}</button>
      <button class="save" :disabled="!canSave" @click="$emit('save')">{{cloudDraft}}</button>
    </div>`,
  },
}))

const slice = { id: 'one', title: 'Shared', start_ms: 0, end_ms: null }
const lesson: ClipLessonDetail = {
  id: 'lesson',
  revision: 5,
  source_version: 3,
  editing_finished: false,
  organization_id: 2,
  title: 'Lesson',
  owner_id: 1,
  owner_name: 'Lee',
  is_owner: false,
  can_manage: false,
  has_video: true,
  has_deck: false,
  video_storage: 'cos',
  video_status: null,
  vod_media_id: null,
  preview_status: 'none',
  duration_ms: 9000,
  trim_start_ms: 0,
  trim_end_ms: null,
  chapters: [],
  created_at: null,
  updated_at: null,
  slices: [slice],
}
const legacy = [{ ...slice, title: 'Browser' }]
const key = clipDraftKey(auth.user.id, lesson)
const remote = { source_version: 3, slices: [{ ...slice, title: 'Remote' }] }
const changed = { source_version: 3, slices: [{ ...slice, title: 'New' }] }
const root = document.createElement('div')
let app: App

function pendingDraft() {
  let resolve!: (draft: typeof remote) => void
  const promise = new Promise<typeof remote>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

async function settle() {
  await nextTick()
  await nextTick()
  await nextTick()
}

async function mount(storage: 'cos' | 'vod' = 'cos') {
  const state = reactive({ lesson: { ...lesson, video_storage: storage } })
  app = createApp({ render: () => h(ClipInlineEditor, { lesson: state.lesson }) })
  app.component('RouterLink', () => null)
  app.mount(root)
  await settle()
  return state
}

function button(selector: string) {
  const el = root.querySelector<HTMLButtonElement>(selector)
  if (!el) throw Error(`Missing ${selector}`)
  return el
}

async function click(selector: string) {
  button(selector).click()
  await settle()
}

afterEach(() => {
  app.unmount()
  auth.user.id = 'teacher'
  localStorage.removeItem(key)
  vi.resetAllMocks()
})

describe('private cloud cuts', () => {
  it('keeps browser cuts separate and uploads one only after an explicit save', async () => {
    saveClipDraft(key, 3, legacy)
    request
      .mockResolvedValueOnce(remote)
      .mockResolvedValueOnce({ source_version: 3, slices: legacy })
    await mount()
    expect(request).toHaveBeenCalledWith('/api/clip-teaching/lesson/draft?source_version=3', {
      signal: expect.any(AbortSignal),
      cache: 'no-store',
    })
    expect(button('.edit').textContent).toBe('Shared')
    expect(button('.save').textContent).toBe('true')
    await click('.open-draft')
    expect(button('.edit').textContent).toBe('Remote')
    expect(button('.finish').disabled).toBe(true)
    await click('.editor-tool')
    await click('.open-draft + .open-draft')
    expect(button('.edit').textContent).toBe('Browser')
    expect(request).toHaveBeenCalledOnce()
    await click('.save')
    expect(request).toHaveBeenLastCalledWith('/api/clip-teaching/lesson/draft', {
      method: 'PUT',
      signal: expect.any(AbortSignal),
      body: JSON.stringify({ source_version: 3, slices: legacy }),
    })
    expect(root.textContent).toContain('clipTeaching.draft.saved')
    expect(button('.finish').disabled).toBe(true)
    expect(publish).not.toHaveBeenCalled()
    expect(analyze).not.toHaveBeenCalled()
  })

  it('keeps edits retryable after failures and never falls back to local writes', async () => {
    request
      .mockRejectedValueOnce(Error())
      .mockRejectedValueOnce(Error())
      .mockResolvedValueOnce(changed)
    await mount('vod')
    expect(root.textContent).toContain('clipTeaching.draft.loadFailed')
    await click('.edit')
    await click('.save')
    expect(root.textContent).toContain('clipTeaching.draft.failed')
    expect(root.textContent).toContain('clipTeaching.draft.unsaved')
    expect(button('.save').disabled).toBe(false)
    await click('.save')
    expect(root.textContent).toContain('clipTeaching.draft.saved')
    expect(localStorage.getItem(key)).toBeNull()
  })

  it('ignores a late initial read after saving a newer draft', async () => {
    const read = pendingDraft()
    request.mockReturnValueOnce(read.promise).mockResolvedValueOnce(changed)
    await mount()
    await click('.edit')
    await click('.save')
    read.resolve(remote)
    await settle()
    await click('.editor-tool')
    await click('.open-draft')
    expect(button('.edit').textContent).toBe('New')
  })

  it('discards reads and writes for a previous actor or recording', async () => {
    const read = pendingDraft()
    const write = pendingDraft()
    request
      .mockReturnValueOnce(read.promise)
      .mockResolvedValueOnce({ source_version: 3, slices: [] })
      .mockReturnValueOnce(write.promise)
      .mockResolvedValueOnce({ source_version: 4, slices: [] })
    const state = await mount()
    auth.user.id = 'another'
    await settle()
    read.resolve(remote)
    await settle()
    expect(root.querySelector('.open-draft')).toBeNull()
    await click('.edit')
    await click('.save')
    state.lesson.source_version++
    await settle()
    write.resolve(changed)
    await settle()
    expect(root.querySelector('.open-draft')).toBeNull()
    expect(button('.edit').textContent).toBe('Shared')
    expect(button('.finish').disabled).toBe(false)
  })
})

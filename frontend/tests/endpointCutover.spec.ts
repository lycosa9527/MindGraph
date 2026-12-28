import { afterEach, describe, expect, it, vi } from 'vitest'

import router from '@/router'
import {
  deleteAdminShowcasePost,
  deleteShowcasePost,
  proxyCreateShowcasePost,
} from '@/utils/apiClient'
import {
  deleteAdminPilot,
  deleteTeacherAssignment,
  listAdminAccountImportCandidates,
  previewAdminAccountImport,
  runAdminAccountImport,
} from '@/utils/learningSpaceApi'

vi.mock('@/stores/ui', () => ({
  useUIStore: () => ({ language: 'en', languagePolicyAllowZh: true }),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: vi.fn() }))

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Vue route contracts', () => {
  it('has no compatibility redirects or aliases', () => {
    expect(router.getRoutes().filter((route) => route.aliasOf || route.redirect)).toEqual([])
  })

  it.each([
    ['/auth', 'Auth'],
    ['/privacy#browser-extension', 'Privacy'],
    ['/mindgraph', 'MindGraph'],
    ['/thinking-coins/upgrade?alipay=return&tab=personal&order_id=10', 'ThinkingCoinsUpgrade'],
    ['/admin?tab=settings&subtab=public_dashboard', 'Admin'],
    ['/canvas?openDocSummary=1', 'Canvas'],
    ['/admin?tab=data_center&view=school_dashboard', 'Admin'],
    ['/admin?tab=feature_dev&subtab=teacher_usage', 'Admin'],
    ['/certification/manage', 'CertificationManage'],
    ['/workshop-chat?channel=2&topic=7', 'WorkshopChat'],
  ])('resolves %s directly', (path, name) => {
    expect(router.resolve(path).name).toBe(name)
  })
})

describe('SPA request contracts', () => {
  it('uses the direct showcase origin for admin uploads and preserves network errors', async () => {
    const cause = new TypeError('Failed to fetch')
    const send = vi.fn().mockRejectedValue(cause)
    vi.stubGlobal('__DEV_API_ORIGIN__', 'http://localhost:9527')
    vi.stubGlobal('fetch', send)
    await expect(proxyCreateShowcasePost(new FormData())).rejects.toMatchObject({
      message: 'NETWORK_ERROR',
      cause,
    })
    expect(send).toHaveBeenCalledExactlyOnceWith(
      'http://localhost:9527/api/showcase/admin/posts/proxy',
      expect.objectContaining({ method: 'POST', credentials: 'include' })
    )
  })

  it('deletes showcase posts, pilots and assignments on their resource URLs', async () => {
    const send = vi.fn(async () => Response.json({ ok: true }))
    vi.stubGlobal('fetch', send)
    await deleteShowcasePost('post')
    await deleteAdminShowcasePost('post')
    await deleteAdminPilot(7)
    await deleteTeacherAssignment(9)
    const options = expect.objectContaining({ method: 'DELETE' })
    expect(send.mock.calls).toEqual([
      ['/api/showcase/posts/post', options],
      ['/api/showcase/admin/posts/post', options],
      ['/api/learning-space/admin/pilots/7', options],
      ['/api/learning-space/teacher/assignments/9', options],
    ])
  })

  it('shares one account import path for candidates, preview and submission', async () => {
    const send = vi.fn(async () => Response.json({ items: [] }))
    vi.stubGlobal('fetch', send)
    await listAdminAccountImportCandidates(5, { organization_id: 4 })
    await previewAdminAccountImport(5, { user_ids: [7] })
    await runAdminAccountImport(5, { user_ids: [7] })
    const base = '/api/learning-space/admin/classes/5/import/accounts'
    const post = expect.objectContaining({ method: 'POST' })
    expect(send.mock.calls).toEqual([
      [`${base}/candidates?org_id=4`, expect.anything()],
      [`${base}/preview`, post],
      [base, post],
    ])
  })
})

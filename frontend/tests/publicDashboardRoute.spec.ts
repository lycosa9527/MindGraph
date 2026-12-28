import { describe, expect, it } from 'vitest'

import { isAdminPublicDashboardRoute } from '@/utils/publicDashboardRoute'

describe('publicDashboardRoute', () => {
  it('detects the admin national dashboard route', () => {
    expect(
      isAdminPublicDashboardRoute({
        path: '/admin',
        query: { tab: 'settings', subtab: 'public_dashboard' },
      })
    ).toBe(true)
  })

  it('rejects other admin tabs and non-admin paths', () => {
    expect(
      isAdminPublicDashboardRoute({
        path: '/admin',
        query: { tab: 'settings', subtab: 'roles' },
      })
    ).toBe(false)
    expect(
      isAdminPublicDashboardRoute({
        path: '/admin',
        query: { tab: 'users' },
      })
    ).toBe(false)
    expect(
      isAdminPublicDashboardRoute({
        path: '/mindgraph',
        query: { tab: 'settings', subtab: 'public_dashboard' },
      })
    ).toBe(false)
  })
})

import type { RouteLocationNormalizedLoaded } from 'vue-router'

export function isAdminPublicDashboardRoute(
  route: Pick<RouteLocationNormalizedLoaded, 'path' | 'query'>
): boolean {
  return (
    route.path === '/admin' &&
    route.query.tab === 'settings' &&
    route.query.subtab === 'public_dashboard'
  )
}

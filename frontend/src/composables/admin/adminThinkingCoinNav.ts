/**
 * 思维币管理 sidebar children (top-level panel tab).
 */

export type ThinkingCoinAdminSubtab = 'dashboard' | 'users' | 'orders' | 'coupons' | 'config'

export type ThinkingCoinOverviewView = 'dashboard' | 'users'

export interface ThinkingCoinNavItem {
  name: ThinkingCoinAdminSubtab
  labelKey: string
  breadcrumbKey: string
}

/** Sidebar entries. Dashboard and users share one item; the page uses a segment. */
export const THINKING_COIN_NAV_ITEMS: readonly ThinkingCoinNavItem[] = [
  {
    name: 'dashboard',
    labelKey: 'thinkingCoins.admin.navDashboard',
    breadcrumbKey: 'thinkingCoins.admin.navDashboard',
  },
  {
    name: 'orders',
    labelKey: 'thinkingCoins.admin.navOrders',
    breadcrumbKey: 'thinkingCoins.admin.navOrders',
  },
  {
    name: 'coupons',
    labelKey: 'thinkingCoins.admin.navCoupons',
    breadcrumbKey: 'thinkingCoins.admin.navCoupons',
  },
  {
    name: 'config',
    labelKey: 'thinkingCoins.admin.navConfig',
    breadcrumbKey: 'thinkingCoins.admin.navConfig',
  },
]

export const THINKING_COIN_OVERVIEW_OPTIONS: readonly {
  value: ThinkingCoinOverviewView
  labelKey: string
}[] = [
  { value: 'dashboard', labelKey: 'thinkingCoins.admin.segmentDashboard' },
  { value: 'users', labelKey: 'thinkingCoins.admin.segmentUsers' },
]

export function isThinkingCoinAdminSubtab(
  value: string | null | undefined
): value is ThinkingCoinAdminSubtab {
  return (
    value === 'dashboard' ||
    value === 'users' ||
    value === 'orders' ||
    value === 'coupons' ||
    value === 'config'
  )
}

export function isThinkingCoinOverviewView(
  value: string | null | undefined
): value is ThinkingCoinOverviewView {
  return value === 'dashboard' || value === 'users'
}

export function resolveThinkingCoinAdminSubtab(
  value: string | null | undefined
): ThinkingCoinAdminSubtab {
  if (value === 'wallets') return 'users'
  if (isThinkingCoinAdminSubtab(value)) return value
  return 'dashboard'
}

export function thinkingCoinSidebarSubtab(name: ThinkingCoinAdminSubtab): ThinkingCoinAdminSubtab {
  return isThinkingCoinOverviewView(name) ? 'dashboard' : name
}

export function defaultThinkingCoinAdminSubtab(): ThinkingCoinAdminSubtab {
  return 'dashboard'
}

export function thinkingCoinAdminSubtabLabelKey(name: ThinkingCoinAdminSubtab): string {
  if (name === 'users') return 'thinkingCoins.admin.segmentUsers'
  if (name === 'dashboard') return 'thinkingCoins.admin.navDashboard'
  const item = THINKING_COIN_NAV_ITEMS.find((entry) => entry.name === name)
  return item?.breadcrumbKey ?? 'thinkingCoins.admin.navDashboard'
}

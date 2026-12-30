/**
 * 系统设置 sidebar navigation (top-level panel tab).
 */
export type SettingsSubtab =
  | 'features'
  | 'roles'
  | 'database'
  | 'llm_control'
  | 'mindagent_ops'
  | 'cos'
  | 'performance'
  | 'library'
  | 'errors'
  | 'public_dashboard'
  | 'teaching_design'
  | 'user_dropdown'
  | 'admin_activities'

export interface SettingsNavLeafItem {
  kind: 'leaf'
  name: SettingsSubtab
  labelKey: string
}

export type SettingsNavItem = SettingsNavLeafItem

export const SETTINGS_NAV_ITEMS: readonly SettingsNavItem[] = [
  { kind: 'leaf', name: 'features', labelKey: 'admin.featuresTab' },
  { kind: 'leaf', name: 'teaching_design', labelKey: 'admin.teachingDesignTemplate.tab' },
  { kind: 'leaf', name: 'user_dropdown', labelKey: 'admin.userDropdown.tab' },
  { kind: 'leaf', name: 'admin_activities', labelKey: 'admin.adminActivities.tab' },
  { kind: 'leaf', name: 'roles', labelKey: 'admin.roleControl' },
  { kind: 'leaf', name: 'database', labelKey: 'admin.database.tab' },
  { kind: 'leaf', name: 'llm_control', labelKey: 'admin.llmControl.tab' },
  { kind: 'leaf', name: 'mindagent_ops', labelKey: 'admin.mindagentOps.tab' },
  { kind: 'leaf', name: 'cos', labelKey: 'admin.cos.tab' },
  { kind: 'leaf', name: 'performance', labelKey: 'admin.performance.tab' },
  { kind: 'leaf', name: 'errors', labelKey: 'admin.errors.tab' },
  { kind: 'leaf', name: 'public_dashboard', labelKey: 'admin.publicDashboard.tab' },
  { kind: 'leaf', name: 'library', labelKey: 'admin.library' },
]

export function isSettingsSubtab(value: string | null | undefined): value is SettingsSubtab {
  return SETTINGS_NAV_ITEMS.some((item) => item.name === value)
}

export function defaultSettingsSubtab(): SettingsSubtab {
  return 'roles'
}

export function settingsSubtabLabelKey(name: SettingsSubtab): string | null {
  const item = SETTINGS_NAV_ITEMS.find((entry) => entry.name === name)
  return item?.labelKey ?? null
}

export interface SettingsNavVisibilityOptions {
  canViewSettingsSubtab: (subtab: string) => boolean
  featureLibrary: boolean
  featureMindagent: boolean
}

function canViewLeaf(name: SettingsSubtab, options: SettingsNavVisibilityOptions): boolean {
  if (!options.canViewSettingsSubtab(name)) {
    return false
  }
  if (name === 'library' && !options.featureLibrary) {
    return false
  }
  if (name === 'mindagent_ops' && !options.featureMindagent) {
    return false
  }
  return true
}

export function visibleSettingsNavItems(options: SettingsNavVisibilityOptions): SettingsNavItem[] {
  return SETTINGS_NAV_ITEMS.filter((item) => canViewLeaf(item.name, options))
}

export function visibleSettingsSubtabs(options: SettingsNavVisibilityOptions): SettingsSubtab[] {
  return visibleSettingsNavItems(options).map((item) => item.name)
}

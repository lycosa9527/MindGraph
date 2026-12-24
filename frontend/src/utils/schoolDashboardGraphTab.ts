/**
 * School-dashboard analysis tabs that can export graph cards.
 */
export type SchoolDashboardGraphTab = 'activity' | 'feature_usage'

export function isSchoolDashboardGraphTab(
  tab: string | null | undefined
): tab is SchoolDashboardGraphTab {
  return tab === 'activity' || tab === 'feature_usage'
}

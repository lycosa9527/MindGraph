import { describe, expect, it } from 'vitest'

import {
  SCHOOL_DASHBOARD_GRAPH_CAPTURE_PIXEL_RATIO,
  collectSchoolDashboardGraphCards,
  graphCardTitle,
  readSchoolDashboardGraphYear,
  sanitizeExportFilenamePart,
  schoolDashboardGraphPngName,
  schoolDashboardGraphZipName,
} from '@/utils/schoolDashboardGraphExport'
import { isSchoolDashboardGraphTab } from '@/utils/schoolDashboardGraphTab'

describe('school dashboard graph export', () => {
  it('captures graph cards at a higher pixel ratio', () => {
    expect(SCHOOL_DASHBOARD_GRAPH_CAPTURE_PIXEL_RATIO).toBe(3)
  })

  it('recognizes the two analysis tabs', () => {
    expect(isSchoolDashboardGraphTab('activity')).toBe(true)
    expect(isSchoolDashboardGraphTab('feature_usage')).toBe(true)
    expect(isSchoolDashboardGraphTab('overview')).toBe(false)
    expect(isSchoolDashboardGraphTab(null)).toBe(false)
  })

  it('collects only marked graph cards on the current tab', () => {
    const root = document.createElement('div')
    root.innerHTML = `
      <article data-school-dashboard-graph>
        <h3 class="swiss-stat-card__title"><span class="i18n-label__primary">累计注册</span></h3>
      </article>
      <article data-testid="school-feature-usage-card">
        <h3 class="swiss-stat-card__title">办结</h3>
      </article>
      <article data-school-dashboard-graph>
        <h3 class="swiss-stat-card__title"><span class="i18n-label__primary">年度新增</span></h3>
      </article>
    `
    const cards = collectSchoolDashboardGraphCards(root)
    expect(cards).toHaveLength(2)
    const first = cards[0]
    const second = cards[1]
    expect(first).toBeDefined()
    expect(second).toBeDefined()
    if (!first || !second) {
      return
    }
    expect(graphCardTitle(first)).toBe('累计注册')
    expect(graphCardTitle(second)).toBe('年度新增')
  })

  it('reads the selected year from the tab root', () => {
    const root = document.createElement('div')
    root.dataset.schoolDashboardYear = '2026'
    expect(readSchoolDashboardGraphYear(root)).toBe('2026')
  })

  it('builds safe zip and png names from the current tab', () => {
    expect(sanitizeExportFilenamePart('迈特/教研:中心', 'school')).toBe('迈特 教研 中心')
    expect(schoolDashboardGraphPngName(0, '系统累计注册用户总数')).toBe(
      '01-系统累计注册用户总数.png'
    )
    expect(
      schoolDashboardGraphZipName({
        orgName: '迈特教研中心',
        tabLabel: '用户活跃度分析',
        year: '2026',
      })
    ).toBe('迈特教研中心-用户活跃度分析-2026.zip')
    expect(
      schoolDashboardGraphZipName({
        orgName: 'MindGraph School',
        tabLabel: 'System feature usage analysis',
        year: '2026',
      })
    ).toBe('MindGraph School-System feature usage analysis-2026.zip')
  })
})

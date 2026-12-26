/**
 * Shared Chart.js helpers for admin token trend modals.
 */
import type { Chart as ChartInstance } from 'chart.js'

import { formatInBeijing, parseBeijingWall } from '@/utils/beijingClock'
import {
  type ChartConfiguration,
  DASHBOARD_CHART_ANIMATION,
  type TooltipItem,
  loadChartJs,
  releaseChartInstance,
} from '@/utils/lazyChartJs'

export const ADMIN_TREND_DAYS_MAP = {
  today: 1,
  week: 7,
  month: 30,
  total: 0,
} as const

/**
 * Points on a Beijing window that starts at today-minus-offset and includes today.
 * Week and month match token-stats (`today 00:00` minus 7 or 30 days). Today is that
 * calendar day only, the same cutoff as the dashboard registration card.
 */
export const ADMIN_TREND_CARD_POINTS = {
  today: 1,
  week: ADMIN_TREND_DAYS_MAP.week + 1,
  month: ADMIN_TREND_DAYS_MAP.month + 1,
} as const

export type AdminTrendPeriod = keyof typeof ADMIN_TREND_DAYS_MAP

export function sumRecentTrendPoints(points: Array<{ value?: number }>, count: number): number {
  return points.slice(-count).reduce((sum, point) => sum + (point.value ?? 0), 0)
}

export type AdminTrendChartColorScheme = 'light' | 'dark'

interface AdminTrendChartPalette {
  primaryLine: string
  primaryFill: string
  inputLine: string
  inputFill: string
  outputLine: string
  outputFill: string
  tick: string
  grid: string
  legend: string
  tooltipBg: string
  tooltipTitle: string
  tooltipBody: string
  tooltipBorder: string
}

const ADMIN_TREND_CHART_PALETTES: Record<AdminTrendChartColorScheme, AdminTrendChartPalette> = {
  light: {
    primaryLine: '#1b6be3',
    primaryFill: 'rgba(27, 107, 227, 0.14)',
    inputLine: '#0f766e',
    inputFill: 'rgba(15, 118, 110, 0.12)',
    outputLine: '#d97706',
    outputFill: 'rgba(217, 119, 6, 0.12)',
    tick: '#7a8ca6',
    grid: 'rgba(122, 140, 166, 0.22)',
    legend: '#2c4467',
    tooltipBg: 'rgba(255, 255, 255, 0.96)',
    tooltipTitle: '#1e3358',
    tooltipBody: '#2c4467',
    tooltipBorder: '#e3edfa',
  },
  dark: {
    primaryLine: '#22d3ee',
    primaryFill: 'rgba(34, 211, 238, 0.14)',
    inputLine: '#34d399',
    inputFill: 'rgba(52, 211, 153, 0.12)',
    outputLine: '#fbbf24',
    outputFill: 'rgba(251, 191, 36, 0.12)',
    tick: '#cbd5e1',
    grid: 'rgba(34, 211, 238, 0.14)',
    legend: '#e2e8f0',
    tooltipBg: 'rgba(15, 23, 42, 0.96)',
    tooltipTitle: '#f8fafc',
    tooltipBody: '#e2e8f0',
    tooltipBorder: 'rgba(34, 211, 238, 0.35)',
  },
}

export interface AdminTrendChartPoint {
  date: string
  value: number
  input?: number
  output?: number
  effective?: number
  total?: number
}

export type PlatformActivityTrendMetric = 'dau' | 'tpd' | 'tokens_per_dau' | 'effective_tpd_ratio'

export function isPlatformActivityTrendMetric(
  metric: string
): metric is PlatformActivityTrendMetric {
  return (
    metric === 'dau' ||
    metric === 'tpd' ||
    metric === 'tokens_per_dau' ||
    metric === 'effective_tpd_ratio'
  )
}

function meanRecentTrendPoints(points: Array<{ value?: number }>, count: number): number {
  const slice = points.slice(-count)
  if (slice.length === 0) {
    return 0
  }
  return slice.reduce((sum, point) => sum + (point.value ?? 0), 0) / slice.length
}

function formatRatioCard(effective: number, total: number): string {
  if (total <= 0) {
    return '—'
  }
  return `${((effective / total) * 100).toLocaleString(undefined, {
    maximumFractionDigits: 1,
    minimumFractionDigits: 0,
  })}%`
}

export function platformActivityPeriodCards(
  metric: PlatformActivityTrendMetric,
  points: AdminTrendChartPoint[]
): { today: string; week: string; month: string; total: string } {
  if (metric === 'tpd') {
    const formatWindow = (count: number | null): string => {
      const slice = count == null ? points : points.slice(-count)
      const total = slice.reduce((sum, point) => sum + (point.value ?? 0), 0)
      return formatAdminTrendNumber(total)
    }
    return {
      today: formatWindow(ADMIN_TREND_CARD_POINTS.today),
      week: formatWindow(ADMIN_TREND_CARD_POINTS.week),
      month: formatWindow(ADMIN_TREND_CARD_POINTS.month),
      total: formatWindow(null),
    }
  }

  if (metric === 'effective_tpd_ratio') {
    const formatWindow = (count: number | null): string => {
      const slice = count == null ? points : points.slice(-count)
      const effective = slice.reduce((sum, point) => sum + (point.effective ?? 0), 0)
      const total = slice.reduce((sum, point) => sum + (point.total ?? 0), 0)
      return formatRatioCard(effective, total)
    }
    return {
      today: formatWindow(ADMIN_TREND_CARD_POINTS.today),
      week: formatWindow(ADMIN_TREND_CARD_POINTS.week),
      month: formatWindow(ADMIN_TREND_CARD_POINTS.month),
      total: formatWindow(null),
    }
  }

  const formatMean = (count: number | null, digits: number): string => {
    const value =
      count == null
        ? meanRecentTrendPoints(points, points.length)
        : meanRecentTrendPoints(points, count)
    if (points.length === 0) {
      return '—'
    }
    return value.toLocaleString(undefined, {
      maximumFractionDigits: digits,
      minimumFractionDigits: 0,
    })
  }
  const digits = metric === 'tokens_per_dau' ? 1 : 0
  const todayValue = points.length ? (points[points.length - 1]?.value ?? 0) : null
  return {
    today:
      todayValue == null
        ? '—'
        : todayValue.toLocaleString(undefined, {
            maximumFractionDigits: digits,
            minimumFractionDigits: 0,
          }),
    week: formatMean(ADMIN_TREND_CARD_POINTS.week, digits),
    month: formatMean(ADMIN_TREND_CARD_POINTS.month, digits),
    total: formatMean(null, digits),
  }
}

export function formatAdminTrendNumber(num: number): string {
  if (num >= 1000000) {
    return `${(num / 1000000).toFixed(1)}M`
  }
  if (num >= 1000) {
    return `${(num / 1000).toFixed(1)}K`
  }
  return num.toLocaleString()
}

function buildAdminTrendChartLabels(rawData: AdminTrendChartPoint[], intlLocale: string): string[] {
  return rawData.map((item) => {
    const date = parseBeijingWall(item.date)
    if (!date) return item.date
    if (item.date.includes(':') && item.date.includes(' ')) {
      return formatInBeijing(date, intlLocale, {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        hour12: false,
      })
    }
    return formatInBeijing(date, intlLocale, {
      month: 'short',
      day: 'numeric',
    })
  })
}

export async function renderAdminTrendLineChart(options: {
  canvas: HTMLCanvasElement
  title: string
  rawData: AdminTrendChartPoint[]
  intlLocale: string
  inputLabel: string
  outputLabel: string
  existingInstance: ChartInstance<'line'> | null
  colorScheme?: AdminTrendChartColorScheme
  valueSuffix?: string
}): Promise<{ instance: ChartInstance<'line'> | null; hasData: boolean }> {
  const {
    canvas,
    title,
    rawData,
    intlLocale,
    inputLabel,
    outputLabel,
    existingInstance,
    colorScheme = 'light',
    valueSuffix = '',
  } = options
  const palette = ADMIN_TREND_CHART_PALETTES[colorScheme]
  releaseChartInstance(existingInstance)
  if (!canvas.isConnected) {
    return { instance: null, hasData: rawData.length > 0 }
  }
  if (rawData.length === 0) {
    return { instance: null, hasData: false }
  }

  const labels = buildAdminTrendChartLabels(rawData, intlLocale)
  const values = rawData.map((item) => item.value)
  const maxVal = Math.max(...values, 0)
  const minVal = Math.min(...values, 0)
  const range = maxVal - minVal
  const padding = range === 0 ? maxVal * 0.1 : range * 0.1
  const yMin = Math.max(0, minVal - padding)
  const yMax = maxVal + padding

  const hasInputOutput =
    rawData[0] && (rawData[0].input !== undefined || rawData[0].output !== undefined)

  const pointBorder = colorScheme === 'dark' ? '#0f172a' : '#ffffff'

  const datasets: ChartConfiguration<'line'>['data']['datasets'] = [
    {
      label: title,
      data: values,
      borderColor: palette.primaryLine,
      backgroundColor: palette.primaryFill,
      borderWidth: 2.5,
      fill: true,
      tension: 0.4,
      pointRadius: 3,
      pointHoverRadius: 6,
      pointBackgroundColor: palette.primaryLine,
      pointBorderColor: pointBorder,
      pointBorderWidth: 1.5,
    },
  ]

  if (hasInputOutput) {
    datasets.push({
      label: inputLabel,
      data: rawData.map((item) => item.input ?? 0),
      borderColor: palette.inputLine,
      backgroundColor: palette.inputFill,
      borderWidth: 2,
      fill: false,
      tension: 0.4,
      pointRadius: 2,
      pointHoverRadius: 5,
      pointBackgroundColor: palette.inputLine,
      pointBorderColor: pointBorder,
      pointBorderWidth: 1.5,
    })
    datasets.push({
      label: outputLabel,
      data: rawData.map((item) => item.output ?? 0),
      borderColor: palette.outputLine,
      backgroundColor: palette.outputFill,
      borderWidth: 2,
      fill: false,
      tension: 0.4,
      pointRadius: 2,
      pointHoverRadius: 5,
      pointBackgroundColor: palette.outputLine,
      pointBorderColor: pointBorder,
      pointBorderWidth: 1.5,
    })
  }

  const config: ChartConfiguration<'line'> = {
    type: 'line',
    data: { labels, datasets },
    options: {
      animation: DASHBOARD_CHART_ANIMATION,
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: hasInputOutput,
          position: 'top',
          labels: {
            color: palette.legend,
            font: { size: 12, weight: 600 },
            boxWidth: 14,
            boxHeight: 2,
            padding: 14,
          },
        },
        tooltip: {
          backgroundColor: palette.tooltipBg,
          titleColor: palette.tooltipTitle,
          bodyColor: palette.tooltipBody,
          borderColor: palette.tooltipBorder,
          borderWidth: 1,
          padding: 10,
          callbacks: {
            label: (ctx: TooltipItem<'line'>) =>
              `${ctx.dataset.label}: ${formatAdminTrendNumber(Number(ctx.raw))}${valueSuffix}`,
          },
        },
      },
      scales: {
        y: {
          beginAtZero: false,
          min: yMin,
          max: yMax,
          ticks: {
            color: palette.tick,
            font: { size: 11 },
            callback: (val: string | number) => formatAdminTrendNumber(Number(val)),
          },
          grid: {
            color: palette.grid,
          },
          border: {
            color: palette.grid,
          },
        },
        x: {
          ticks: {
            color: palette.tick,
            font: { size: 11 },
            maxRotation: 45,
            minRotation: 45,
          },
          grid: {
            color: palette.grid,
          },
          border: {
            color: palette.grid,
          },
        },
      },
    },
  }

  const Chart = await loadChartJs()
  if (!canvas.isConnected) {
    return { instance: null, hasData: rawData.length > 0 }
  }
  return { instance: new Chart(canvas, config), hasData: true }
}

export const ADMIN_TREND_CHART_MOUNT_DELAY_MS = 50

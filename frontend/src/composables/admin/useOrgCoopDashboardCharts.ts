/**
 * City bars and institution-type ring for the cooperation cockpit.
 */
import { type ComputedRef, type Ref, nextTick, onBeforeUnmount, watch } from 'vue'

import { BarChart, PieChart } from 'echarts/charts'
import { GraphicComponent, GridComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import type { EChartsType } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, PieChart, GraphicComponent, GridComponent, TooltipComponent, CanvasRenderer])

interface NamedValue {
  name: string
  value: number
}

const TYPE_COLORS = [
  '#22d3ee',
  '#38bdf8',
  '#818cf8',
  '#fbbf24',
  '#34d399',
  '#fb7185',
  '#a78bfa',
  '#f472b6',
]

function bindChart(el: HTMLElement | null, current: EChartsType | null): EChartsType | null {
  if (!el) {
    current?.dispose()
    return null
  }
  if (current && current.getDom() === el) {
    return current
  }
  current?.dispose()
  return echarts.init(el)
}

export function useOrgCoopDashboardCharts(options: {
  active: Ref<boolean> | ComputedRef<boolean>
  cityEl: Ref<HTMLElement | null>
  typeEl: Ref<HTMLElement | null>
  cityCounts: ComputedRef<NamedValue[]>
  typeCounts: ComputedRef<NamedValue[]>
}): void {
  let cityChart: EChartsType | null = null
  let typeChart: EChartsType | null = null
  let resizeObserver: ResizeObserver | null = null

  function axisStyle() {
    return {
      axisLabel: { color: '#93c5fd', fontSize: 11 },
      axisLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.28)' } },
      splitLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.12)' } },
    }
  }

  function renderCity(): void {
    if (!cityChart) {
      return
    }
    const rows = [...options.cityCounts.value]
      .sort(
        (left, right) => right.value - left.value || left.name.localeCompare(right.name, 'zh-CN')
      )
      .slice(0, 8)
      .reverse()
    cityChart.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'axis',
          backgroundColor: 'rgba(8, 16, 40, 0.94)',
          borderColor: 'rgba(94, 234, 212, 0.45)',
          textStyle: { color: '#e2e8f0', fontSize: 12 },
        },
        grid: { left: 56, right: 28, top: 8, bottom: 18 },
        xAxis: { type: 'value', ...axisStyle() },
        yAxis: { type: 'category', data: rows.map((row) => row.name), ...axisStyle() },
        series: [
          {
            type: 'bar',
            data: rows.map((row) => row.value),
            barWidth: 8,
            showBackground: true,
            backgroundStyle: {
              color: 'rgba(12, 36, 64, 0.92)',
              borderRadius: 8,
            },
            label: { show: true, position: 'right', color: '#e0f2fe', fontSize: 11 },
            itemStyle: {
              borderRadius: 8,
              shadowBlur: 10,
              shadowColor: 'rgba(34, 211, 238, 0.45)',
              color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
                { offset: 0, color: '#0284c7' },
                { offset: 1, color: '#67e8f9' },
              ]),
            },
          },
        ],
      },
      { notMerge: true }
    )
  }

  function renderType(): void {
    if (!typeChart) {
      return
    }
    const rows = options.typeCounts.value.filter((row) => row.value > 0)
    const total = rows.reduce((sum, row) => sum + row.value, 0)
    typeChart.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c}',
          backgroundColor: 'rgba(8, 16, 40, 0.94)',
          borderColor: 'rgba(94, 234, 212, 0.45)',
          textStyle: { color: '#e2e8f0', fontSize: 12 },
        },
        series: [
          {
            type: 'pie',
            radius: ['48%', '66%'],
            center: ['50%', '50%'],
            avoidLabelOverlap: true,
            minShowLabelAngle: 0,
            label: {
              color: '#e0f2fe',
              fontSize: 11,
              formatter: '{b} {c}',
              overflow: 'none',
            },
            labelLine: {
              length: 8,
              length2: 6,
              lineStyle: { color: 'rgba(125, 211, 252, 0.45)' },
            },
            itemStyle: {
              borderColor: '#04101f',
              borderWidth: 2,
              shadowBlur: 12,
              shadowColor: 'rgba(34, 211, 238, 0.28)',
            },
            data: rows.map((row, index) => ({
              ...row,
              itemStyle: { color: TYPE_COLORS[index % TYPE_COLORS.length] },
            })),
          },
        ],
        graphic: [
          {
            type: 'text',
            left: 'center',
            top: '46%',
            style: {
              text: String(total),
              fill: '#f8fafc',
              fontSize: 20,
              fontWeight: 700,
            },
          },
        ],
      },
      { notMerge: true }
    )
  }

  function disposeCharts(): void {
    resizeObserver?.disconnect()
    resizeObserver = null
    cityChart?.dispose()
    typeChart?.dispose()
    cityChart = null
    typeChart = null
  }

  async function initCharts(): Promise<void> {
    await nextTick()
    if (!options.cityEl.value || !options.typeEl.value) {
      await nextTick()
    }
    cityChart = bindChart(options.cityEl.value, cityChart)
    typeChart = bindChart(options.typeEl.value, typeChart)
    renderCity()
    renderType()
    resizeObserver?.disconnect()
    resizeObserver = new ResizeObserver(() => {
      cityChart?.resize()
      typeChart?.resize()
    })
    if (options.cityEl.value) {
      resizeObserver.observe(options.cityEl.value)
    }
    if (options.typeEl.value) {
      resizeObserver.observe(options.typeEl.value)
    }
  }

  watch(
    [options.active, options.cityCounts, options.typeCounts],
    ([isActive]) => {
      if (isActive) {
        void initCharts()
        return
      }
      disposeCharts()
    },
    { immediate: true, flush: 'post' }
  )

  onBeforeUnmount(() => {
    disposeCharts()
  })
}

/**
 * Province chart for the privatized-school cooperation cockpit.
 */
import { type ComputedRef, type Ref, nextTick, onBeforeUnmount, watch } from 'vue'

import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import type { EChartsType } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer])

interface NamedValue {
  name: string
  value: number
}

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
  provinceEl: Ref<HTMLElement | null>
  provinceCounts: ComputedRef<NamedValue[]>
}): void {
  let provinceChart: EChartsType | null = null
  let resizeObserver: ResizeObserver | null = null

  function axisStyle() {
    return {
      axisLabel: { color: '#93c5fd', fontSize: 11 },
      axisLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.28)' } },
      splitLine: { lineStyle: { color: 'rgba(56, 189, 248, 0.12)' } },
    }
  }

  function renderProvince(): void {
    if (!provinceChart) {
      return
    }
    const rows = options.provinceCounts.value.slice(0, 8).reverse()
    provinceChart.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: { trigger: 'axis' },
        grid: { left: 52, right: 12, top: 8, bottom: 20 },
        xAxis: { type: 'value', ...axisStyle() },
        yAxis: { type: 'category', data: rows.map((row) => row.name), ...axisStyle() },
        series: [
          {
            type: 'bar',
            data: rows.map((row) => row.value),
            barWidth: 10,
            itemStyle: { color: '#22d3ee', borderRadius: [0, 6, 6, 0] },
          },
        ],
      },
      { notMerge: true }
    )
  }

  function disposeCharts(): void {
    resizeObserver?.disconnect()
    resizeObserver = null
    provinceChart?.dispose()
    provinceChart = null
  }

  async function initCharts(): Promise<void> {
    await nextTick()
    provinceChart = bindChart(options.provinceEl.value, provinceChart)
    renderProvince()
    resizeObserver?.disconnect()
    resizeObserver = new ResizeObserver(() => {
      provinceChart?.resize()
    })
    if (options.provinceEl.value) {
      resizeObserver.observe(options.provinceEl.value)
    }
  }

  watch(
    [options.active, options.provinceCounts],
    ([isActive]) => {
      if (isActive) {
        void initCharts()
        return
      }
      disposeCharts()
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    disposeCharts()
  })
}

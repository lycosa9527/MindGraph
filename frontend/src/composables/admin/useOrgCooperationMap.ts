/**
 * China map cockpit for privatized organization distribution.
 */
import { type ComputedRef, type Ref, computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import { EffectScatterChart, MapChart, ScatterChart } from 'echarts/charts'
import { GeoComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import type { EChartsType } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

import { useLanguage } from '@/composables'

echarts.use([
  MapChart,
  ScatterChart,
  EffectScatterChart,
  GeoComponent,
  TooltipComponent,
  VisualMapComponent,
  CanvasRenderer,
])

const GEO_JSON_URL = '/data/china-geo.json'
const MAP_NAME = 'china-org-coop'

let chinaMapRegistered = false

export interface CooperationSchool {
  id: number
  name: string
  city: string
  province: string
  userCount: number
  managerCount: number
  schoolTier: string
  active: boolean
  lng: number
  lat: number
}

export interface CooperationCityGroup {
  city: string
  province: string
  count: number
  userCount: number
  lng: number
  lat: number
  schools: CooperationSchool[]
}

async function ensureChinaMapRegistered(): Promise<void> {
  if (chinaMapRegistered) {
    return
  }
  const response = await fetch(GEO_JSON_URL)
  if (!response.ok) {
    throw new Error(`Failed to load China geoJSON (${response.status})`)
  }
  const geoJson = await response.json()
  echarts.registerMap(MAP_NAME, geoJson)
  chinaMapRegistered = true
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function jitter(seed: string, amount: number): number {
  let hash = 0
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) % 997
  }
  return ((hash / 997) * 2 - 1) * amount
}

export function groupPrivatizedSchoolsByCity(schools: Record<string, unknown>[]): {
  cities: CooperationCityGroup[]
  unmatched: Record<string, unknown>[]
} {
  const groups = new Map<string, CooperationCityGroup>()
  const unmatched: Record<string, unknown>[] = []
  const coordUse = new Map<string, number>()

  for (const row of schools) {
    const city = String(row.city ?? '').trim()
    const lat = asNumber(row.city_lat)
    const lng = asNumber(row.city_lng)
    if (!city || lat == null || lng == null) {
      unmatched.push(row)
      continue
    }
    const school: CooperationSchool = {
      id: typeof row.id === 'number' ? row.id : Number(row.id) || 0,
      name: String(row.name ?? ''),
      city,
      province: String(row.city_province ?? ''),
      userCount: typeof row.user_count === 'number' ? row.user_count : 0,
      managerCount: typeof row.manager_count === 'number' ? row.manager_count : 0,
      schoolTier: String(row.school_tier ?? ''),
      active: row.is_active !== false,
      lng,
      lat,
    }
    const existing = groups.get(city)
    if (existing) {
      existing.schools.push(school)
      existing.count += 1
      existing.userCount += school.userCount
      continue
    }
    const coordKey = `${lng.toFixed(3)},${lat.toFixed(3)}`
    const used = coordUse.get(coordKey) ?? 0
    coordUse.set(coordKey, used + 1)
    const offset = used === 0 ? 0 : used
    groups.set(city, {
      city,
      province: school.province,
      count: 1,
      userCount: school.userCount,
      lng: lng + jitter(`${city}-lng`, 0.18) * offset,
      lat: lat + jitter(`${city}-lat`, 0.14) * offset,
      schools: [school],
    })
  }

  const cities = [...groups.values()].sort(
    (a, b) => b.count - a.count || a.city.localeCompare(b.city, 'zh-CN')
  )
  return { cities, unmatched }
}

export function useOrgCooperationMap(
  mapEl: Ref<HTMLElement | null>,
  schools: Ref<Record<string, unknown>[]> | ComputedRef<Record<string, unknown>[]>,
  active: Ref<boolean> | ComputedRef<boolean>
) {
  const { t } = useLanguage()
  const chart = ref<EChartsType | null>(null)
  const loadError = ref('')
  const hoveredCity = ref<CooperationCityGroup | null>(null)
  let resizeObserver: ResizeObserver | null = null

  const grouped = computed(() => groupPrivatizedSchoolsByCity(schools.value))
  const cities = computed(() => grouped.value.cities)
  const unmatched = computed(() => grouped.value.unmatched)
  const provinceCounts = computed(() => {
    const counts = new Map<string, number>()
    for (const city of cities.value) {
      if (!city.province) {
        continue
      }
      counts.set(city.province, (counts.get(city.province) ?? 0) + city.count)
    }
    return [...counts.entries()]
      .map(([name, value]) => ({ name, value }))
      .sort((a, b) => b.value - a.value || a.name.localeCompare(b.name, 'zh-CN'))
  })
  const userCount = computed(() =>
    schools.value.reduce(
      (sum, row) => sum + (typeof row.user_count === 'number' ? row.user_count : 0),
      0
    )
  )

  function tooltipHtml(group: CooperationCityGroup): string {
    const schoolsHtml = group.schools
      .slice(0, 8)
      .map((school) => `<div>${school.name} · ${school.userCount}</div>`)
      .join('')
    const extra = group.schools.length > 8 ? `<div>+${group.schools.length - 8}</div>` : ''
    const summary = t('admin.orgCoopMapCitySummary', {
      count: group.count,
      users: group.userCount,
    })
    return `<div style="min-width:160px">
      <div style="font-weight:700;margin-bottom:4px">${group.city}</div>
      <div>${summary}</div>
      ${schoolsHtml}${extra}
    </div>`
  }

  function renderChart(): void {
    const instance = chart.value
    if (!instance) {
      return
    }
    const maxProvince = Math.max(...provinceCounts.value.map((item) => item.value), 1)
    instance.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'item',
          backgroundColor: 'rgba(8, 16, 40, 0.92)',
          borderColor: 'rgba(94, 234, 212, 0.45)',
          textStyle: { color: '#e2e8f0', fontSize: 12 },
          formatter: (params: { data?: CooperationCityGroup; name?: string; value?: number }) => {
            if (params.data && 'schools' in params.data) {
              return tooltipHtml(params.data)
            }
            if (params.name) {
              return `${params.name}<br/>${t('admin.orgCoopMapProvinceCount', { count: params.value ?? 0 })}`
            }
            return ''
          },
        },
        visualMap: {
          min: 0,
          max: maxProvince,
          show: false,
          seriesIndex: 0,
          inRange: {
            color: ['#10203f', '#12355f', '#0e7490', '#22d3ee'],
          },
        },
        geo: {
          map: MAP_NAME,
          roam: true,
          zoom: 1.48,
          center: [104.2, 35.6],
          itemStyle: {
            areaColor: '#0b1730',
            borderColor: '#1d4e89',
            borderWidth: 1,
            shadowColor: 'rgba(34, 211, 238, 0.18)',
            shadowBlur: 18,
          },
          emphasis: {
            itemStyle: {
              areaColor: '#155e75',
              borderColor: '#67e8f9',
            },
            label: { show: false },
          },
        },
        series: [
          {
            name: 'provinces',
            type: 'map',
            map: MAP_NAME,
            geoIndex: 0,
            data: provinceCounts.value,
          },
          {
            name: 'cities',
            type: 'effectScatter',
            coordinateSystem: 'geo',
            zlevel: 2,
            rippleEffect: { brushType: 'stroke', scale: 3.2, period: 3.4 },
            symbolSize: (value: number[]) => 10 + Math.min(18, (value[2] ?? 1) * 3),
            itemStyle: {
              color: '#67e8f9',
              shadowBlur: 18,
              shadowColor: 'rgba(103, 232, 249, 0.9)',
            },
            data: cities.value.map((city) => ({
              ...city,
              name: city.city,
              value: [city.lng, city.lat, city.count],
            })),
          },
        ],
      },
      { notMerge: true }
    )
  }

  async function initChart(): Promise<void> {
    loadError.value = ''
    try {
      await ensureChinaMapRegistered()
      await nextTick()
      const el = mapEl.value
      if (!el) {
        return
      }
      chart.value?.dispose()
      chart.value = echarts.init(el)
      chart.value.on('mouseover', (params) => {
        const data = params.data as CooperationCityGroup | undefined
        hoveredCity.value = data && Array.isArray(data.schools) ? data : null
      })
      chart.value.on('mouseout', () => {
        hoveredCity.value = null
      })
      renderChart()
      resizeObserver?.disconnect()
      resizeObserver = new ResizeObserver(() => {
        chart.value?.resize()
      })
      resizeObserver.observe(el)
    } catch (error) {
      loadError.value = error instanceof Error ? error.message : 'map'
    }
  }

  function disposeChart(): void {
    resizeObserver?.disconnect()
    resizeObserver = null
    chart.value?.dispose()
    chart.value = null
    hoveredCity.value = null
  }

  watch(
    [active, schools],
    ([isActive]) => {
      if (isActive) {
        void initChart()
        return
      }
      disposeChart()
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    disposeChart()
  })

  return {
    loadError,
    hoveredCity,
    cities,
    unmatched,
    provinceCounts,
    userCount,
  }
}

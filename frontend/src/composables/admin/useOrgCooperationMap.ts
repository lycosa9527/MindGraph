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
import {
  ORG_INSTITUTION_TYPE_LABEL_KEYS,
  isOrgInstitutionType,
} from '@/constants/orgInstitutionType'

echarts.use([
  MapChart,
  EffectScatterChart,
  ScatterChart,
  GeoComponent,
  TooltipComponent,
  VisualMapComponent,
  CanvasRenderer,
])

const GEO_JSON_URL = '/data/china-geo.json'
const MAP_NAME = 'china-org-coop'
const DEFAULT_ZOOM = 1.48
const DEFAULT_CENTER: [number, number] = [104.2, 35.6]

const GEO_PROVINCE_NAME: Record<string, string> = {
  北京: '北京市',
  天津: '天津市',
  上海: '上海市',
  重庆: '重庆市',
  内蒙古: '内蒙古自治区',
  广西: '广西壮族自治区',
  西藏: '西藏自治区',
  宁夏: '宁夏回族自治区',
  新疆: '新疆维吾尔自治区',
  香港: '香港特别行政区',
  澳门: '澳门特别行政区',
  台湾: '台湾省',
}

/** Map catalog province names onto china-geo.json feature names. */
export function toChinaGeoProvinceName(province: string): string {
  const trimmed = province.trim()
  if (!trimmed) {
    return ''
  }
  const mapped = GEO_PROVINCE_NAME[trimmed]
  if (mapped) {
    return mapped
  }
  if (
    trimmed.endsWith('省') ||
    trimmed.endsWith('市') ||
    trimmed.endsWith('自治区') ||
    trimmed.endsWith('特别行政区')
  ) {
    return trimmed
  }
  return `${trimmed}省`
}

function shortProvinceLabel(name: string): string {
  return name.replace(/维吾尔自治区|壮族自治区|回族自治区|特别行政区|自治区|省|市$/u, '')
}

function cityPinSize(count: number, active: boolean): number {
  return (active ? 6 : 0) + 22 + Math.min(26, Math.max(0, count - 1) * 6)
}

const CITY_PIN_SYMBOL =
  'image://data:image/svg+xml;charset=UTF-8,' +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 64">
      <defs>
        <linearGradient id="pin" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#ffd978"/>
          <stop offset="55%" stop-color="#f5b942"/>
          <stop offset="100%" stop-color="#ea8a12"/>
        </linearGradient>
      </defs>
      <path fill="url(#pin)" d="M24 1.8c-10.7 0-19.4 8.6-19.4 19.3 0 13.6 17.2 38.6 18.6 40.6a1 1 0 0 0 1.6 0C26.2 59.7 43.4 34.7 43.4 21.1 43.4 10.4 34.7 1.8 24 1.8z"/>
      <circle cx="24" cy="21.2" r="7.4" fill="#fffaf0"/>
    </svg>`
  )

let chinaMapRegistered = false

export interface CooperationSchool {
  id: number
  name: string
  city: string
  province: string
  userCount: number
  managerCount: number
  schoolTier: string
  institutionType: string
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
      institutionType: String(row.institution_type ?? ''),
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

  function schoolTypeLabel(raw: string): string {
    return isOrgInstitutionType(raw)
      ? t(ORG_INSTITUTION_TYPE_LABEL_KEYS[raw])
      : t('admin.orgInstitutionTypeUnknown')
  }

  function escapeHtml(value: string): string {
    return value
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
  }

  function tooltipHtml(group: CooperationCityGroup): string {
    const schoolsHtml = group.schools
      .slice(0, 8)
      .map((school) => {
        const name = escapeHtml(school.name)
        const type = escapeHtml(schoolTypeLabel(school.institutionType))
        return `<div>${name} · ${type}</div>`
      })
      .join('')
    const extra = group.schools.length > 8 ? `<div>+${group.schools.length - 8}</div>` : ''
    return `<div style="min-width:148px">
      ${schoolsHtml}${extra}
    </div>`
  }

  function cityRippleData(): Array<Record<string, unknown>> {
    const activeCity = hoveredCity.value?.city ?? ''
    return cities.value.map((city) => {
      const active = city.city === activeCity
      const size = cityPinSize(city.count, active)
      return {
        ...city,
        name: city.city,
        value: [city.lng, city.lat, city.count],
        symbolSize: Math.max(8, Math.round(size * 0.28)),
        itemStyle: {
          color: active ? '#fde68a' : '#f5b942',
          shadowBlur: active ? 18 : 10,
          shadowColor: 'rgba(251, 191, 36, 0.85)',
        },
      }
    })
  }

  function cityPinData(): Array<Record<string, unknown>> {
    const activeCity = hoveredCity.value?.city ?? ''
    return cities.value.map((city) => {
      const active = city.city === activeCity
      const size = cityPinSize(city.count, active)
      return {
        ...city,
        name: city.city,
        value: [city.lng, city.lat, city.count],
        symbolSize: [Math.round(size * 0.72), size],
        label: {
          color: active ? '#fde68a' : '#e0f2fe',
          fontWeight: active ? 700 : 400,
        },
      }
    })
  }

  function currentGeoView(): { zoom: number; center: [number, number] } {
    const instance = chart.value
    if (!instance) {
      return { zoom: DEFAULT_ZOOM, center: DEFAULT_CENTER }
    }
    const option = instance.getOption() as
      | {
          geo?: Array<{ zoom?: number; center?: number[] }>
        }
      | undefined
    const geo = option?.geo?.[0]
    const center = geo?.center
    return {
      zoom: typeof geo?.zoom === 'number' ? geo.zoom : DEFAULT_ZOOM,
      center:
        Array.isArray(center) && center.length >= 2
          ? [Number(center[0]), Number(center[1])]
          : DEFAULT_CENTER,
    }
  }

  function renderChart(): void {
    const instance = chart.value
    if (!instance) {
      return
    }
    const provinceValues = provinceCounts.value.map((item) => item.value)
    const maxProvince = provinceValues.length ? Math.max(...provinceValues) : 1
    const minProvince = provinceValues.length ? Math.min(...provinceValues) : 0
    const visualMax = maxProvince === minProvince ? minProvince + 1 : maxProvince
    const litProvinces = new Set(
      provinceCounts.value.map((item) => toChinaGeoProvinceName(item.name)).filter(Boolean)
    )
    const view = currentGeoView()
    instance.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'item',
          confine: true,
          enterable: false,
          backgroundColor: 'rgba(8, 16, 40, 0.94)',
          borderColor: 'rgba(94, 234, 212, 0.45)',
          textStyle: { color: '#e2e8f0', fontSize: 12 },
          extraCssText:
            'border-radius:6px;box-shadow:0 0 16px rgba(34,211,238,0.22);padding:8px 10px;',
          formatter: (params: { data?: CooperationCityGroup; name?: string; value?: number }) => {
            if (params.data && 'schools' in params.data) {
              return tooltipHtml(params.data)
            }
            if (params.name) {
              return `${escapeHtml(params.name)}<br/>${t('admin.orgCoopMapProvinceCount', { count: params.value ?? 0 })}`
            }
            return ''
          },
        },
        visualMap: {
          min: minProvince,
          max: visualMax,
          show: false,
          seriesIndex: 0,
          inRange: {
            color: ['#0f4f7a', '#1780a8', '#22c3e6', '#5cecff'],
          },
        },
        geo: {
          map: MAP_NAME,
          roam: true,
          zoom: view.zoom,
          center: view.center,
          itemStyle: {
            areaColor: '#07182c',
            borderColor: '#1b4f78',
            borderWidth: 0.8,
            shadowColor: 'rgba(70, 230, 255, 0.55)',
            shadowBlur: 18,
          },
          emphasis: {
            itemStyle: {
              areaColor: '#1a7ea3',
              borderColor: '#b8fbff',
              borderWidth: 1.4,
              shadowBlur: 26,
              shadowColor: 'rgba(125, 249, 255, 0.8)',
            },
            label: { show: true, color: '#e0f2fe', fontSize: 11 },
          },
          label: { show: false },
        },
        series: [
          {
            name: 'provinces',
            type: 'map',
            map: MAP_NAME,
            geoIndex: 0,
            data: provinceCounts.value.map((item) => ({
              name: toChinaGeoProvinceName(item.name),
              value: item.value,
            })),
            itemStyle: {
              borderColor: '#7df6ff',
              borderWidth: 1.1,
              shadowColor: 'rgba(80, 230, 255, 0.7)',
              shadowBlur: 16,
            },
            label: {
              show: true,
              color: '#d7f8ff',
              fontSize: 10,
              formatter: (params: { name?: string }) =>
                litProvinces.has(params.name ?? '')
                  ? shortProvinceLabel(String(params.name ?? ''))
                  : '',
            },
          },
          {
            name: 'city-ripples',
            type: 'effectScatter',
            coordinateSystem: 'geo',
            zlevel: 2,
            symbol: 'circle',
            rippleEffect: { brushType: 'stroke', scale: 4.4, period: 2.6, number: 3 },
            itemStyle: {
              color: '#f5b942',
              shadowBlur: 12,
              shadowColor: 'rgba(251, 191, 36, 0.9)',
            },
            data: cityRippleData(),
          },
          {
            name: 'cities',
            type: 'scatter',
            coordinateSystem: 'geo',
            zlevel: 3,
            symbol: CITY_PIN_SYMBOL,
            symbolOffset: [0, '-50%'],
            label: {
              show: true,
              formatter: '{b}',
              color: '#e0f2fe',
              fontSize: 10,
              position: 'right',
            },
            emphasis: {
              scale: 1.12,
              label: { show: true, color: '#fff7ed' },
            },
            data: cityPinData(),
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
      let el = mapEl.value
      if (!el) {
        await nextTick()
        el = mapEl.value
      }
      if (!el) {
        throw new Error('map')
      }
      chart.value?.dispose()
      chart.value = echarts.init(el)
      chart.value.on('mouseover', (params) => {
        const data = params.data as CooperationCityGroup | undefined
        if (data && Array.isArray(data.schools)) {
          hoveredCity.value = data
        }
      })
      chart.value.on('click', (params) => {
        const data = params.data as CooperationCityGroup | undefined
        if (data && Array.isArray(data.schools)) {
          hoveredCity.value = data
        }
      })
      chart.value.on('mouseout', (params) => {
        const data = params.data as CooperationCityGroup | undefined
        if (data && Array.isArray(data.schools)) {
          hoveredCity.value = null
        }
      })
      chart.value.on('globalout', () => {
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
    { immediate: true, flush: 'post' }
  )

  watch(hoveredCity, () => {
    if (!active.value || !chart.value) {
      return
    }
    chart.value.setOption(
      {
        series: [{}, { data: cityRippleData() }, { data: cityPinData() }],
      },
      { notMerge: false }
    )
  })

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

<script setup lang="ts">
/**
 * Full-screen China map cockpit for privatized organization distribution.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import {
  Building2,
  ChartColumn,
  ChartPie,
  MapPinned,
  Maximize2,
  Minimize2,
  Map as ProvinceMap,
  RefreshCw,
  Users,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import { useOrgCoopDashboardCharts } from '@/composables/admin/useOrgCoopDashboardCharts'
import { useOrgCooperationMap } from '@/composables/admin/useOrgCooperationMap'
import {
  ORG_INSTITUTION_TYPE_LABEL_KEYS,
  isOrgInstitutionType,
} from '@/constants/orgInstitutionType'
import '@/styles/admin-org-coop-cockpit.css'
import { beijingDateKey } from '@/utils/beijingClock'

const props = defineProps<{
  modelValue: boolean
  schools: Record<string, unknown>[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'openOrg', row: Record<string, unknown>): void
}>()

const { t } = useLanguage()
const mapEl = ref<HTMLElement | null>(null)
const cityChartEl = ref<HTMLElement | null>(null)
const typeChartEl = ref<HTMLElement | null>(null)
const schoolsRef = computed(() => props.schools)
const active = computed(() => props.modelValue)
const mapFullscreen = ref(false)

const { loadError, hoveredCity, cities, unmatched, provinceCounts, userCount } =
  useOrgCooperationMap(mapEl, schoolsRef, active)

const provinceCount = computed(() => provinceCounts.value.length)
const cityCount = computed(() => cities.value.length)
const schoolCount = computed(() => props.schools.length)
const todayLabel = computed(() => beijingDateKey())
const schoolRoster = computed(() =>
  [...props.schools].sort((left, right) =>
    String(left.name ?? '').localeCompare(String(right.name ?? ''), 'zh-CN')
  )
)
const cityCounts = computed(() =>
  cities.value.map((city) => ({ name: city.city, value: city.count }))
)
const typeCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const row of props.schools) {
    const raw = row.institution_type
    const key = isOrgInstitutionType(raw)
      ? t(ORG_INSTITUTION_TYPE_LABEL_KEYS[raw])
      : t('admin.orgInstitutionTypeUnknown')
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return [...counts.entries()]
    .map(([name, value]) => ({ name, value }))
    .sort((left, right) => right.value - left.value || left.name.localeCompare(right.name, 'zh-CN'))
})

useOrgCoopDashboardCharts({
  active,
  cityEl: cityChartEl,
  typeEl: typeChartEl,
  cityCounts,
  typeCounts,
})

function close(): void {
  mapFullscreen.value = false
  emit('update:modelValue', false)
}

function toggleMapFullscreen(): void {
  mapFullscreen.value = !mapFullscreen.value
}

function onCockpitKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape' || !mapFullscreen.value) {
    return
  }
  event.preventDefault()
  event.stopPropagation()
  mapFullscreen.value = false
}

function onOpenSchool(schoolId: number): void {
  const row = props.schools.find((item) => item.id === schoolId)
  if (row) {
    emit('openOrg', row)
  }
}

function schoolCity(row: Record<string, unknown>): string {
  const city = String(row.city ?? '').trim()
  return city || t('admin.orgCoopMapUnmatched')
}

function schoolType(row: Record<string, unknown>): string {
  return schoolTypeLabel(row.institution_type)
}

function schoolTypeLabel(raw: unknown): string {
  return isOrgInstitutionType(raw)
    ? t(ORG_INSTITUTION_TYPE_LABEL_KEYS[raw])
    : t('admin.orgInstitutionTypeUnknown')
}

function rosterId(row: Record<string, unknown>): number {
  return typeof row.id === 'number' ? row.id : Number(row.id) || 0
}

function isCityHighlighted(row: Record<string, unknown>): boolean {
  return Boolean(hoveredCity.value && String(row.city ?? '') === hoveredCity.value.city)
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      window.addEventListener('keydown', onCockpitKeydown)
      return
    }
    mapFullscreen.value = false
    window.removeEventListener('keydown', onCockpitKeydown)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onCockpitKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="modelValue"
      class="org-coop-cockpit"
      :class="{ 'org-coop-cockpit--map-full': mapFullscreen }"
      role="dialog"
      aria-modal="true"
    >
      <div class="org-coop-cockpit__scan" />
      <header class="org-coop-cockpit__header">
        <div class="org-coop-cockpit__meta">
          <span>{{ todayLabel }}</span>
        </div>
        <div class="org-coop-cockpit__heading">
          <svg
            class="org-coop-cockpit__wing org-coop-cockpit__wing--left"
            viewBox="0 0 220 78"
            aria-hidden="true"
          >
            <defs>
              <linearGradient
                id="org-coop-wing-bar-left"
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop
                  offset="0%"
                  stop-color="#7dd3fc"
                  stop-opacity="0.95"
                />
                <stop
                  offset="100%"
                  stop-color="#0369a1"
                  stop-opacity="0.35"
                />
              </linearGradient>
            </defs>
            <polygon
              points="18,22 30,22 16,64 4,64"
              fill="url(#org-coop-wing-bar-left)"
            />
            <polygon
              points="36,22 48,22 34,64 22,64"
              fill="url(#org-coop-wing-bar-left)"
            />
            <polygon
              points="54,22 66,22 52,64 40,64"
              fill="url(#org-coop-wing-bar-left)"
            />
            <polygon
              points="72,22 84,22 70,64 58,64"
              fill="url(#org-coop-wing-bar-left)"
            />
            <polyline
              points="96,30 148,30 176,54 220,54"
              fill="none"
              stroke="#7dd3fc"
              stroke-width="1.4"
            />
            <circle
              cx="148"
              cy="30"
              r="2.2"
              fill="#e0f2fe"
            />
          </svg>
          <div class="org-coop-cockpit__banner">
            <svg
              class="org-coop-cockpit__banner-shape"
              viewBox="0 0 560 86"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <polygon
                points="26,1 534,1 559,85 1,85"
                fill="rgba(6, 24, 46, 0.92)"
                stroke="#7dd3fc"
                stroke-width="1.4"
              />
              <polyline
                points="40,8 520,8"
                fill="none"
                stroke="rgba(186, 230, 253, 0.35)"
                stroke-width="1"
              />
            </svg>
            <h2 class="org-coop-cockpit__title">
              <I18nText
                k="admin.orgCoopMapTitle"
                primary-only
                align="center"
              />
            </h2>
            <p class="org-coop-cockpit__subtitle">
              <i />
              <b />
              <I18nText
                k="admin.orgCoopMapSubtitle"
                primary-only
                align="center"
              />
              <b />
              <i />
            </p>
          </div>
          <svg
            class="org-coop-cockpit__wing org-coop-cockpit__wing--right"
            viewBox="0 0 220 78"
            aria-hidden="true"
          >
            <defs>
              <linearGradient
                id="org-coop-wing-bar-right"
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop
                  offset="0%"
                  stop-color="#7dd3fc"
                  stop-opacity="0.95"
                />
                <stop
                  offset="100%"
                  stop-color="#0369a1"
                  stop-opacity="0.35"
                />
              </linearGradient>
            </defs>
            <polyline
              points="0,54 44,54 72,30 124,30"
              fill="none"
              stroke="#7dd3fc"
              stroke-width="1.4"
            />
            <circle
              cx="72"
              cy="30"
              r="2.2"
              fill="#e0f2fe"
            />
            <polygon
              points="136,22 148,22 162,64 150,64"
              fill="url(#org-coop-wing-bar-right)"
            />
            <polygon
              points="154,22 166,22 180,64 168,64"
              fill="url(#org-coop-wing-bar-right)"
            />
            <polygon
              points="172,22 184,22 198,64 186,64"
              fill="url(#org-coop-wing-bar-right)"
            />
            <polygon
              points="190,22 202,22 216,64 204,64"
              fill="url(#org-coop-wing-bar-right)"
            />
          </svg>
        </div>
        <div class="org-coop-cockpit__header-actions">
          <span class="org-coop-cockpit__live">
            <RefreshCw :size="14" />
            <I18nText
              k="admin.orgCoopMapLive"
              primary-only
            />
          </span>
          <button
            type="button"
            class="org-coop-cockpit__close"
            :aria-label="t('admin.orgCoopMapClose')"
            @click="close"
          >
            <X :size="18" />
          </button>
        </div>
      </header>

      <aside class="org-coop-cockpit__panel org-coop-cockpit__panel--left">
        <section class="org-coop-cockpit__kpis">
          <article>
            <span class="org-coop-cockpit__kpi-icon"><Building2 :size="18" /></span>
            <span
              ><I18nText
                k="admin.orgCoopMapOrgCount"
                primary-only
            /></span>
            <strong>{{ schoolCount }}</strong>
          </article>
          <article>
            <span class="org-coop-cockpit__kpi-icon"><ProvinceMap :size="18" /></span>
            <span
              ><I18nText
                k="admin.orgCoopMapProvinceKpi"
                primary-only
            /></span>
            <strong>{{ provinceCount }}</strong>
          </article>
          <article>
            <span class="org-coop-cockpit__kpi-icon"><MapPinned :size="18" /></span>
            <span
              ><I18nText
                k="admin.orgCoopMapCityKpi"
                primary-only
            /></span>
            <strong>{{ cityCount }}</strong>
          </article>
          <article>
            <span class="org-coop-cockpit__kpi-icon"><Users :size="18" /></span>
            <span
              ><I18nText
                k="admin.orgCoopMapUserTotal"
                primary-only
            /></span>
            <strong>{{ userCount }}</strong>
          </article>
        </section>

        <section class="org-coop-cockpit__card">
          <h3>
            <Building2 :size="14" />
            <I18nText
              k="admin.orgCoopMapRoster"
              primary-only
            />
          </h3>
          <ul class="org-coop-cockpit__roster">
            <li
              v-for="row in schoolRoster"
              :key="String(row.id)"
            >
              <button
                type="button"
                class="org-coop-cockpit__school"
                :class="{ 'is-active': isCityHighlighted(row) }"
                @click="onOpenSchool(rosterId(row))"
              >
                <span>{{ row.name }}</span>
                <small>{{ schoolCity(row) }} · {{ schoolType(row) }}</small>
              </button>
            </li>
          </ul>
          <div
            v-if="unmatched.length"
            class="org-coop-cockpit__unmatched"
          >
            <h4>
              <I18nText
                k="admin.orgCoopMapUnmatched"
                primary-only
              />
            </h4>
            <p
              v-for="row in unmatched"
              :key="String(row.id)"
            >
              {{ row.name }}
            </p>
          </div>
        </section>
      </aside>

      <div class="org-coop-cockpit__stage">
        <div
          ref="mapEl"
          class="org-coop-cockpit__map"
        />
        <button
          type="button"
          class="org-coop-cockpit__map-full"
          :aria-label="
            t(mapFullscreen ? 'admin.orgCoopMapExitFullscreen' : 'admin.orgCoopMapFullscreen')
          "
          @click="toggleMapFullscreen"
        >
          <Minimize2
            v-if="mapFullscreen"
            :size="16"
          />
          <Maximize2
            v-else
            :size="16"
          />
        </button>
        <ul class="org-coop-cockpit__legend">
          <li>
            <i class="is-region" />
            <I18nText
              k="admin.orgCoopMapLegendProvince"
              primary-only
            />
          </li>
          <li>
            <i class="is-city" />
            <I18nText
              k="admin.orgCoopMapLegendCity"
              primary-only
            />
          </li>
          <li>
            <i class="is-hot" />
            <I18nText
              k="admin.orgCoopMapLegendActive"
              primary-only
            />
          </li>
        </ul>
        <p
          v-if="loadError"
          class="org-coop-cockpit__error"
        >
          <I18nText
            k="admin.orgCoopMapLoadError"
            primary-only
          />
        </p>
      </div>

      <aside class="org-coop-cockpit__panel org-coop-cockpit__panel--right">
        <section class="org-coop-cockpit__card org-coop-cockpit__chart-card">
          <h3>
            <ChartColumn :size="14" />
            <I18nText
              k="admin.orgCoopMapCityDist"
              primary-only
            />
          </h3>
          <div
            ref="cityChartEl"
            class="org-coop-cockpit__chart"
          />
        </section>
        <section class="org-coop-cockpit__card org-coop-cockpit__chart-card">
          <h3>
            <ChartPie :size="14" />
            <I18nText
              k="admin.orgCoopMapTypeDist"
              primary-only
            />
          </h3>
          <div
            ref="typeChartEl"
            class="org-coop-cockpit__chart"
          />
        </section>
      </aside>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
/**
 * Full-screen China map cockpit for privatized organization distribution.
 */
import { computed, ref } from 'vue'

import { X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import { useOrgCoopDashboardCharts } from '@/composables/admin/useOrgCoopDashboardCharts'
import {
  type CooperationCityGroup,
  useOrgCooperationMap,
} from '@/composables/admin/useOrgCooperationMap'
import '@/styles/admin-org-coop-cockpit.css'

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
const provinceChartEl = ref<HTMLElement | null>(null)
const schoolsRef = computed(() => props.schools)
const active = computed(() => props.modelValue)

const { loadError, hoveredCity, cities, unmatched, provinceCounts, userCount } =
  useOrgCooperationMap(mapEl, schoolsRef, active)

useOrgCoopDashboardCharts({
  active,
  provinceEl: provinceChartEl,
  provinceCounts,
})

const provinceCount = computed(() => provinceCounts.value.length)
const cityCount = computed(() => cities.value.length)
const schoolCount = computed(() => props.schools.length)
const schoolRoster = computed(() =>
  [...props.schools].sort((left, right) =>
    String(left.name ?? '').localeCompare(String(right.name ?? ''), 'zh-CN')
  )
)

function close(): void {
  emit('update:modelValue', false)
}

function selectCity(city: CooperationCityGroup): void {
  hoveredCity.value = city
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

function rosterId(row: Record<string, unknown>): number {
  return typeof row.id === 'number' ? row.id : Number(row.id) || 0
}

function isCityHighlighted(row: Record<string, unknown>): boolean {
  return Boolean(hoveredCity.value && String(row.city ?? '') === hoveredCity.value.city)
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="modelValue"
      class="org-coop-cockpit"
      role="dialog"
      aria-modal="true"
    >
      <div class="org-coop-cockpit__scan" />
      <header class="org-coop-cockpit__header">
        <div>
          <p class="org-coop-cockpit__eyebrow">
            <I18nText k="admin.orgCoopMapEyebrow" />
          </p>
          <h2 class="org-coop-cockpit__title">
            <I18nText k="admin.orgCoopMapTitle" />
          </h2>
        </div>
        <button
          type="button"
          class="org-coop-cockpit__close"
          :aria-label="t('admin.orgCoopMapClose')"
          @click="close"
        >
          <X :size="18" />
        </button>
      </header>

      <aside class="org-coop-cockpit__panel org-coop-cockpit__panel--left">
        <section class="org-coop-cockpit__kpis">
          <article>
            <span><I18nText k="admin.orgPrivatizedCountKpi" /></span>
            <strong>{{ schoolCount }}</strong>
          </article>
          <article>
            <span><I18nText k="admin.orgCoopMapCities" /></span>
            <strong>{{ cityCount }}</strong>
          </article>
          <article>
            <span><I18nText k="admin.orgCoopMapProvinces" /></span>
            <strong>{{ provinceCount }}</strong>
          </article>
          <article>
            <span><I18nText k="admin.orgCoopMapUsers" /></span>
            <strong>{{ userCount }}</strong>
          </article>
        </section>

        <h3><I18nText k="admin.orgCoopMapSchoolList" /></h3>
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
              <small>{{ schoolCity(row) }}</small>
            </button>
          </li>
        </ul>
        <div
          v-if="unmatched.length"
          class="org-coop-cockpit__unmatched"
        >
          <h4><I18nText k="admin.orgCoopMapUnmatched" /></h4>
          <p
            v-for="row in unmatched"
            :key="String(row.id)"
          >
            {{ row.name }}
          </p>
        </div>
      </aside>

      <div class="org-coop-cockpit__stage">
        <div
          ref="mapEl"
          class="org-coop-cockpit__map"
        />
        <p
          v-if="loadError"
          class="org-coop-cockpit__error"
        >
          <I18nText k="admin.orgCoopMapLoadError" />
        </p>
      </div>

      <aside class="org-coop-cockpit__panel org-coop-cockpit__panel--right">
        <h3><I18nText k="admin.orgCoopMapCityDist" /></h3>
        <ul class="org-coop-cockpit__rank">
          <li
            v-for="city in cities"
            :key="city.city"
          >
            <button
              type="button"
              :class="{ 'is-active': hoveredCity?.city === city.city }"
              @click="selectCity(city)"
            >
              <span>{{ city.city }} · {{ city.province }}</span>
              <strong>{{ city.count }}</strong>
            </button>
          </li>
        </ul>
        <div
          v-if="hoveredCity"
          class="org-coop-cockpit__detail"
        >
          <h4>{{ hoveredCity.city }}</h4>
          <p>
            <I18nText
              k="admin.orgCoopMapCitySummary"
              :params="{
                count: hoveredCity.count,
                users: hoveredCity.userCount,
              }"
            />
          </p>
          <button
            v-for="school in hoveredCity.schools"
            :key="school.id"
            type="button"
            class="org-coop-cockpit__school"
            @click="onOpenSchool(school.id)"
          >
            <span>{{ school.name }}</span>
            <small><I18nText k="admin.usersCount" /> {{ school.userCount }}</small>
          </button>
        </div>
        <article class="org-coop-cockpit__chart-card">
          <h3><I18nText k="admin.orgCoopMapProvinceRank" /></h3>
          <div
            ref="provinceChartEl"
            class="org-coop-cockpit__chart"
          />
        </article>
      </aside>
    </div>
  </Teleport>
</template>

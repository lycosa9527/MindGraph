<script setup lang="ts">
/**
 * Lists organizations that are already privatized.
 */
import { computed, ref } from 'vue'

import { Handshake } from '@lucide/vue'

import AdminOrgCooperationMapDialog from '@/components/admin/AdminOrgCooperationMapDialog.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage } from '@/composables'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import '@/styles/admin-schools-swiss.css'

const props = defineProps<{
  modelValue: boolean
  schools: Record<string, unknown>[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'openOrg', row: Record<string, unknown>): void
}>()

const { t } = useLanguage()
const { can } = useAdminAccess()

const isVisible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})
const mapVisible = ref(false)
const canViewCoopMap = computed(() => can('scope.global'))

function openCoopMap(): void {
  if (!canViewCoopMap.value) {
    return
  }
  mapVisible.value = true
}

function orgName(row: Record<string, unknown>): string {
  return String(row.name ?? '')
}

function userCount(row: Record<string, unknown>): number {
  const count = row.user_count
  return typeof count === 'number' ? count : 0
}

function onOpenOrg(row: Record<string, unknown>): void {
  emit('openOrg', row)
}
</script>

<template>
  <SwissGlassDialog
    v-model="isVisible"
    :ribbon="t('swissGlass.hero.adminPrivatizedOrgs.ribbon')"
    ribbon-key="swissGlass.hero.adminPrivatizedOrgs.ribbon"
    :title="t('swissGlass.hero.adminPrivatizedOrgs.title')"
    title-key="swissGlass.hero.adminPrivatizedOrgs.title"
    :line1="t('swissGlass.hero.adminPrivatizedOrgs.line1')"
    line1-key="swissGlass.hero.adminPrivatizedOrgs.line1"
    :icon="Handshake"
    width="min(720px, 94vw)"
    dialog-class="admin-privatized-schools-dialog"
  >
    <div class="admin-schools-tab">
      <div
        v-if="canViewCoopMap"
        class="admin-privatized-schools-toolbar"
      >
        <el-button
          class="admin-swiss-btn admin-swiss-btn--primary"
          @click="openCoopMap"
        >
          <I18nText k="admin.orgCoopMapOpen" />
        </el-button>
      </div>
      <p
        v-if="schools.length === 0"
        class="admin-privatized-schools-empty"
      >
        <I18nText k="admin.orgPrivatizedListEmpty" />
      </p>
      <el-table
        v-else
        :data="schools"
        row-key="id"
        class="admin-schools-table w-full"
        stripe
        size="small"
        max-height="420"
      >
        <el-table-column
          min-width="180"
          show-overflow-tooltip
        >
          <template #header>
            <I18nText k="admin.organizationName" />
          </template>
          <template #default="{ row }">
            <button
              type="button"
              class="admin-schools-link text-left max-w-full truncate"
              @click="onOpenOrg(row)"
            >
              {{ orgName(row) }}
            </button>
          </template>
        </el-table-column>
        <el-table-column
          min-width="80"
          align="center"
          header-align="center"
        >
          <template #header>
            <I18nText k="admin.orgCityLabel" />
          </template>
          <template #default="{ row }">
            <span class="text-[#2c4467]">{{ row.city || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="80"
          align="center"
          header-align="center"
        >
          <template #header>
            <I18nText k="admin.status" />
          </template>
          <template #default="{ row }">
            <span
              class="admin-schools-status"
              :class="row.is_active ? 'admin-schools-status--on' : 'admin-schools-status--off'"
            >
              <I18nText
                v-if="row.is_active"
                k="admin.enabled"
              /><I18nText
                v-else
                k="admin.disabled"
              />
            </span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="72"
          align="center"
          header-align="center"
        >
          <template #header>
            <I18nText k="admin.usersCount" />
          </template>
          <template #default="{ row }">
            <span class="tabular-nums text-[#2c4467]">{{ userCount(row) }}</span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </SwissGlassDialog>
  <AdminOrgCooperationMapDialog
    v-if="canViewCoopMap"
    v-model="mapVisible"
    :schools="schools"
    @open-org="onOpenOrg"
  />
</template>

<style scoped>
.admin-privatized-schools-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 0.75rem;
}

.admin-privatized-schools-empty {
  margin: 0;
  padding: 1.5rem 0.5rem;
  text-align: center;
  font-size: 0.875rem;
  color: #7a8ca6;
}
</style>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

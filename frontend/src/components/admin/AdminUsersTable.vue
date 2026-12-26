<script setup lang="ts">
/**
 * Shared user-management table (global admin + school-scoped list).
 */
import { computed } from 'vue'

import { CaretBottom, CaretTop, Edit, Loading } from '@element-plus/icons-vue'

import { useLanguage } from '@/composables'
import { formatBeijingDateTime } from '@/utils/formatBeijingDateTime'
import { schoolTierFromUserRow, userRolePillView } from '@/utils/userRoleDisplay'

const props = withDefaults(
  defineProps<{
    users: Record<string, unknown>[]
    isLoading: boolean
    showSchoolColumn?: boolean
    linkNameAndTokens?: boolean
    readOnly?: boolean
    allowRegionalBindingEdit?: boolean
    createdAtSort?: 'asc' | 'desc' | ''
  }>(),
  {
    showSchoolColumn: true,
    linkNameAndTokens: true,
    readOnly: false,
    allowRegionalBindingEdit: false,
    createdAtSort: '',
  }
)

function canEditRow(row: Record<string, unknown>): boolean {
  if (!props.readOnly) {
    return true
  }
  return props.allowRegionalBindingEdit && row.role === 'regional_expert'
}

const emit = defineEmits<{
  edit: [row: Record<string, unknown>]
  openTrend: [row: Record<string, unknown>]
  sortCreatedAt: [order: 'asc' | 'desc']
}>()

const { t, isZh } = useLanguage()

const dateTimeLocale = computed(() => (isZh.value ? 'zh-CN' : 'en-US'))

function formatNumber(num: number): string {
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K'
  return num.toLocaleString()
}

function tokenTotal(row: Record<string, unknown>): number {
  const stats = row.token_stats as { total_tokens?: number } | undefined
  return stats?.total_tokens ?? 0
}

function diagramRemaining(row: Record<string, unknown>): string {
  const max = row.diagram_quota_max
  if (typeof max === 'number' && max <= 0) {
    return '∞'
  }
  const value = row.diagram_remaining
  return typeof value === 'number' ? String(value) : '0'
}

function paidBenefitLabel(row: Record<string, unknown>): string {
  if (row.paid_benefit_permanent === true) {
    return t('admin.paidBenefitPermanent')
  }
  const expires = row.paid_benefit_expires_at
  if (typeof expires === 'string' && expires.trim()) {
    return formatBeijingDateTime(expires, dateTimeLocale.value)
  }
  return '—'
}

function rolePillForRow(row: Record<string, unknown>) {
  const role = row.role
  if (typeof role !== 'string') {
    return null
  }
  return userRolePillView(t, role, schoolTierFromUserRow(row))
}

function displayName(row: Record<string, unknown>): string {
  const name = row.name
  const phone = row.phone
  if (typeof name === 'string' && name.trim()) {
    return name
  }
  if (typeof phone === 'string' && phone.trim()) {
    return phone
  }
  return '—'
}

function onNameClick(row: Record<string, unknown>): void {
  if (props.linkNameAndTokens) {
    emit('openTrend', row)
  }
}

function onTokenClick(row: Record<string, unknown>): void {
  if (props.linkNameAndTokens) {
    emit('openTrend', row)
  }
}

function registrationTimeLabel(row: Record<string, unknown>): string {
  const created = row.created_at
  if (typeof created !== 'string' || !created.trim()) {
    return '—'
  }
  return formatBeijingDateTime(created, dateTimeLocale.value)
}

function toggleCreatedAtSort(): void {
  emit(
    'sortCreatedAt',
    props.createdAtSort === 'asc' ? 'desc' : props.createdAtSort === 'desc' ? 'asc' : 'desc'
  )
}
</script>

<template>
  <div
    v-if="isLoading"
    class="flex justify-center py-12"
  >
    <el-icon
      class="is-loading"
      :size="32"
    >
      <Loading />
    </el-icon>
  </div>

  <el-table
    v-else
    :data="users"
    stripe
    size="small"
    class="admin-users-table w-full"
  >
    <el-table-column
      prop="phone"
      min-width="104"
      show-overflow-tooltip
    >
      <template #header>
        <I18nText k="admin.phone" />
      </template>
    </el-table-column>
    <el-table-column
      min-width="88"
      show-overflow-tooltip
    >
      <template #header>
        <I18nText k="admin.name" />
      </template>
      <template #default="{ row }">
        <span
          :class="linkNameAndTokens ? 'cursor-pointer hover:text-primary-500 hover:underline' : ''"
          @click="onNameClick(row)"
        >
          {{ displayName(row) }}
        </span>
      </template>
    </el-table-column>
    <el-table-column
      v-if="showSchoolColumn"
      prop="organization_name"
      min-width="104"
      show-overflow-tooltip
    >
      <template #header>
        <I18nText k="admin.organization" />
      </template>
    </el-table-column>
    <el-table-column min-width="96">
      <template #header>
        <I18nText k="admin.userType" />
      </template>
      <template #default="{ row }">
        <span
          v-if="rolePillForRow(row)"
          class="role-pill max-w-full text-xs font-medium"
          :class="[
            rolePillForRow(row)?.bgClass,
            rolePillForRow(row)?.textClass,
            rolePillForRow(row)?.borderClass,
          ]"
        >
          <I18nText
            v-if="rolePillForRow(row)?.labelKey"
            :k="rolePillForRow(row)?.labelKey ?? ''"
            dense
            align="center"
          />
        </span>
        <span v-else>—</span>
      </template>
    </el-table-column>
    <el-table-column
      min-width="80"
      align="right"
    >
      <template #header>
        <I18nText k="admin.tokensUsed" />
      </template>
      <template #default="{ row }">
        <span
          :class="
            linkNameAndTokens
              ? 'cursor-pointer hover:text-primary-500 tabular-nums'
              : 'tabular-nums'
          "
          @click="onTokenClick(row)"
        >
          {{ formatNumber(tokenTotal(row)) }}
        </span>
      </template>
    </el-table-column>
    <el-table-column
      min-width="80"
      align="right"
    >
      <template #header>
        <I18nText k="admin.remainingResourcePoints" />
      </template>
      <template #default="{ row }">
        <span class="tabular-nums">{{ diagramRemaining(row) }}</span>
      </template>
    </el-table-column>
    <el-table-column
      min-width="112"
      show-overflow-tooltip
    >
      <template #header>
        <I18nText k="admin.paidBenefitRemaining" />
      </template>
      <template #default="{ row }">
        {{ paidBenefitLabel(row) }}
      </template>
    </el-table-column>
    <el-table-column
      min-width="148"
      show-overflow-tooltip
      class-name="admin-users-created-col"
      label-class-name="admin-users-created-header"
    >
      <template #header>
        <button
          type="button"
          class="admin-users-sort-header"
          :aria-label="t('admin.sortRegistrationTime')"
          @click="toggleCreatedAtSort"
        >
          <I18nText k="admin.registrationTime" />
          <span
            class="admin-users-sort-btn"
            :class="{ 'is-active': createdAtSort === 'asc' || createdAtSort === 'desc' }"
          >
            <el-icon v-if="createdAtSort === 'asc'"><CaretTop /></el-icon>
            <el-icon v-else><CaretBottom /></el-icon>
          </span>
        </button>
      </template>
      <template #default="{ row }">
        <span class="tabular-nums">{{ registrationTimeLabel(row) }}</span>
      </template>
    </el-table-column>
    <el-table-column
      min-width="72"
      fixed="right"
      align="center"
    >
      <template #header>
        <I18nText k="admin.actions" />
      </template>
      <template #default="{ row }">
        <slot
          name="actions"
          :row="row"
        >
          <el-button
            v-if="canEditRow(row)"
            type="primary"
            plain
            size="small"
            class="admin-swiss-pill-btn admin-swiss-pill-btn--edit"
            @click="emit('edit', row)"
          >
            <el-icon class="mr-0.5"><Edit /></el-icon>
            <I18nText k="common.edit" />
          </el-button>
        </slot>
      </template>
    </el-table-column>
  </el-table>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

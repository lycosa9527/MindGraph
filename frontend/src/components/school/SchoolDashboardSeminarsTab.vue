<script setup lang="ts">
/**
 * School dashboard — live seminars for this school, with close for managers.
 */
import { computed, ref } from 'vue'

import { Loading, RefreshRight } from '@element-plus/icons-vue'

import { swissGlassConfirm, useLanguage, useNotifications } from '@/composables'
import { queryErrorMessage } from '@/composables/admin/useQueryErrorNotification'
import type { SchoolSeminarRow } from '@/composables/queries/adminSchoolSeminarsApi'
import {
  useAdminSchoolSeminarsQuery,
  useCloseAdminSchoolSeminar,
} from '@/composables/queries/useAdminSchoolSeminarsQuery'

const props = defineProps<{
  orgId: number
  canClose: boolean
}>()

const { t } = useLanguage()
const notify = useNotifications()
const query = useAdminSchoolSeminarsQuery(computed(() => props.orgId))
const closeSeminar = useCloseAdminSchoolSeminar(computed(() => props.orgId))

const payload = computed(() => query.data.value ?? null)
const seminars = computed(() => payload.value?.seminars ?? [])
const isPending = computed(() => query.isPending.value)
const isFetching = computed(() => query.isFetching.value)
const isError = computed(() => query.isError.value)
const loadError = computed(() =>
  queryErrorMessage(query.error.value, t('admin.schoolSeminars.loadError'))
)
const closingId = ref<string | null>(null)

const hint = computed(() =>
  t('admin.schoolSeminars.hint', {
    limit: payload.value?.org_live_limit ?? 0,
    count: payload.value?.org_live_count ?? 0,
  })
)

function formatStarted(iso: string): string {
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) {
    return iso
  }
  return parsed.toLocaleString()
}

function visibilityLabel(visibility: string): string {
  if (visibility === 'organization') {
    return t('admin.schoolSeminars.visibilityOrg')
  }
  if (visibility === 'network') {
    return t('admin.schoolSeminars.visibilityNetwork')
  }
  return visibility
}

function seminarRow(row: unknown): SchoolSeminarRow {
  return row as SchoolSeminarRow
}

async function onClose(row: SchoolSeminarRow): Promise<void> {
  if (!props.canClose || closingId.value != null) {
    return
  }
  try {
    await swissGlassConfirm(
      t('admin.schoolSeminars.closeConfirm', { title: row.title }),
      t('admin.schoolSeminars.closeTitle'),
      {
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  closingId.value = row.session_id
  try {
    await closeSeminar.mutateAsync(row.session_id)
    notify.successKey('admin.schoolSeminars.closeSuccess')
  } catch {
    notify.errorKey('admin.schoolSeminars.closeError')
  } finally {
    closingId.value = null
  }
}
</script>

<template>
  <div class="school-seminars-tab">
    <div
      v-if="isPending"
      class="school-seminars-tab__pending"
    >
      <el-icon
        class="is-loading"
        :size="32"
      >
        <Loading />
      </el-icon>
    </div>

    <p
      v-else-if="isError"
      class="school-seminars-tab__error"
    >
      {{ loadError }}
    </p>

    <template v-else-if="payload">
      <div class="school-seminars-tab__toolbar">
        <p class="school-seminars-tab__hint">
          {{ hint }}
        </p>
        <el-button
          size="small"
          round
          class="!rounded-full"
          :loading="isFetching"
          @click="query.refetch()"
        >
          <el-icon class="el-icon--left">
            <RefreshRight />
          </el-icon>
          <I18nText k="common.refresh" />
        </el-button>
      </div>

      <el-empty
        v-if="seminars.length === 0"
        :description="t('admin.schoolSeminars.empty')"
      />

      <el-table
        v-else
        :data="seminars"
        stripe
        size="small"
      >
        <el-table-column
          prop="title"
          min-width="180"
        >
          <template #header>
            <I18nText k="admin.schoolSeminars.title" />
          </template>
        </el-table-column>
        <el-table-column
          prop="owner_name"
          min-width="120"
        >
          <template #header>
            <I18nText k="admin.schoolSeminars.host" />
          </template>
        </el-table-column>
        <el-table-column min-width="100">
          <template #header>
            <I18nText k="admin.schoolSeminars.visibility" />
          </template>
          <template #default="{ row }">
            {{ visibilityLabel(row.visibility) }}
          </template>
        </el-table-column>
        <el-table-column
          prop="code"
          width="110"
        >
          <template #header>
            <I18nText k="admin.schoolSeminars.code" />
          </template>
        </el-table-column>
        <el-table-column min-width="160">
          <template #header>
            <I18nText k="admin.schoolSeminars.started" />
          </template>
          <template #default="{ row }">
            {{ formatStarted(row.started_at) }}
          </template>
        </el-table-column>
        <el-table-column
          prop="participant_count"
          width="90"
        >
          <template #header>
            <I18nText k="admin.schoolSeminars.online" />
          </template>
        </el-table-column>
        <el-table-column
          v-if="canClose"
          width="110"
          fixed="right"
        >
          <template #header>
            <I18nText k="admin.actions" />
          </template>
          <template #default="{ row }">
            <el-button
              type="danger"
              size="small"
              round
              plain
              :loading="closingId === row.session_id"
              :disabled="closingId != null && closingId !== row.session_id"
              @click="onClose(seminarRow(row))"
            >
              <I18nText k="admin.schoolSeminars.close" />
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </template>
  </div>
</template>

<style scoped>
.school-seminars-tab {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding-top: 0.5rem;
}

.school-seminars-tab__pending {
  display: flex;
  justify-content: center;
  padding: 5rem 0;
}

.school-seminars-tab__error {
  margin: 2rem 0;
  text-align: center;
  color: #b45309;
}

.school-seminars-tab__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
}

.school-seminars-tab__hint {
  margin: 0;
  max-width: 42rem;
  font-size: 0.875rem;
  line-height: 1.5;
  color: #57534e;
}
</style>

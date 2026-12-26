<script setup lang="ts">
/**
 * Assign schools to one expert or regional expert from the user editor.
 */
import { ref, watch } from 'vue'

import { useLanguage, useNotifications } from '@/composables'
import {
  type UserSchoolBindingSchool,
  fetchAdminUserSchoolBindings,
  updateAdminUserSchoolBindings,
} from '@/composables/queries/adminApi'

const props = defineProps<{
  userId: number
  readOnly?: boolean
  active?: boolean
}>()

const { t } = useLanguage()
const notify = useNotifications()

const MINDBOT_SELECT_POPPER_WIDE = 'mindbot-swiss-select-popper mindbot-swiss-select-popper--wide'

const loading = ref(false)
const ready = ref(false)
const schools = ref<UserSchoolBindingSchool[]>([])
const boundOrgIds = ref<number[]>([])
let loadGeneration = 0

function schoolLabel(row: UserSchoolBindingSchool): string {
  return row.name?.trim() || String(row.id)
}

async function loadBindings(): Promise<void> {
  const generation = ++loadGeneration
  loading.value = true
  ready.value = false
  try {
    const data = await fetchAdminUserSchoolBindings(props.userId)
    if (generation !== loadGeneration) {
      return
    }
    schools.value = data.schools
    boundOrgIds.value = [...data.bound_org_ids]
    ready.value = true
  } catch {
    if (generation !== loadGeneration) {
      return
    }
    schools.value = []
    boundOrgIds.value = []
    notify.errorKey('admin.userSchoolBindingLoadError')
  } finally {
    if (generation === loadGeneration) {
      loading.value = false
    }
  }
}

async function saveBindings(): Promise<boolean> {
  if (props.readOnly) {
    return true
  }
  if (!ready.value) {
    notify.errorKey('admin.userSchoolBindingLoadError')
    return false
  }
  try {
    const data = await updateAdminUserSchoolBindings(props.userId, boundOrgIds.value)
    schools.value = data.schools
    boundOrgIds.value = [...data.bound_org_ids]
    return true
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.userSchoolBindingLoadError'))
    return false
  }
}

watch(
  () => [props.userId, props.active] as const,
  ([, active]) => {
    if (active === false) {
      return
    }
    void loadBindings()
  },
  { immediate: true }
)

defineExpose({ saveBindings })
</script>

<template>
  <el-form-item>
    <template #label>
      <I18nText k="admin.userSchoolBindingLabel" />
    </template>
    <el-select
      v-model="boundOrgIds"
      multiple
      filterable
      collapse-tags
      collapse-tags-tooltip
      :loading="loading"
      :disabled="props.readOnly || loading"
      :placeholder="t('admin.userSchoolBindingPlaceholder')"
      class="mindbot-swiss-select w-full max-w-md"
      teleported
      :popper-class="MINDBOT_SELECT_POPPER_WIDE"
    >
      <el-option
        v-for="row in schools"
        :key="row.id"
        :label="schoolLabel(row)"
        :value="row.id"
      />
    </el-select>
    <p class="mindbot-swiss-hint mt-2 text-xs leading-relaxed">
      <I18nText k="admin.userSchoolBindingHint" />
    </p>
  </el-form-item>
</template>

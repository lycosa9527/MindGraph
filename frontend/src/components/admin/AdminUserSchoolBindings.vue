<script setup lang="ts">
/**
 * Assign schools to one expert or regional expert from the user editor.
 */
import { computed, ref, watch } from 'vue'

import { useQueryClient } from '@tanstack/vue-query'

import { SWISS_GLASS_CARD_POPPER_Z } from '@/components/common/swissGlassStack'
import { useLanguage, useNotifications } from '@/composables'
import {
  type UserSchoolBindingSchool,
  fetchAdminUserSchoolBindings,
  updateAdminUserSchoolBindings,
} from '@/composables/queries/adminApi'
import { adminKeys } from '@/composables/queries/adminKeys'

const props = withDefaults(
  defineProps<{
    userId: number
    readOnly?: boolean
    active?: boolean
    /** Light admin panel vs dark MindBot user editor. */
    appearance?: 'mindbot' | 'swiss'
  }>(),
  {
    readOnly: false,
    active: true,
    appearance: 'mindbot',
  }
)

const { t } = useLanguage()
const notify = useNotifications()
const queryClient = useQueryClient()

const MINDBOT_SELECT_POPPER_WIDE = 'mindbot-swiss-select-popper mindbot-swiss-select-popper--wide'
const SWISS_SELECT_POPPER = 'admin-users-school-select-popper admin-role-school-binding-popper'

const selectPopperClass = computed(() =>
  props.appearance === 'swiss' ? SWISS_SELECT_POPPER : MINDBOT_SELECT_POPPER_WIDE
)
const selectPopperStyle = computed(() =>
  props.appearance === 'swiss' ? { zIndex: SWISS_GLASS_CARD_POPPER_Z } : undefined
)
const selectClass = computed(() =>
  props.appearance === 'swiss'
    ? 'admin-user-school-bindings-select w-full'
    : 'admin-user-school-bindings-select mindbot-swiss-select w-full'
)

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
    void queryClient.invalidateQueries({ queryKey: adminKeys.organizations() })
    void queryClient.invalidateQueries({
      queryKey: adminKeys.roles.platformMembers('regional_expert'),
    })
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
      :loading="loading"
      :disabled="props.readOnly || loading"
      :placeholder="t('admin.userSchoolBindingPlaceholder')"
      :class="selectClass"
      teleported
      append-to="body"
      :fit-input-width="appearance === 'swiss'"
      :placement="appearance === 'swiss' ? 'bottom-start' : 'bottom'"
      :popper-class="selectPopperClass"
      :popper-style="selectPopperStyle"
    >
      <el-option
        v-for="row in schools"
        :key="row.id"
        :label="schoolLabel(row)"
        :value="row.id"
      >
        <span
          v-if="appearance === 'swiss'"
          class="admin-swiss-school-option__label"
        >
          {{ schoolLabel(row) }}
        </span>
      </el-option>
    </el-select>
    <p
      class="mt-2 text-xs leading-relaxed"
      :class="appearance === 'swiss' ? 'text-[#7a8ca6]' : 'mindbot-swiss-hint'"
    >
      <I18nText k="admin.userSchoolBindingHint" />
    </p>
  </el-form-item>
</template>

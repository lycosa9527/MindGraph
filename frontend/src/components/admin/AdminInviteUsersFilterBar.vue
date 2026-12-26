<script setup lang="ts">
/**
 * Invite-tab filters, matching the organization list filter bar.
 */
import { Search } from '@element-plus/icons-vue'

import { Plus } from '@lucide/vue'

import { useLanguage } from '@/composables'
import type { PrivatizedFilterValue } from '@/composables/admin/useAdminSchoolsTableView'

export interface InviteCreatorOption {
  value: string
  label: string
}

const searchQuery = defineModel<string>('searchQuery', { required: true })
const privatizedFilter = defineModel<PrivatizedFilterValue>('privatizedFilter', { required: true })
const mineOnly = defineModel<boolean>('mineOnly', { required: true })
const creatorFilter = defineModel<string>('creatorFilter', { required: true })

withDefaults(
  defineProps<{
    canCreate?: boolean
    hasReset?: boolean
    showMineFilter?: boolean
    showCreatorFilter?: boolean
    creatorOptions?: InviteCreatorOption[]
  }>(),
  {
    canCreate: false,
    hasReset: false,
    showMineFilter: false,
    showCreatorFilter: false,
    creatorOptions: () => [],
  }
)

const emit = defineEmits<{
  query: []
  reset: []
  create: []
}>()

const { t } = useLanguage()
const FILTER_POPPER = 'mindbot-swiss-select-popper'
</script>

<template>
  <div class="admin-users-filter-bar admin-schools-filter-bar">
    <label class="admin-users-filter-field admin-users-filter-field--keyword">
      <span class="admin-users-filter-label"><I18nText k="admin.usersFilterKeyword" /></span>
      <el-input
        v-model="searchQuery"
        :placeholder="t('admin.orgsFilterKeywordPlaceholder')"
        clearable
        class="admin-swiss-input"
        @keyup.enter="emit('query')"
      >
        <template #suffix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>
    </label>
    <label class="admin-users-filter-field">
      <span class="admin-users-filter-label"><I18nText k="admin.orgPrivateDify" /></span>
      <el-select
        v-model="privatizedFilter"
        :placeholder="t('admin.orgsFilterAll')"
        class="admin-swiss-select"
        :popper-class="FILTER_POPPER"
      >
        <el-option
          value=""
          :label="t('admin.orgsFilterAll')"
        >
          <I18nText k="admin.orgsFilterAll" />
        </el-option>
        <el-option
          value="yes"
          :label="t('admin.orgPrivateDifyYes')"
        >
          <I18nText k="admin.orgPrivateDifyYes" />
        </el-option>
        <el-option
          value="no"
          :label="t('admin.orgPrivateDifyNo')"
        >
          <I18nText k="admin.orgPrivateDifyNo" />
        </el-option>
      </el-select>
    </label>
    <label
      v-if="showCreatorFilter"
      class="admin-users-filter-field"
    >
      <span class="admin-users-filter-label"><I18nText k="admin.invitesFilterCreator" /></span>
      <el-select
        v-model="creatorFilter"
        filterable
        :placeholder="t('admin.orgsFilterAll')"
        class="admin-swiss-select"
        :popper-class="FILTER_POPPER"
      >
        <el-option
          value=""
          :label="t('admin.orgsFilterAll')"
        >
          <I18nText k="admin.orgsFilterAll" />
        </el-option>
        <el-option
          value="unknown"
          :label="t('admin.invitesFilterUnknownCreator')"
        >
          <I18nText k="admin.invitesFilterUnknownCreator" />
        </el-option>
        <el-option
          v-for="option in creatorOptions"
          :key="option.value"
          :value="option.value"
          :label="option.label"
        />
      </el-select>
    </label>
    <label
      v-else-if="showMineFilter"
      class="admin-users-filter-field"
    >
      <span class="admin-users-filter-label"><I18nText k="admin.invitesFilterScope" /></span>
      <el-select
        :model-value="mineOnly ? 'mine' : ''"
        :placeholder="t('admin.orgsFilterAll')"
        class="admin-swiss-select"
        :popper-class="FILTER_POPPER"
        @update:model-value="mineOnly = $event === 'mine'"
      >
        <el-option
          value=""
          :label="t('admin.orgsFilterAll')"
        >
          <I18nText k="admin.orgsFilterAll" />
        </el-option>
        <el-option
          value="mine"
          :label="t('admin.invitesFilterMine')"
        >
          <I18nText k="admin.invitesFilterMine" />
        </el-option>
      </el-select>
    </label>
    <div class="admin-users-filter-actions">
      <el-button
        class="admin-swiss-btn admin-swiss-btn--primary"
        @click="emit('query')"
      >
        <I18nText k="admin.usersQuery" />
      </el-button>
      <el-button
        v-if="hasReset"
        class="admin-swiss-btn admin-swiss-btn--ghost"
        @click="emit('reset')"
      >
        <I18nText k="admin.reset" />
      </el-button>
      <el-button
        v-if="canCreate"
        class="admin-swiss-btn admin-swiss-btn--primary"
        @click="emit('create')"
      >
        <Plus
          class="mr-1"
          :size="14"
        />
        <I18nText k="admin.createOrganization" />
      </el-button>
    </div>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

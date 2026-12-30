<script setup lang="ts">
/**
 * School modal — General tab: display name, status, expiry, managers, school version, OAuth.
 */
import { computed, onMounted, ref, watch } from 'vue'

import AdminSchoolCustomLlmSettings from '@/components/admin/AdminSchoolCustomLlmSettings.vue'
import AdminSchoolDomainSettings from '@/components/admin/AdminSchoolDomainSettings.vue'
import AdminSchoolExpertBinding from '@/components/admin/AdminSchoolExpertBinding.vue'
import AdminSchoolOauthSettings from '@/components/admin/AdminSchoolOauthSettings.vue'
import { useLanguage } from '@/composables'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import {
  type AdminOrganizationCityOption,
  fetchAdminOrganizationCities,
} from '@/composables/queries'
import { CHINA_ORG_CITIES, chinaOrgCityMatches } from '@/constants/chinaOrgCities'
import {
  ORG_INSTITUTION_TYPES,
  ORG_INSTITUTION_TYPE_LABEL_KEYS,
} from '@/constants/orgInstitutionType'
import {
  EXTRA_MEMBER_SEATS_MAX,
  EXTRA_MEMBER_SEAT_PRESETS,
  SCHOOL_TIER_LIMITS,
  SCHOOL_TIER_OPTIONS,
  type SchoolTier,
  effectiveMemberLimit,
  isUnlimitedMemberLimit,
} from '@/constants/schoolTier'

const displayNameEdit = defineModel<string>('displayNameEdit', { required: true })
const publicSubdomainEdit = defineModel<string>('publicSubdomainEdit', { required: true })
const expiresAtEdit = defineModel<string | null>('expiresAtEdit', { required: true })
const schoolTierEdit = defineModel<SchoolTier>('schoolTierEdit', { required: true })
const extraMemberSeatsEdit = defineModel<number>('extraMemberSeatsEdit', { required: true })
const cityEdit = defineModel<string>('cityEdit', { required: true })
const institutionTypeEdit = defineModel<string>('institutionTypeEdit', { required: true })

const props = defineProps<{
  orgId: number
  orgName?: string
  orgActiveState: boolean
  orgUserCount?: number
  managers: { id: number; phone: string; name: string }[]
  orgUsers: { id: number; phone: string; name: string }[]
  managersLoading: boolean
  addManagersLoading: boolean
  lockLoading: boolean
  readOnly?: boolean
  generalTabActive?: boolean
  customLlmApiType?: string | null
  customLlmBaseUrl?: string | null
  customLlmApiKeyMasked?: string | null
  customLlmModel?: string | null
  cityInferred?: boolean
  institutionTypeInferred?: boolean
}>()

const pendingManagerIds = defineModel<number[]>('pendingManagerIds', { required: true })

const emit = defineEmits<{
  (e: 'toggleLock'): void
  (e: 'addManagers'): void
  (e: 'removeManager', userId: number): void
}>()

const { t } = useLanguage()
const { can } = useAdminAccess()

const canEditOrgQuota = computed(() => can('tab.organizations.edit'))
const canEditExpertBindings = computed(
  () => can('scope.global') && (can('tab.organizations.edit') || can('tab.users.view'))
)

const quotaFieldsReadOnly = computed(() => props.readOnly || !canEditOrgQuota.value)

const MINDBOT_SWISS_SELECT_POPPER_WIDE =
  'mindbot-swiss-select-popper mindbot-swiss-select-popper--wide'

const labelClass =
  'mindbot-section-label mindbot-swiss-section-label shrink-0 text-[11px] font-semibold tracking-[0.14em] sm:w-[178px]'

const tierLabelKey: Record<SchoolTier, string> = {
  trial: 'admin.schoolVersionTierTrial',
  lite: 'admin.schoolVersionTierLite',
  standard: 'admin.schoolVersionTierStandard',
  professional: 'admin.schoolVersionTierProfessional',
}

const baseMemberLimit = computed(() => SCHOOL_TIER_LIMITS[schoolTierEdit.value].memberLimit)

const effectiveMemberLimitValue = computed(() =>
  effectiveMemberLimit(schoolTierEdit.value, extraMemberSeatsEdit.value)
)

const showExtraMemberSeats = computed(() => schoolTierEdit.value !== 'trial')
const showCityField = computed(() => schoolTierEdit.value !== 'trial')
const showInstitutionTypeField = computed(() => schoolTierEdit.value !== 'trial')
const cityOptions = ref<AdminOrganizationCityOption[]>([...CHINA_ORG_CITIES])
const cityFilterQuery = ref('')
const cityOptionGroups = computed(() => {
  const groups = new Map<string, AdminOrganizationCityOption[]>()
  for (const option of cityOptions.value) {
    const list = groups.get(option.province) ?? []
    list.push(option)
    groups.set(option.province, list)
  }
  return [...groups.entries()].map(([province, cities]) => ({ province, cities }))
})
const filteredCityOptions = computed(() =>
  cityOptions.value.filter((city) => chinaOrgCityMatches(city, cityFilterQuery.value))
)

function onCityFilter(query: string) {
  cityFilterQuery.value = query.trim()
}

function onCitySelectVisible(open: boolean) {
  if (!open) {
    cityFilterQuery.value = ''
  }
}

onMounted(() => {
  void fetchAdminOrganizationCities()
    .then((rows) => {
      if (Array.isArray(rows) && rows.length > 0) {
        cityOptions.value = rows
      }
    })
    .catch(() => {
      cityOptions.value = [...CHINA_ORG_CITIES]
    })
})

const schoolTierHint = computed(() => {
  const current = props.orgUserCount ?? 0
  if (isUnlimitedMemberLimit(baseMemberLimit.value)) {
    return t('admin.schoolVersionHint', {
      current,
      limit: t('admin.unlimited'),
    })
  }
  return t('admin.extraMemberSeatsHint', {
    current,
    effectiveLimit: effectiveMemberLimitValue.value,
    base: baseMemberLimit.value,
    extra: extraMemberSeatsEdit.value,
  })
})

function selectExtraSeatPreset(value: number) {
  extraMemberSeatsEdit.value = value
}

watch(schoolTierEdit, (tier) => {
  if (tier === 'trial') {
    extraMemberSeatsEdit.value = 0
  }
})

const managerLimit = computed(() => SCHOOL_TIER_LIMITS[schoolTierEdit.value].managerLimit)

const managersRemaining = computed(() => Math.max(0, managerLimit.value - props.managers.length))

const managerLimitHint = computed(() => {
  if (managerLimit.value <= 0) {
    return t('admin.schoolManagerNotAvailableTrial')
  }
  return t('admin.schoolManagerLimitHint', {
    current: props.managers.length,
    limit: managerLimit.value,
  })
})

function tierOptionLabel(tier: SchoolTier): string {
  const limits = SCHOOL_TIER_LIMITS[tier]
  if (tier === 'trial') {
    return t('admin.schoolVersionTierOptionTrial', {
      label: t(tierLabelKey[tier]),
      labelKey: tierLabelKey[tier],
      diagrams: limits.diagramsPerMember ?? 20,
      storage: limits.diagramStorageGbPerMember,
    })
  }
  return t('admin.schoolVersionTierOption', {
    label: t(tierLabelKey[tier]),
    labelKey: tierLabelKey[tier],
    members: limits.memberLimit,
    managers: limits.managerLimit,
    storage: limits.diagramStorageGbPerMember,
  })
}

const oauthSettingsRef = ref<InstanceType<typeof AdminSchoolOauthSettings> | null>(null)
const expertBindingRef = ref<InstanceType<typeof AdminSchoolExpertBinding> | null>(null)
const customLlmSettingsRef = ref<InstanceType<typeof AdminSchoolCustomLlmSettings> | null>(null)

async function saveExpertBindings(): Promise<boolean> {
  if (!expertBindingRef.value) {
    return true
  }
  return expertBindingRef.value.saveBindings()
}

async function saveOauthSettings(): Promise<boolean> {
  if (!oauthSettingsRef.value) {
    return true
  }
  return oauthSettingsRef.value.saveConfig()
}

function getCustomLlmPayload(): Record<string, unknown> {
  if (!customLlmSettingsRef.value) {
    return {}
  }
  return customLlmSettingsRef.value.getSavePayload()
}

defineExpose({ saveOauthSettings, saveExpertBindings, getCustomLlmPayload })
</script>

<template>
  <div class="school-general-tab space-y-4">
    <div
      class="mindbot-section-card mindbot-section-card--compact mindbot-swiss-inset rounded-sm border border-[var(--mindbot-swiss-border)] bg-[var(--mindbot-swiss-inset)] p-3 sm:p-4 space-y-4"
    >
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span :class="labelClass"><I18nText k="admin.displayNameLabel" /></span>
        <el-input
          v-model="displayNameEdit"
          :placeholder="orgName"
          :disabled="props.readOnly"
          clearable
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolVersionLabel" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1.5">
          <el-select
            v-model="schoolTierEdit"
            :disabled="quotaFieldsReadOnly"
            class="mindbot-swiss-select w-full"
            teleported
            :popper-class="MINDBOT_SWISS_SELECT_POPPER_WIDE"
          >
            <el-option
              v-for="tier in SCHOOL_TIER_OPTIONS"
              :key="tier"
              :label="tierOptionLabel(tier)"
              :value="tier"
            >
              <span class="mindbot-swiss-select-option__label">{{ tierOptionLabel(tier) }}</span>
            </el-option>
          </el-select>
          <p class="mindbot-swiss-hint text-xs m-0 leading-relaxed">
            {{ schoolTierHint }}
          </p>
        </div>
      </div>

      <div
        v-if="showCityField"
        class="flex flex-col gap-3 sm:flex-row sm:items-start"
      >
        <span :class="labelClass"><I18nText k="admin.orgCityLabel" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1.5">
          <el-select
            v-model="cityEdit"
            filterable
            clearable
            default-first-option
            :filter-method="onCityFilter"
            :disabled="quotaFieldsReadOnly"
            :placeholder="t('admin.orgCityPlaceholder')"
            class="mindbot-swiss-select w-full"
            teleported
            :popper-class="MINDBOT_SWISS_SELECT_POPPER_WIDE"
            @visible-change="onCitySelectVisible"
          >
            <template v-if="cityFilterQuery">
              <el-option
                v-for="city in filteredCityOptions"
                :key="city.name"
                :label="city.name"
                :value="city.name"
              >
                <span class="mindbot-swiss-select-option__label"
                  >{{ city.name }} · {{ city.province }}</span
                >
              </el-option>
            </template>
            <template v-else>
              <el-option-group
                v-for="group in cityOptionGroups"
                :key="group.province"
                :label="group.province"
              >
                <el-option
                  v-for="city in group.cities"
                  :key="city.name"
                  :label="city.name"
                  :value="city.name"
                />
              </el-option-group>
            </template>
          </el-select>
          <p class="mindbot-swiss-hint text-xs m-0 leading-relaxed">
            <I18nText k="admin.orgCitySearchHint" />
          </p>
          <p
            v-if="props.cityInferred && cityEdit"
            class="mindbot-swiss-hint text-xs m-0 leading-relaxed"
          >
            <I18nText k="admin.orgCityInferredHint" />
          </p>
        </div>
      </div>

      <div
        v-if="showInstitutionTypeField"
        class="flex flex-col gap-3 sm:flex-row sm:items-start"
      >
        <span :class="labelClass"><I18nText k="admin.orgInstitutionTypeLabel" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1.5">
          <el-select
            v-model="institutionTypeEdit"
            clearable
            :disabled="quotaFieldsReadOnly"
            :placeholder="t('admin.orgInstitutionTypePlaceholder')"
            class="mindbot-swiss-select w-full"
            teleported
            :popper-class="MINDBOT_SWISS_SELECT_POPPER_WIDE"
          >
            <el-option
              v-for="typeId in ORG_INSTITUTION_TYPES"
              :key="typeId"
              :label="t(ORG_INSTITUTION_TYPE_LABEL_KEYS[typeId])"
              :value="typeId"
            >
              <I18nText :k="ORG_INSTITUTION_TYPE_LABEL_KEYS[typeId]" />
            </el-option>
          </el-select>
          <p
            v-if="props.institutionTypeInferred && institutionTypeEdit"
            class="mindbot-swiss-hint text-xs m-0 leading-relaxed"
          >
            <I18nText k="admin.orgInstitutionTypeInferredHint" />
          </p>
        </div>
      </div>

      <div
        v-if="showExtraMemberSeats"
        class="flex flex-col gap-3 sm:flex-row sm:items-start"
      >
        <span :class="labelClass"><I18nText k="admin.extraMemberSeatsLabel" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-2">
          <div class="flex flex-wrap gap-2">
            <el-button
              v-for="preset in EXTRA_MEMBER_SEAT_PRESETS"
              :key="preset"
              plain
              size="small"
              class="mindbot-pill shrink-0"
              :class="extraMemberSeatsEdit === preset ? 'mindbot-pill--copy' : ''"
              :disabled="quotaFieldsReadOnly"
              @click="selectExtraSeatPreset(preset)"
            >
              <I18nText
                k="admin.extraMemberSeatsPreset"
                :params="{ count: preset }"
              />
            </el-button>
          </div>
          <el-input-number
            v-model="extraMemberSeatsEdit"
            :min="0"
            :max="EXTRA_MEMBER_SEATS_MAX"
            :step="1"
            :disabled="quotaFieldsReadOnly"
            controls-position="right"
            class="mindbot-swiss-input w-full max-w-xs"
          />
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span :class="labelClass"><I18nText k="admin.status" /></span>
        <div class="flex flex-wrap items-center gap-2 flex-1 min-w-0">
          <span
            class="school-general-status-badge"
            :class="
              orgActiveState
                ? 'school-general-status-badge--active'
                : 'school-general-status-badge--locked'
            "
          >
            <I18nText
              v-if="orgActiveState"
              k="admin.enabled"
            /><I18nText
              v-else
              k="admin.disabled"
            />
          </span>
          <el-button
            v-if="!props.readOnly"
            :loading="lockLoading"
            plain
            class="mindbot-pill shrink-0"
            :class="orgActiveState ? 'mindbot-pill--lock' : 'mindbot-pill--unlock'"
            @click="emit('toggleLock')"
          >
            <I18nText
              v-if="orgActiveState"
              k="admin.lockOrganization"
            /><I18nText
              v-else
              k="admin.unlockOrganization"
            />
          </el-button>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span :class="labelClass"><I18nText k="admin.expirationDate" /></span>
        <el-date-picker
          v-model="expiresAtEdit"
          type="date"
          size="small"
          :disabled="props.readOnly"
          :placeholder="t('admin.noExpiration')"
          value-format="YYYY-MM-DD"
          clearable
          class="mindbot-swiss-input school-general-expires-picker flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.managers" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-2">
          <div
            v-if="managersLoading"
            class="mindbot-swiss-hint text-sm"
          >
            <I18nText k="admin.loading" />
          </div>
          <template v-else>
            <div
              v-if="managers.length"
              class="flex flex-wrap gap-2"
            >
              <span
                v-for="m in managers"
                :key="m.id"
                class="school-general-chip"
              >
                <span class="school-general-chip__label">{{ m.name || m.phone }}</span>
                <button
                  v-if="!props.readOnly"
                  type="button"
                  class="school-general-chip__remove"
                  :aria-label="t('admin.removeManager')"
                  @click="emit('removeManager', m.id)"
                >
                  ×
                </button>
              </span>
            </div>
            <p
              v-else
              class="mindbot-swiss-hint text-xs m-0"
            >
              <I18nText k="admin.noManagersFound" />
            </p>
            <p class="mindbot-swiss-hint text-xs m-0 leading-relaxed">
              {{ managerLimitHint }}
            </p>
            <div
              v-if="!props.readOnly"
              class="flex flex-col gap-2 sm:flex-row sm:items-center"
            >
              <el-select
                v-model="pendingManagerIds"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                :multiple-limit="managersRemaining"
                :disabled="orgUsers.length === 0 || managersRemaining === 0"
                :placeholder="
                  orgUsers.length > 0
                    ? t('admin.addSchoolManagers')
                    : t('admin.noUsersToAddAsManager')
                "
                class="mindbot-swiss-select flex-1 min-w-0"
                :popper-class="MINDBOT_SWISS_SELECT_POPPER_WIDE"
              >
                <el-option
                  v-for="u in orgUsers"
                  :key="u.id"
                  :label="u.name || u.phone"
                  :value="u.id"
                >
                  <span class="mindbot-swiss-select-option__label">{{ u.name || u.phone }}</span>
                </el-option>
              </el-select>
              <el-button
                plain
                class="mindbot-pill mindbot-pill--copy shrink-0"
                :loading="addManagersLoading"
                :disabled="pendingManagerIds.length === 0 || managersRemaining === 0"
                @click="emit('addManagers')"
              >
                <I18nText k="admin.addSchoolManagersButton" />
              </el-button>
            </div>
          </template>
        </div>
      </div>
    </div>

    <AdminSchoolDomainSettings
      v-model:public-subdomain-edit="publicSubdomainEdit"
      :read-only="props.readOnly"
    />

    <AdminSchoolExpertBinding
      ref="expertBindingRef"
      :org-id="orgId"
      :read-only="!canEditExpertBindings"
      :active="props.generalTabActive !== false"
    />

    <AdminSchoolCustomLlmSettings
      ref="customLlmSettingsRef"
      :org-id="orgId"
      :read-only="props.readOnly"
      :custom-llm-api-type="props.customLlmApiType"
      :custom-llm-base-url="props.customLlmBaseUrl"
      :custom-llm-api-key-masked="props.customLlmApiKeyMasked"
      :custom-llm-model="props.customLlmModel"
    />

    <AdminSchoolOauthSettings
      ref="oauthSettingsRef"
      :org-id="orgId"
      :read-only="props.readOnly"
      :active="props.generalTabActive !== false"
    />
  </div>
</template>

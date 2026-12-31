<script setup lang="ts">
/**
 * Admin — toggle FEATURE_* flags (writes .env + runtime reload) and DB access rules.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import { Settings2 } from '@lucide/vue'
import { useQueryClient } from '@tanstack/vue-query'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import {
  type AdminFeatureFlagsPayload,
  useAdminConfigFeatures,
  useAdminOrganizations,
  useReloadAdminEnvRuntime,
  useUpdateAdminEnvSettings,
  useUpdateAdminFeatureOrgAccess,
} from '@/composables/queries'
import { useAdminPanelStore } from '@/stores'
import type { FeatureOrgAccessEntry } from '@/stores/featureFlags'
import { useFeatureFlagsStore } from '@/stores/featureFlags'

const { t } = useLanguage()
const notify = useNotifications()
const queryClient = useQueryClient()
const featureFlagsStore = useFeatureFlagsStore()
const adminPanel = useAdminPanelStore()
const { on: onAdminEvent } = useAdminEventBus('AdminFeaturesTab')

const configFeaturesQuery = useAdminConfigFeatures()
const organizationsQuery = useAdminOrganizations()
const updateFeatureAccessMutation = useUpdateAdminFeatureOrgAccess()
const updateEnvSettingsMutation = useUpdateAdminEnvSettings()
const reloadEnvRuntimeMutation = useReloadAdminEnvRuntime()

interface FeatureFlagsPayload extends AdminFeatureFlagsPayload {
  feature_showcase: boolean
  feature_knowledge_space: boolean
  feature_mind_classroom_slide_deck: boolean
  feature_library: boolean
  feature_smart_response: boolean
  feature_teacher_usage: boolean
  feature_workshop_chat: boolean
  feature_training: boolean
  feature_certification: boolean
  feature_vod: boolean
  feature_clip_teaching: boolean
  feature_ai_course_resource: boolean
  feature_student_learning_space: boolean
  feature_markets: boolean
  feature_mindbot: boolean
  feature_mindmate_export: boolean
  feature_zhihui: boolean
  feature_thinking_coins: boolean
  feature_word_addin: boolean
  feature_mcp_http: boolean
  feature_concept_map: boolean
  feature_mindagent: boolean
  feature_teaching_workspace: boolean
  feature_org_access?: Record<string, FeatureOrgAccessEntry>
}

type ApiKey = keyof Omit<FeatureFlagsPayload, 'feature_org_access'>

type RowDef = {
  apiKey: ApiKey
  envKey: string
  labelKey: string
  hintKey: string
}

/** Permissions UI only for keys enforced by ``user_has_feature_access`` on the API. */
const ORG_ACCESS_SUPPORTED_KEYS = new Set<ApiKey>([
  'feature_workshop_chat',
  'feature_mindbot',
  'feature_mindmate_export',
])

const ROWS: RowDef[] = [
  {
    apiKey: 'feature_workshop_chat',
    envKey: 'FEATURE_WORKSHOP_CHAT',
    labelKey: 'admin.feature.workshopChat',
    hintKey: 'admin.feature.workshopChatHint',
  },
  {
    apiKey: 'feature_training',
    envKey: 'FEATURE_TRAINING',
    labelKey: 'admin.feature.training',
    hintKey: 'admin.feature.trainingHint',
  },
  {
    apiKey: 'feature_certification',
    envKey: 'FEATURE_CERTIFICATION',
    labelKey: 'admin.feature.certification',
    hintKey: 'admin.feature.certificationHint',
  },
  {
    apiKey: 'feature_vod',
    envKey: 'FEATURE_VOD',
    labelKey: 'admin.feature.vod',
    hintKey: 'admin.feature.vodHint',
  },
  {
    apiKey: 'feature_clip_teaching',
    envKey: 'FEATURE_CLIP_TEACHING',
    labelKey: 'admin.feature.clipTeaching',
    hintKey: 'admin.feature.clipTeachingHint',
  },
  {
    apiKey: 'feature_teaching_workspace',
    envKey: 'FEATURE_TEACHING_WORKSPACE',
    labelKey: 'admin.feature.teachingWorkspace',
    hintKey: 'admin.feature.teachingWorkspaceHint',
  },
  {
    apiKey: 'feature_ai_course_resource',
    envKey: 'FEATURE_AI_COURSE_RESOURCE',
    labelKey: 'admin.feature.aiCourseResource',
    hintKey: 'admin.feature.aiCourseResourceHint',
  },
  {
    apiKey: 'feature_student_learning_space',
    envKey: 'FEATURE_STUDENT_LEARNING_SPACE',
    labelKey: 'admin.feature.studentLearningSpace',
    hintKey: 'admin.feature.studentLearningSpaceHint',
  },
  {
    apiKey: 'feature_library',
    envKey: 'FEATURE_LIBRARY',
    labelKey: 'admin.feature.library',
    hintKey: 'admin.feature.libraryHint',
  },
  {
    apiKey: 'feature_markets',
    envKey: 'FEATURE_MARKETS',
    labelKey: 'admin.feature.markets',
    hintKey: 'admin.feature.marketsHint',
  },
  {
    apiKey: 'feature_thinking_coins',
    envKey: 'FEATURE_THINKING_COINS',
    labelKey: 'admin.feature.thinkingCoins',
    hintKey: 'admin.feature.thinkingCoinsHint',
  },
  {
    apiKey: 'feature_mindbot',
    envKey: 'FEATURE_MINDBOT',
    labelKey: 'admin.feature.mindbot',
    hintKey: 'admin.feature.mindbotHint',
  },
  {
    apiKey: 'feature_mindmate_export',
    envKey: 'FEATURE_MINDMATE_EXPORT',
    labelKey: 'admin.feature.mindmateExport',
    hintKey: 'admin.feature.mindmateExportHint',
  },
  {
    apiKey: 'feature_showcase',
    envKey: 'FEATURE_SHOWCASE',
    labelKey: 'admin.feature.showcase',
    hintKey: 'admin.feature.showcaseHint',
  },
  {
    apiKey: 'feature_zhihui',
    envKey: 'FEATURE_ZHIHUI',
    labelKey: 'admin.feature.zhihui',
    hintKey: 'admin.feature.zhihuiHint',
  },
  {
    apiKey: 'feature_concept_map',
    envKey: 'FEATURE_CONCEPT_MAP',
    labelKey: 'admin.feature.conceptMap',
    hintKey: 'admin.feature.conceptMapHint',
  },
  {
    apiKey: 'feature_mindagent',
    envKey: 'FEATURE_MINDAGENT',
    labelKey: 'admin.feature.mindagent',
    hintKey: 'admin.feature.mindagentHint',
  },
  {
    apiKey: 'feature_word_addin',
    envKey: 'FEATURE_WORD_ADDIN',
    labelKey: 'admin.feature.wordAddin',
    hintKey: 'admin.feature.wordAddinHint',
  },
  {
    apiKey: 'feature_mcp_http',
    envKey: 'FEATURE_MCP_HTTP',
    labelKey: 'admin.feature.mcpHttp',
    hintKey: 'admin.feature.mcpHttpHint',
  },
  {
    apiKey: 'feature_knowledge_space',
    envKey: 'FEATURE_KNOWLEDGE_SPACE',
    labelKey: 'admin.feature.knowledgeSpace',
    hintKey: 'admin.feature.knowledgeSpaceHint',
  },
  {
    apiKey: 'feature_mind_classroom_slide_deck',
    envKey: 'FEATURE_MIND_CLASSROOM_SLIDE_DECK',
    labelKey: 'admin.feature.mindClassroomSlideDeck',
    hintKey: 'admin.feature.mindClassroomSlideDeckHint',
  },
  {
    apiKey: 'feature_smart_response',
    envKey: 'FEATURE_SMART_RESPONSE',
    labelKey: 'admin.feature.smartResponse',
    hintKey: 'admin.feature.smartResponseHint',
  },
  {
    apiKey: 'feature_teacher_usage',
    envKey: 'FEATURE_TEACHER_USAGE',
    labelKey: 'admin.feature.teacherUsage',
    hintKey: 'admin.feature.teacherUsageHint',
  },
]

interface OrgOption {
  id: number
  name: string
  display_name?: string | null
}

const loading = computed(
  () => configFeaturesQuery.isFetching.value || organizationsQuery.isFetching.value
)
const saving = ref(false)
const savingPermissions = ref(false)
const draft = ref<Partial<Record<ApiKey, boolean>>>({})
const accessDraft = ref<Record<ApiKey, FeatureOrgAccessEntry>>(
  {} as Record<ApiKey, FeatureOrgAccessEntry>
)
const orgOptions = computed(() => {
  const list = organizationsQuery.data.value
  return Array.isArray(list) ? (list as OrgOption[]) : []
})

const dialogVisible = ref(false)
const permissionDialogKey = ref<ApiKey | null>(null)
const userIdsText = ref('')

const dialogTitleKey = computed(() => {
  const key = permissionDialogKey.value
  if (!key) {
    return ''
  }
  return ROWS.find((r) => r.apiKey === key)?.labelKey ?? ''
})

function orgLabel(org: OrgOption): string {
  const display = org.display_name?.trim()
  if (display) {
    return display
  }
  return org.name
}

function supportsOrgAccess(key: ApiKey): boolean {
  return ORG_ACCESS_SUPPORTED_KEYS.has(key)
}

function formatHttpErrorDetail(err: unknown): string {
  if (!err || typeof err !== 'object' || !('detail' in err)) {
    return ''
  }
  const detail = (err as { detail: unknown }).detail
  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === 'object' && 'msg' in item) {
          return String((item as { msg: unknown }).msg)
        }
        return JSON.stringify(item)
      })
      .join('; ')
  }
  return String(detail)
}

function initAccessDraft(raw: Record<string, FeatureOrgAccessEntry> | undefined): void {
  const next = {} as Record<ApiKey, FeatureOrgAccessEntry>
  for (const row of ROWS) {
    const r = raw?.[row.apiKey]
    next[row.apiKey] = {
      restrict: Boolean(r?.restrict),
      organization_ids: r?.organization_ids ? [...r.organization_ids] : [],
      user_ids: r?.user_ids ? [...r.user_ids] : [],
    }
  }
  accessDraft.value = next
}

function initDraft(data: FeatureFlagsPayload): void {
  const next: Partial<Record<ApiKey, boolean>> = {}
  for (const row of ROWS) {
    next[row.apiKey] = Boolean(data[row.apiKey])
  }
  draft.value = next
}

function parseUserIds(raw: string): number[] {
  const seen = new Set<number>()
  const out: number[] = []
  for (const part of raw.split(/[,，\s]+/)) {
    const s = part.trim()
    if (!s) {
      continue
    }
    const n = Number(s)
    if (!Number.isFinite(n) || n <= 0 || !Number.isInteger(n)) {
      continue
    }
    if (seen.has(n)) {
      continue
    }
    seen.add(n)
    out.push(n)
  }
  return out
}

function buildAccessBody(): Record<string, FeatureOrgAccessEntry> {
  const out: Record<string, FeatureOrgAccessEntry> = {}
  for (const row of ROWS) {
    const e = accessDraft.value[row.apiKey]
    out[row.apiKey] = {
      restrict: e.restrict,
      organization_ids: [...e.organization_ids],
      user_ids: [...e.user_ids],
    }
  }
  return out
}

async function persistFeatureAccess(): Promise<boolean> {
  try {
    await updateFeatureAccessMutation.mutateAsync(buildAccessBody())
    featureFlagsStore.markStale()
    await queryClient.invalidateQueries({ queryKey: ['featureFlags'] })
    return true
  } catch (err) {
    notify.error(formatHttpErrorDetail(err) || t('admin.featurePermissionsSaveFailed'))
    return false
  }
}

function openPermissionDialog(key: ApiKey): void {
  permissionDialogKey.value = key
  const entry = accessDraft.value[key]
  userIdsText.value = entry.user_ids.length ? entry.user_ids.join(', ') : ''
  dialogVisible.value = true
}

function closePermissionDialog(): void {
  dialogVisible.value = false
  permissionDialogKey.value = null
}

function onPermissionDialogClosed(): void {
  permissionDialogKey.value = null
}

async function applyPermissionDialog(): Promise<void> {
  const key = permissionDialogKey.value
  if (!key) {
    return
  }
  accessDraft.value[key].user_ids = parseUserIds(userIdsText.value)
  savingPermissions.value = true
  try {
    const ok = await persistFeatureAccess()
    if (ok) {
      notify.successKey('admin.featurePermissionsApplied')
      closePermissionDialog()
    }
  } finally {
    savingPermissions.value = false
  }
}

function isRestricted(key: ApiKey): boolean {
  return Boolean(accessDraft.value[key]?.restrict)
}

function applyFeaturesPayload(data: FeatureFlagsPayload): void {
  initDraft(data)
  initAccessDraft(data.feature_org_access)
}

async function load(): Promise<void> {
  try {
    const [featuresResult, orgsResult] = await Promise.all([
      configFeaturesQuery.refetch(),
      organizationsQuery.refetch(),
    ])
    if (featuresResult.error) {
      notify.errorKey('admin.featureLoadFailed')
      return
    }
    if (featuresResult.data) {
      applyFeaturesPayload(featuresResult.data as FeatureFlagsPayload)
    }
    if (orgsResult.error) {
      notify.errorKey('admin.featureLoadFailed')
    }
  } catch {
    notify.errorKey('admin.featureLoadFailed')
  }
}

watch(
  () => configFeaturesQuery.data.value,
  (data) => {
    if (data) {
      applyFeaturesPayload(data as FeatureFlagsPayload)
    }
  },
  { immediate: true }
)

async function save(): Promise<void> {
  saving.value = true
  try {
    const payload: Record<string, string> = {}
    for (const row of ROWS) {
      const v = draft.value[row.apiKey]
      payload[row.envKey] = v ? 'True' : 'False'
    }
    await updateEnvSettingsMutation.mutateAsync(payload)
    await reloadEnvRuntimeMutation.mutateAsync()
    const accessOk = await persistFeatureAccess()
    if (!accessOk) {
      return
    }
    notify.successKey('admin.featuresSaved')
    await load()
  } catch (err) {
    notify.error(formatHttpErrorDetail(err) || t('admin.featureSaveFailed'))
  } finally {
    saving.value = false
  }
}

onAdminEvent('admin:refresh_requested', ({ domain }) => {
  if (domain === 'features' || domain === 'config-features' || domain === 'all') {
    void load()
  }
})

watch(saving, (value) => {
  adminPanel.patchFeaturesToolbar({ saving: value })
})

onAdminEvent('admin:toolbar_action', (payload) => {
  if (payload.tab === 'settings' && payload.action === 'features_save') {
    void save()
  }
})

onMounted(() => {
  adminPanel.setFeaturesToolbar({ saving: saving.value })
  void load()
})

onUnmounted(() => {
  adminPanel.clearFeaturesToolbar()
})
</script>

<template>
  <div class="admin-features-tab max-w-3xl">
    <div
      v-if="loading"
      class="py-12 text-center text-[#7a8ca6]"
    >
      <I18nText k="common.loading" />
    </div>

    <div
      v-else
      class="space-y-4"
    >
      <p class="text-sm text-[#4c6285] dark:text-[#8a9ab5] mb-2">
        <I18nText k="admin.featuresIntro" />
      </p>
      <p class="text-xs text-[#7a8ca6] dark:text-[#7a8ca6] mb-4">
        <I18nText k="admin.featuresIntroAccess" />
      </p>
      <div
        v-for="row in ROWS"
        :key="row.apiKey"
        class="flex flex-col gap-2 py-3 border-b border-[#e3edfa] dark:border-slate-700"
      >
        <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-medium text-[#1e3358] dark:text-gray-100">
                <I18nText :k="row.labelKey" />
              </span>
              <el-tag
                v-if="supportsOrgAccess(row.apiKey) && isRestricted(row.apiKey)"
                size="small"
                type="warning"
              >
                <I18nText k="admin.featurePermissionsRestrictedBadge" />
              </el-tag>
            </div>
            <div class="text-xs text-[#7a8ca6] mt-0.5">
              <I18nText :k="row.hintKey" />
            </div>
          </div>
          <div class="flex flex-row items-center justify-end gap-2 shrink-0">
            <el-button
              v-if="supportsOrgAccess(row.apiKey)"
              size="small"
              class="admin-swiss-btn admin-swiss-btn--ghost"
              :disabled="saving"
              @click="openPermissionDialog(row.apiKey)"
            >
              <I18nText k="admin.featurePermissionsButton" />
            </el-button>
            <el-switch
              v-model="draft[row.apiKey]"
              class="admin-swiss-switch"
              :disabled="saving"
            />
          </div>
        </div>
      </div>
    </div>

    <SwissGlassDialog
      v-model="dialogVisible"
      :ribbon="t('swissGlass.hero.adminInline.ribbon')"
      ribbon-key="swissGlass.hero.adminInline.ribbon"
      :title="t('swissGlass.hero.adminInline.title')"
      title-key="swissGlass.hero.adminInline.title"
      :line1="t('swissGlass.hero.adminInline.line1')"
      line1-key="swissGlass.hero.adminInline.line1"
      :line2="dialogTitleKey ? t(dialogTitleKey) : ''"
      :icon="Settings2"
      width="min(520px, 92vw)"
      @close="onPermissionDialogClosed"
    >
      <div
        v-if="permissionDialogKey"
        class="space-y-4"
      >
        <div>
          <div class="text-sm font-medium text-[#1e3358] dark:text-gray-100 mb-1">
            <I18nText k="admin.featurePermissionsRestrict" />
          </div>
          <p class="text-xs text-[#7a8ca6] mb-2">
            <I18nText k="admin.featurePermissionsRestrictHint" />
          </p>
          <el-switch
            v-model="accessDraft[permissionDialogKey].restrict"
            class="admin-swiss-switch"
          />
        </div>
        <div>
          <div class="text-sm font-medium text-[#1e3358] dark:text-gray-100 mb-1">
            <I18nText k="admin.featurePermissionsOrgs" />
          </div>
          <el-select
            v-model="accessDraft[permissionDialogKey].organization_ids"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            class="w-full"
            :placeholder="t('admin.featurePermissionsOrgsPlaceholder')"
          >
            <el-option
              v-for="o in orgOptions"
              :key="o.id"
              :label="orgLabel(o)"
              :value="o.id"
            />
          </el-select>
        </div>
        <div>
          <div class="text-sm font-medium text-[#1e3358] dark:text-gray-100 mb-1">
            <I18nText k="admin.featurePermissionsUserIds" />
          </div>
          <p class="text-xs text-[#7a8ca6] mb-2">
            <I18nText k="admin.featurePermissionsUserIdsHint" />
          </p>
          <el-input
            v-model="userIdsText"
            type="textarea"
            :rows="2"
            :placeholder="t('admin.featurePermissionsUserIdsPlaceholder')"
          />
        </div>
      </div>
      <template #footer>
        <div class="swiss-glass-footer">
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            @click="closePermissionDialog"
          >
            <I18nText k="admin.cancel" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
            :disabled="savingPermissions || !permissionDialogKey"
            @click="applyPermissionDialog"
          >
            <I18nText k="admin.featurePermissionsApply" />
          </button>
        </div>
      </template>
    </SwissGlassDialog>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

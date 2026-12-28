<script setup lang="ts">
/**
 * Per-organization school-platform SSO: toggle, slug, and pasted OAuth client.
 */
import { computed, ref, watch } from 'vue'

import { Loading } from '@element-plus/icons-vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  type AdminOrganizationSchoolSsoConfig,
  fetchAdminOrganizationSchoolSso,
  updateAdminOrganizationSchoolSso,
} from '@/composables/queries/adminSchoolSsoApi'

const props = defineProps<{
  orgId: number
  readOnly?: boolean
  active?: boolean
}>()

const emit = defineEmits<{
  (e: 'saved'): void
}>()

const { t } = useLanguage()
const notify = useNotifications()

const loading = ref(false)
const saving = ref(false)
const config = ref<AdminOrganizationSchoolSsoConfig | null>(null)

const enabled = ref(false)
const locked = ref(false)
const slug = ref('')
const authorizeUrl = ref('')
const tokenUrl = ref('')
const userinfoUrl = ref('')
const clientId = ref('')
const clientSecret = ref('')
const scope = ref('openid profile')
const jumpUrl = ref('')
const clearClientSecret = ref(false)
const replaceClientSecret = ref(false)

const labelClass =
  'mindbot-section-label mindbot-swiss-section-label shrink-0 text-[11px] font-semibold tracking-[0.14em] sm:w-[178px]'

const fieldsReadOnly = computed(() => props.readOnly === true || saving.value)

const publicOrigin = computed(() => {
  const login = (config.value?.login_url || '').trim()
  if (login) {
    try {
      return new URL(login).origin
    } catch {
      return window.location.origin
    }
  }
  return window.location.origin
})

const previewSlug = computed(() => slug.value.trim().toLowerCase())

const loginUrl = computed(() => {
  if (!previewSlug.value) {
    return ''
  }
  if (config.value && previewSlug.value === (config.value.slug || '').trim().toLowerCase()) {
    return config.value.login_url
  }
  return `${publicOrigin.value}/sso/${previewSlug.value}`
})

const callbackUrl = computed(() => {
  if (!previewSlug.value) {
    return ''
  }
  if (config.value && previewSlug.value === (config.value.slug || '').trim().toLowerCase()) {
    return config.value.callback_url
  }
  return `${publicOrigin.value}/sso/${previewSlug.value}/callback`
})

function applyRow(row: AdminOrganizationSchoolSsoConfig): void {
  config.value = row
  enabled.value = row.enabled
  locked.value = row.locked === true
  slug.value = row.slug
  authorizeUrl.value = row.authorize_url
  tokenUrl.value = row.token_url
  userinfoUrl.value = row.userinfo_url
  clientId.value = row.client_id
  scope.value = row.scope || 'openid profile'
  jumpUrl.value = row.jump_url
  clientSecret.value = ''
  clearClientSecret.value = false
  replaceClientSecret.value = false
}

function errorDetail(err: unknown): string {
  return err instanceof Error ? err.message : ''
}

function saveErrorMessage(err: unknown): string {
  const detail = errorDetail(err)
  const key = `admin.schoolSso.error.${detail}`
  const translated = t(key)
  if (translated && translated !== key) {
    return translated
  }
  return detail || t('admin.schoolSso.saveError')
}

async function loadConfig(): Promise<void> {
  if (!props.orgId) {
    config.value = null
    return
  }
  loading.value = true
  try {
    applyRow(await fetchAdminOrganizationSchoolSso(props.orgId))
  } catch (err) {
    notify.error(errorDetail(err) || t('admin.schoolSso.loadError'))
  } finally {
    loading.value = false
  }
}

async function saveConfig(): Promise<boolean> {
  if (!props.orgId || fieldsReadOnly.value) {
    return true
  }
  if (loading.value || !config.value) {
    return false
  }
  saving.value = true
  try {
    const body: Parameters<typeof updateAdminOrganizationSchoolSso>[1] = {
      enabled: enabled.value,
      locked: locked.value,
      slug: slug.value.trim(),
      authorizeUrl: authorizeUrl.value.trim(),
      tokenUrl: tokenUrl.value.trim(),
      userinfoUrl: userinfoUrl.value.trim(),
      clientId: clientId.value.trim(),
      clearClientSecret: clearClientSecret.value,
      scope: scope.value.trim() || 'openid profile',
      jumpUrl: jumpUrl.value.trim(),
    }
    if (
      (replaceClientSecret.value || !config.value.client_secret_set) &&
      clientSecret.value.trim()
    ) {
      body.clientSecret = clientSecret.value.trim()
    }
    applyRow(await updateAdminOrganizationSchoolSso(props.orgId, body))
    notify.successKey('notification.saved')
    emit('saved')
    return true
  } catch (err) {
    notify.error(saveErrorMessage(err))
    return false
  } finally {
    saving.value = false
  }
}

function startReplaceSecret(): void {
  replaceClientSecret.value = true
  clearClientSecret.value = false
  clientSecret.value = ''
}

function clearSecret(): void {
  clearClientSecret.value = true
  replaceClientSecret.value = false
  clientSecret.value = ''
}

async function copyUrl(value: string): Promise<void> {
  if (!value) {
    return
  }
  try {
    await navigator.clipboard.writeText(value)
    notify.successKey('admin.schoolSso.copied', 2500)
  } catch {
    notify.errorKey('admin.schoolSso.copyFailed', 2500)
  }
}

watch(
  () => [props.orgId, props.active] as const,
  ([orgId, active]) => {
    if (orgId && active !== false) {
      void loadConfig()
    }
  },
  { immediate: true }
)

defineExpose({ saveConfig, saving })
</script>

<template>
  <div
    class="mindbot-section-card mindbot-section-card--compact mindbot-swiss-inset rounded-sm border border-[var(--mindbot-swiss-border)] bg-[var(--mindbot-swiss-inset)] p-3 sm:p-4 space-y-4"
  >
    <div class="flex flex-col gap-1 sm:flex-row sm:items-start">
      <span :class="labelClass"><I18nText k="admin.schoolSso.sectionTitle" /></span>
      <p class="flex-1 min-w-0 max-w-2xl mindbot-swiss-hint text-xs m-0 leading-relaxed">
        <I18nText k="admin.schoolSso.hint" />
      </p>
    </div>

    <div
      v-if="loading"
      class="flex items-center gap-2 text-sm mindbot-swiss-hint py-2"
    >
      <Loading class="w-4 h-4 animate-spin" />
      <I18nText k="common.loading" />
    </div>

    <template v-else-if="config">
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span :class="labelClass"><I18nText k="admin.schoolSso.enabled" /></span>
        <el-switch
          v-model="enabled"
          :disabled="fieldsReadOnly"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span :class="labelClass"><I18nText k="admin.schoolSso.locked" /></span>
        <el-switch
          v-model="locked"
          :disabled="fieldsReadOnly"
        />
      </div>
      <p class="mindbot-swiss-hint text-xs m-0 sm:pl-[178px]">
        <I18nText k="admin.schoolSso.lockedHint" />
      </p>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.slug" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1">
          <el-input
            v-model="slug"
            autocomplete="off"
            :placeholder="t('admin.schoolSso.slugPlaceholder')"
            :disabled="fieldsReadOnly"
            class="mindbot-swiss-input w-full"
          />
          <p class="mindbot-swiss-hint text-xs m-0">
            <I18nText k="admin.schoolSso.slugHint" />
          </p>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.loginUrl" /></span>
        <div class="flex-1 min-w-0 max-w-2xl flex items-start gap-2">
          <code class="flex-1 min-w-0 text-xs break-all mindbot-swiss-hint">{{
            loginUrl || '—'
          }}</code>
          <button
            v-if="loginUrl"
            type="button"
            class="text-stone-700 underline text-xs shrink-0"
            @click="copyUrl(loginUrl)"
          >
            <I18nText k="admin.schoolSso.copy" />
          </button>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.callbackUrl" /></span>
        <div class="flex-1 min-w-0 max-w-2xl flex items-start gap-2">
          <code class="flex-1 min-w-0 text-xs break-all mindbot-swiss-hint">{{
            callbackUrl || '—'
          }}</code>
          <button
            v-if="callbackUrl"
            type="button"
            class="text-stone-700 underline text-xs shrink-0"
            @click="copyUrl(callbackUrl)"
          >
            <I18nText k="admin.schoolSso.copy" />
          </button>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.authorizeUrl" /></span>
        <el-input
          v-model="authorizeUrl"
          autocomplete="off"
          :disabled="fieldsReadOnly"
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.tokenUrl" /></span>
        <el-input
          v-model="tokenUrl"
          autocomplete="off"
          :disabled="fieldsReadOnly"
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.userinfoUrl" /></span>
        <el-input
          v-model="userinfoUrl"
          autocomplete="off"
          :disabled="fieldsReadOnly"
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.clientId" /></span>
        <el-input
          v-model="clientId"
          autocomplete="off"
          :disabled="fieldsReadOnly"
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.clientSecret" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1">
          <p
            v-if="config.client_secret_set && !replaceClientSecret"
            class="mindbot-swiss-hint text-xs m-0"
          >
            <I18nText k="admin.schoolSso.secretSet" />
            <button
              v-if="!fieldsReadOnly"
              type="button"
              class="text-stone-700 underline ml-2"
              @click="startReplaceSecret"
            >
              <I18nText k="admin.schoolSso.replaceSecret" />
            </button>
            <button
              v-if="!fieldsReadOnly"
              type="button"
              class="text-red-600 underline ml-2"
              @click="clearSecret"
            >
              <I18nText k="admin.schoolSso.clearSecret" />
            </button>
          </p>
          <el-input
            v-if="!config.client_secret_set || replaceClientSecret"
            v-model="clientSecret"
            type="password"
            show-password
            autocomplete="new-password"
            :disabled="fieldsReadOnly"
            class="mindbot-swiss-input w-full"
          />
          <p
            v-if="clearClientSecret"
            class="text-xs text-amber-700 m-0"
          >
            <I18nText k="admin.schoolSso.clearSecretPending" />
          </p>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.scope" /></span>
        <el-input
          v-model="scope"
          autocomplete="off"
          :disabled="fieldsReadOnly"
          class="mindbot-swiss-input flex-1 min-w-0 max-w-2xl"
        />
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span :class="labelClass"><I18nText k="admin.schoolSso.jumpUrl" /></span>
        <div class="flex-1 min-w-0 max-w-2xl space-y-1">
          <el-input
            v-model="jumpUrl"
            autocomplete="off"
            :disabled="fieldsReadOnly"
            class="mindbot-swiss-input w-full"
          />
          <p class="mindbot-swiss-hint text-xs m-0">
            <I18nText k="admin.schoolSso.jumpUrlHint" />
          </p>
        </div>
      </div>
    </template>
  </div>
</template>

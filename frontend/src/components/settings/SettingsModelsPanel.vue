<script setup lang="ts">
/**
 * Plugins → 设定自定义大模型.
 * One member channel. Text AI uses it ahead of the school and the platform.
 */
import { computed, onMounted, ref, watch } from 'vue'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import SettingsModelDefaults from '@/components/settings/SettingsModelDefaults.vue'
import SettingsModelPlatformMenu from '@/components/settings/SettingsModelPlatformMenu.vue'
import { useLanguage, useNotifications } from '@/composables'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import {
  type PersonalLlmPayload,
  clearPersonalLlm,
  fetchPersonalLlm,
  listPersonalLlmModels,
  pausePersonalLlm,
  probePersonalLlm,
  savePersonalLlm,
} from '@/composables/llm/personalLlmApi'
import { usePersonalLlmFormCheck } from '@/composables/llm/usePersonalLlmFormCheck'
import { llmLogoUrl, personalLlmLogo } from '@/config/llmLogos'
import { personalModelKind } from '@/config/personalLlmChatModels'
import { isLanApiUrl } from '@/config/personalLlmFieldCheck'
import {
  GEMINI_DEFAULT_ROOT,
  PERSONAL_LLM_PROTOCOL_KEYS,
  type PersonalLlmApiType,
  type PersonalLlmProvider,
  baseUrlFor,
  canonicalPersonalProvider,
  officialPersonalLlmRoots,
  personalLlmPreset,
  protocolsForProvider,
} from '@/config/personalLlmPresets'
import { useAuthStore } from '@/stores/auth'
import { httpErrorDetail } from '@/utils/httpErrorDetail'

const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()

const loading = ref(true)
const saving = ref(false)
const probing = ref(false)
const editing = ref(false)
const saved = ref<PersonalLlmPayload | null>(null)
const savedLogo = computed(() =>
  llmLogoUrl(personalLlmLogo(saved.value?.provider, saved.value?.model, saved.value?.api_type))
)
const usingPlatform = ref(true)
const provider = ref<PersonalLlmProvider>('dashscope')
const apiType = ref<PersonalLlmApiType>('openai_chat')
const baseUrl = ref(personalLlmPreset('dashscope').baseUrl)
const apiKey = ref('')
const modelName = ref('')
const speechIn = ref('')
const speechOut = ref('')
const modelOptions = ref<string[]>([])
const listing = ref(false)
const testedStamp = ref('')
const { issueFor, notifyProviderFailure, fieldsLookValid, clearServerField, touch } =
  usePersonalLlmFormCheck(() => ({
    provider: provider.value,
    apiType: apiType.value,
    baseUrl: baseUrl.value,
    apiKey: apiKey.value,
    model: modelName.value,
  }))

const selectedPreset = computed(() => personalLlmPreset(provider.value))

const protocolOptions = computed(() =>
  protocolsForProvider(provider.value).map((value) => ({
    value,
    labelKey: PERSONAL_LLM_PROTOCOL_KEYS[value],
  }))
)
const formReady = computed(() =>
  Boolean(
    baseUrl.value.trim() &&
    modelName.value.trim() &&
    (apiKey.value.trim() || saved.value?.api_key_masked)
  )
)
const savedMatchesDraft = computed(() => {
  const current = saved.value
  if (!current?.provider || !current.api_key_masked || apiKey.value.trim()) {
    return false
  }
  return (
    canonicalPersonalProvider(current.provider) === provider.value &&
    (current.base_url || '') === baseUrl.value.trim() &&
    (current.model || '') === modelName.value.trim() &&
    storedApiType(current.api_type) === apiType.value &&
    (current.asr_model || '') === speechIn.value.trim() &&
    (current.tts_model || '') === speechOut.value.trim()
  )
})
const canSave = computed(() => {
  if (usingPlatform.value) {
    return saved.value?.enabled === true
  }
  return formReady.value && (testedStamp.value === draftStamp() || savedMatchesDraft.value)
})
const urlPlaceholder = computed(
  () => baseUrlFor(provider.value, apiType.value) || t('settings.models.baseUrlPlaceholder')
)
const keyPlaceholder = computed(() => {
  if (saved.value?.api_key_masked) {
    return saved.value.api_key_masked
  }
  if (provider.value !== 'custom' || isLanApiUrl(baseUrl.value)) {
    return t('settings.models.apiKeyPlaceholder')
  }
  if (apiType.value === 'gemini') {
    return 'AIza...'
  }
  if (apiType.value === 'anthropic_messages') {
    return 'sk-ant-...'
  }
  return 'sk-...'
})

function draftStamp(): string {
  return [
    provider.value,
    apiType.value,
    baseUrl.value.trim(),
    modelName.value.trim(),
    apiKey.value.trim(),
    saved.value?.api_key_masked ?? '',
  ].join('\n')
}

function syncProtocolUrl(): void {
  const allowed = protocolsForProvider(provider.value)
  if (!allowed.includes(apiType.value)) {
    apiType.value = allowed[0] ?? 'openai_chat'
  }
  const next = baseUrlFor(provider.value, apiType.value)
  const current = baseUrl.value.trim()
  const official = officialPersonalLlmRoots(provider.value)
  if (provider.value === 'custom') {
    official.push(GEMINI_DEFAULT_ROOT)
  }
  if (!current || official.includes(current)) {
    baseUrl.value = next
  }
  if (provider.value === 'custom' && apiType.value === 'gemini' && !baseUrl.value.trim()) {
    baseUrl.value = GEMINI_DEFAULT_ROOT
  }
}

function applyPreset(next: PersonalLlmProvider, fillModel: boolean): void {
  const preset = personalLlmPreset(next)
  provider.value = next
  baseUrl.value = preset.baseUrl
  modelOptions.value = []
  if (fillModel) {
    modelName.value = preset.modelHint
  }
  speechIn.value = ''
  speechOut.value = ''
  syncProtocolUrl()
}

function storedApiType(raw: string | null | undefined): PersonalLlmApiType {
  if (
    raw === 'openai_responses' ||
    raw === 'anthropic_messages' ||
    raw === 'gemini' ||
    raw === 'openai_chat'
  ) {
    return raw
  }
  return 'openai_chat'
}

function fillFromSaved(): void {
  const current = saved.value
  if (!current?.provider) {
    return
  }
  const next = canonicalPersonalProvider(current.provider)
  provider.value = next
  baseUrl.value = current.base_url || personalLlmPreset(next).baseUrl
  modelName.value = current.model || ''
  speechIn.value = current.asr_model || ''
  speechOut.value = current.tts_model || ''
  apiKey.value = ''
  modelOptions.value = []
  apiType.value = storedApiType(current.api_type)
  syncProtocolUrl()
}

function beginReplace(): void {
  fillFromSaved()
  usingPlatform.value = false
  editing.value = true
}

function choosePlatform(): void {
  usingPlatform.value = true
}

function chooseProvider(next: PersonalLlmProvider): void {
  const sameSaved = canonicalPersonalProvider(saved.value?.provider) === next
  if (sameSaved && saved.value?.base_url) {
    fillFromSaved()
  } else {
    applyPreset(
      next,
      !modelName.value.trim() || modelName.value.trim() === selectedPreset.value.modelHint
    )
  }
  usingPlatform.value = false
}

function draftBody() {
  return {
    provider: provider.value,
    base_url: baseUrl.value.trim(),
    api_key: apiKey.value.trim(),
    model: modelName.value.trim(),
    api_type: apiType.value,
    asr_model: speechIn.value.trim(),
    tts_model: speechOut.value.trim(),
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    saved.value = await fetchPersonalLlm()
    editing.value = saved.value.enabled !== true
    usingPlatform.value = !saved.value.enabled
    if (!saved.value.enabled && saved.value.provider) {
      fillFromSaved()
      usingPlatform.value = true
    }
  } catch (err) {
    notify.error(httpErrorDetail(err) || t('settings.models.loadFail'))
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  if (usingPlatform.value) {
    if (saved.value?.enabled !== true) {
      return
    }
    saving.value = true
    try {
      saved.value = await pausePersonalLlm()
      usingPlatform.value = true
      editing.value = true
      await authStore.refreshUserProfile({ bypassThrottle: true })
      notify.successKey('settings.models.saved')
    } catch (err) {
      notify.error(httpErrorDetail(err) || t('settings.models.loadFail'))
    } finally {
      saving.value = false
    }
    return
  }
  if (!fieldsLookValid()) {
    return
  }
  if (
    !baseUrl.value.trim() ||
    !modelName.value.trim() ||
    (!apiKey.value.trim() && !saved.value?.api_key_masked)
  ) {
    notify.errorKey('settings.models.incomplete')
    return
  }
  saving.value = true
  try {
    saved.value = await savePersonalLlm(draftBody())
    apiKey.value = ''
    editing.value = false
    await authStore.refreshUserProfile({ bypassThrottle: true })
    notify.successKey('settings.models.saved')
  } catch (err) {
    notify.error(httpErrorDetail(err) || t('settings.models.incomplete'))
  } finally {
    saving.value = false
  }
}

async function probe(): Promise<void> {
  if (!fieldsLookValid()) {
    return
  }
  if (
    !baseUrl.value.trim() ||
    !modelName.value.trim() ||
    (!apiKey.value.trim() && !saved.value?.api_key_masked)
  ) {
    notify.errorKey('settings.models.incomplete')
    return
  }
  const stamp = draftStamp()
  probing.value = true
  try {
    const result = await probePersonalLlm(draftBody())
    if (result.online && stamp === draftStamp()) {
      testedStamp.value = stamp
      clearServerField()
      notify.successKey('settings.models.probeOk')
    } else if (result.online) {
      notify.successKey('settings.models.probeOk')
    } else {
      notifyProviderFailure(result.error_kind, result.error, result.error_param)
    }
  } catch (err) {
    notify.error(httpErrorDetail(err) || t('settings.models.probeFail'))
  } finally {
    probing.value = false
  }
}

async function loadModels(): Promise<void> {
  if (!fieldsLookValid()) {
    return
  }
  if (!baseUrl.value.trim() || (!apiKey.value.trim() && !saved.value?.api_key_masked)) {
    notify.errorKey('settings.models.incomplete')
    return
  }
  listing.value = true
  try {
    const result = await listPersonalLlmModels(draftBody())
    const listed = result.models.filter((id) => personalModelKind(id) !== 'skip')
    modelOptions.value = listed
    if (result.error_kind || result.error) {
      notifyProviderFailure(result.error_kind, result.error, result.error_param)
      return
    }
    if (!listed.length) {
      notify.errorKey('settings.models.fetchModelsEmpty')
    }
  } catch (err) {
    notify.error(httpErrorDetail(err) || t('settings.models.fetchModelsFail'))
  } finally {
    listing.value = false
  }
}

watch(apiType, () => {
  syncProtocolUrl()
})

watch([provider, apiType, baseUrl, apiKey, modelName], () => {
  testedStamp.value = ''
  clearServerField()
})

async function remove(): Promise<void> {
  try {
    await swissGlassConfirm(t('settings.models.removeConfirm'), t('settings.models.remove'), {
      type: 'warning',
      confirmButtonText: t('settings.models.remove'),
    })
  } catch {
    return
  }
  saving.value = true
  try {
    saved.value = await clearPersonalLlm()
    editing.value = true
    usingPlatform.value = true
    await authStore.refreshUserProfile({ bypassThrottle: true })
    notify.successKey('settings.models.removed')
  } catch (err) {
    notify.error(httpErrorDetail(err) || t('settings.models.loadFail'))
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="space-y-4">
    <p
      v-if="loading"
      class="language-settings-swiss__hint m-0"
    >
      <I18nText k="settings.models.loading" />
    </p>

    <template v-else-if="saved?.enabled && !editing">
      <div class="models-card">
        <img
          class="models-card__logo"
          :src="savedLogo"
          alt=""
        />
        <div class="min-w-0 flex-1">
          <div class="models-card__title">{{ saved.model }}</div>
          <div class="models-card__meta">
            <I18nText :k="personalLlmPreset(saved.provider).labelKey" />
          </div>
          <div
            v-if="saved.api_key_masked"
            class="models-card__meta"
          >
            <I18nText
              k="settings.models.savedKey"
              :params="{ masked: saved.api_key_masked }"
            />
          </div>
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          @click="beginReplace"
        >
          <I18nText k="settings.models.replace" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          :disabled="saving"
          @click="remove"
        >
          <I18nText k="settings.models.remove" />
        </button>
      </div>
    </template>

    <template v-else-if="!loading">
      <SettingsModelPlatformMenu
        :using-platform="usingPlatform"
        :provider="provider"
        @choose-platform="choosePlatform"
        @choose-provider="chooseProvider"
      />

      <p
        v-if="usingPlatform && saved?.provider"
        class="language-settings-swiss__hint m-0"
      >
        <I18nText k="settings.models.platformKept" />
      </p>

      <template v-if="!usingPlatform">
        <div class="models-field">
          <div class="language-settings-swiss__kicker">
            <I18nText k="settings.models.protocol" />
          </div>
          <AdminSwissSegmented
            v-model="apiType"
            block
            equal
            :aria-label="t('settings.models.protocol')"
            :options="protocolOptions"
          />
        </div>

        <label class="models-field">
          <span class="language-settings-swiss__kicker"
            ><I18nText k="settings.models.baseUrl"
          /></span>
          <input
            v-model="baseUrl"
            type="text"
            inputmode="url"
            spellcheck="false"
            class="models-input"
            :class="{ 'is-invalid': issueFor('url') }"
            autocomplete="off"
            :placeholder="urlPlaceholder"
            @blur="touch('url')"
          />
          <p
            v-if="issueFor('url')"
            class="models-field__error"
          >
            <I18nText :k="issueFor('url')" />
          </p>
        </label>
        <label class="models-field">
          <span class="language-settings-swiss__kicker"
            ><I18nText k="settings.models.apiKey"
          /></span>
          <input
            v-model="apiKey"
            type="password"
            class="models-input"
            :class="{ 'is-invalid': issueFor('key') }"
            autocomplete="new-password"
            :placeholder="keyPlaceholder"
            @blur="touch('key')"
          />
          <p
            v-if="issueFor('key')"
            class="models-field__error"
          >
            <I18nText :k="issueFor('key')" />
          </p>
        </label>
        <SettingsModelDefaults
          v-model="modelName"
          v-model:speech-in="speechIn"
          v-model:speech-out="speechOut"
          :models="modelOptions"
          :invalid="Boolean(issueFor('model'))"
          :error-key="issueFor('model')"
          :placeholder="selectedPreset.modelHint || t('settings.models.modelPlaceholder')"
          :system-label-key="
            provider === 'volcengine' ? 'settings.models.endpoint' : 'settings.models.systemModel'
          "
          :listing="listing"
          :busy="probing || saving"
          @blur="touch('model')"
          @fetch="loadModels"
        />

        <p
          v-if="formReady && !canSave"
          class="language-settings-swiss__hint m-0"
        >
          <I18nText k="settings.models.testRequired" />
        </p>
      </template>
      <div class="flex flex-wrap justify-end gap-2 pt-1">
        <button
          v-if="saved?.enabled"
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          @click="editing = false"
        >
          <I18nText k="settings.models.cancel" />
        </button>
        <button
          v-if="!usingPlatform"
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          :disabled="probing || saving || !formReady"
          @click="probe"
        >
          <I18nText k="settings.models.probe" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary"
          :disabled="saving || !canSave"
          @click="save"
        >
          <I18nText k="settings.models.save" />
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.models-card {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.models-card__logo {
  width: 1.5rem;
  height: 1.5rem;
  flex: none;
  object-fit: contain;
}

.models-card,
.models-input {
  border: 1px solid var(--swiss-border-strong, #d6d3d1);
  border-radius: 0.75rem;
  background: #fff;
  width: 100%;
  padding: 0.7rem 0.85rem;
}

.models-card__title {
  font-weight: 600;
  color: #1c1917;
}

.models-card__meta {
  color: #78716c;
  font-size: 0.75rem;
}

.models-field {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.models-input {
  font: inherit;
  color: inherit;
}

.models-input.is-invalid {
  border-color: #dc2626;
}

.models-field__error {
  margin: 0;
  color: #dc2626;
  font-size: 0.75rem;
}
</style>

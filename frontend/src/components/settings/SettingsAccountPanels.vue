<script setup lang="ts">
/**
 * Account, security, and plugin tabs. Nested dialogs stay mounted while Settings is open.
 */
import { computed, ref, toRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { Brain, FileText, KeyRound, Loader2 } from '@lucide/vue'

import chromeLogo from '@/assets/plugin-logos/chrome.svg'
import wechatLogo from '@/assets/plugin-logos/wechat.svg'
import workbuddyLogo from '@/assets/plugin-logos/workbuddy.svg'
import ApiTokenModal from '@/components/auth/ApiTokenModal.vue'
import AvatarSelectModal from '@/components/auth/AvatarSelectModal.vue'
import ChangePasswordForm from '@/components/auth/ChangePasswordForm.vue'
import ChangePhoneModal from '@/components/auth/ChangePhoneModal.vue'
import DingTalkPairModal from '@/components/auth/DingTalkPairModal.vue'
import LoginDevicesModal from '@/components/auth/LoginDevicesModal.vue'
import OAuthQrLoginModal from '@/components/auth/OAuthQrLoginModal.vue'
import SetPasswordWithSmsModal from '@/components/auth/SetPasswordWithSmsModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useNotifications } from '@/composables'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import GlassesBindModal from '@/components/settings/GlassesBindModal.vue'

import SettingsAccountBindings from './SettingsAccountBindings.vue'
import SettingsAskDownloadLocationSection from './SettingsAskDownloadLocationSection.vue'
import SettingsClientShellSection from './SettingsClientShellSection.vue'
import SettingsModelsPanel from './SettingsModelsPanel.vue'
import { type AccountSettingsSection, useAccountSettings } from './useAccountSettings'

const props = defineProps<{
  open: boolean
  section: AccountSettingsSection
}>()

const emit = defineEmits<{
  success: []
  close: []
}>()

const router = useRouter()
const form = useAccountSettings(toRef(props, 'open'), () => emit('success'))
const notify = useNotifications()
const showModels = ref(false)

const personalModel = computed(() => {
  const user = form.authStore.user
  if (!user?.personalLlmEnabled) {
    return ''
  }
  return (user.personalLlmModel || '').trim()
})

watch(
  () => props.open,
  (open) => {
    if (!open) {
      showModels.value = false
    }
  }
)

const showChangePasswordForm = computed(() => !form.isBayiSsoSubject && !form.needsSetLoginPassword)

function openBrowserPluginPage(): void {
  emit('close')
  void router.push('/browser-plugin')
}

async function copyWorkbuddyConnectorHint(): Promise<void> {
  try {
    await navigator.clipboard.writeText(form.t('auth.copyWorkbuddyConnectorHint'))
    notify.success(form.t('auth.copyWorkbuddyConnectorDone'))
  } catch {
    notify.error(form.t('auth.apiTokenCopyFailed'))
  }
}
</script>

<template>
  <div>
    <div
      v-show="section === 'account'"
      class="space-y-6 user-settings-tab-pad"
    >
      <div>
        <div class="language-settings-swiss__kicker">
          <I18nText k="auth.accountAvatar" />
        </div>
        <div class="flex flex-wrap items-center gap-4">
          <img
            v-if="form.currentAvatarSrc"
            :src="form.currentAvatarSrc"
            alt=""
            class="h-16 w-16 rounded-full object-cover shrink-0"
          />
          <div
            v-else
            class="text-5xl shrink-0 mg-user-avatar-emoji"
          >
            {{ form.currentAvatar }}
          </div>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary shrink-0"
            @click="form.openAvatarModal"
          >
            <I18nText k="common.edit" />
          </button>
        </div>
      </div>

      <SettingsClientShellSection />

      <SettingsAskDownloadLocationSection />

      <div class="space-y-4">
        <div>
          <label
            class="language-settings-swiss__kicker"
            for="account-info-name"
          >
            <I18nText k="auth.accountDisplayName" />
          </label>
          <div class="flex flex-wrap items-center gap-2">
            <div
              class="account-name-field min-w-0 flex-1"
              :class="{ 'account-name-field--prompt': form.promptDisplayName }"
            >
              <input
                id="account-info-name"
                v-model="form.nameEdit"
                type="text"
                name="account-info-name"
                :placeholder="form.t('auth.accountNamePlaceholder')"
                class="swiss-glass-field__input w-full"
              />
            </div>
            <button
              type="button"
              class="mind-map-side-rail-btn mind-map-side-rail-btn--primary shrink-0"
              :disabled="form.nameSaving"
              @click="form.saveDisplayName"
            >
              <Loader2
                v-if="form.nameSaving"
                class="w-3.5 h-3.5 animate-spin"
              />
              <I18nText k="auth.accountNameSave" />
            </button>
          </div>
        </div>

        <div>
          <label
            class="language-settings-swiss__kicker"
            for="account-info-login"
          >
            <I18nText :k="form.accountLoginLabelKey" />
          </label>
          <div class="flex flex-wrap items-center gap-2">
            <input
              id="account-info-login"
              :value="form.accountLoginValue || form.t('auth.notSet')"
              type="text"
              name="account-info-login"
              disabled
              class="swiss-glass-field__input min-w-0 flex-1"
            />
            <button
              v-if="form.canChangePhone"
              type="button"
              class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary shrink-0"
              @click="form.openChangePhoneModal"
            >
              <I18nText k="auth.changePhoneButton" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <div
      v-show="section === 'security'"
      class="space-y-6"
    >
      <div v-if="form.canChangePhone && form.needsSetLoginPassword">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary w-full"
          @click="form.openSetPasswordSmsModal"
        >
          <I18nText k="auth.setPasswordWithSms" />
        </button>
      </div>
      <ChangePasswordForm
        v-else-if="showChangePasswordForm"
        :active="open && section === 'security'"
      >
        <template #before-actions>
          <SettingsAccountBindings
            v-if="form.showAccountBindingsSection"
            :form="form"
          />
        </template>
        <template #aside>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
            @click="form.showLoginDevicesModal = true"
          >
            <I18nText k="auth.loginDevicesButton" />
          </button>
        </template>
      </ChangePasswordForm>

      <SettingsAccountBindings
        v-if="form.showAccountBindingsSection && !showChangePasswordForm"
        :form="form"
      />

      <div v-if="form.isBayiSsoSubject || form.needsSetLoginPassword">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          @click="form.showLoginDevicesModal = true"
        >
          <I18nText k="auth.loginDevicesButton" />
        </button>
      </div>
    </div>

    <div
      v-show="section === 'plugins'"
      class="space-y-3 user-settings-tab-pad"
    >
      <div class="language-settings-swiss__kicker">
        <I18nText k="auth.accountPlugin" />
      </div>
      <div class="plugin-card-grid">
        <a
          v-if="form.canUseApiToken"
          class="plugin-card"
          :href="form.openclawSkillZipUrl"
          :title="form.t('auth.downloadOpenclawSkillHint')"
          download
        >
          <span class="plugin-card__icon plugin-card__icon--logo">
            <img
              :src="workbuddyLogo"
              alt=""
            />
          </span>
          <I18nText
            k="auth.downloadOpenclawSkill"
            dense
            align="center"
          />
        </a>
        <button
          v-if="form.canUseApiToken"
          type="button"
          class="plugin-card"
          :title="form.t('auth.copyWorkbuddyConnectorHint')"
          @click="copyWorkbuddyConnectorHint"
        >
          <span class="plugin-card__icon plugin-card__icon--logo">
            <img
              :src="workbuddyLogo"
              alt=""
            />
          </span>
          <I18nText
            k="auth.copyWorkbuddyConnector"
            dense
            align="center"
          />
        </button>
        <button
          v-if="form.canUseChromeExtension"
          type="button"
          class="plugin-card"
          @click="openBrowserPluginPage"
        >
          <span class="plugin-card__icon plugin-card__icon--logo">
            <img
              :src="chromeLogo"
              alt=""
            />
          </span>
          <I18nText
            k="auth.downloadChromeExtension"
            dense
            align="center"
          />
        </button>
        <a
          v-if="form.featureWordAddin && form.canUseChromeExtension"
          class="plugin-card"
          :href="form.wordAddinZipUrl"
          download
        >
          <span class="plugin-card__icon plugin-card__icon--word">
            <FileText />
          </span>
          <I18nText
            k="auth.downloadWordAddin"
            dense
            align="center"
          />
        </a>
        <a
          class="plugin-card"
          :href="form.fileReaderZipUrl"
          :title="form.t('auth.downloadFileReaderHint')"
          download
        >
          <span class="plugin-card__icon plugin-card__icon--logo">
            <img
              :src="wechatLogo"
              alt=""
            />
          </span>
          <I18nText
            k="auth.downloadFileReader"
            dense
            align="center"
          />
        </a>
        <button
          v-if="form.canUseApiToken"
          type="button"
          class="plugin-card"
          @click="form.showApiTokenModal = true"
        >
          <span class="plugin-card__icon plugin-card__icon--token">
            <KeyRound />
          </span>
          <I18nText
            k="auth.apiTokenButton"
            dense
            align="center"
          />
        </button>
        <button
          type="button"
          class="plugin-card"
          @click="showModels = true"
        >
          <span class="plugin-card__icon plugin-card__icon--model">
            <Brain />
          </span>
          <I18nText
            k="settings.models.open"
            dense
            align="center"
          />
          <span
            v-if="personalModel"
            class="plugin-card__meta"
            >{{ personalModel }}</span
          >
        </button>
      </div>
    </div>

    <AvatarSelectModal
      v-model:visible="form.showAvatarModal"
      @success="form.handleAvatarSuccess"
    />
    <ChangePhoneModal
      v-model:visible="form.showChangePhoneModal"
      @success="form.handlePhoneChangeSuccess"
    />
    <SetPasswordWithSmsModal
      v-model:visible="form.showSetPasswordSmsModal"
      @success="emit('success')"
    />
    <ApiTokenModal
      v-if="form.canUseApiToken"
      v-model:visible="form.showApiTokenModal"
    />
    <LoginDevicesModal v-model:visible="form.showLoginDevicesModal" />
    <OAuthQrLoginModal
      v-model:visible="form.showOAuthBindModal"
      invite-code=""
      mode="bind"
      initial-provider="wechat"
      lock-provider
      @success="form.handleOAuthBindSuccess"
    />
    <DingTalkPairModal
      v-model="form.showBindDingTalkModal"
      mode="bind"
      :linked-staff-id="form.dingtalkStaffMasked"
      @completed="form.handleDingtalkBindCompleted"
    />
    <SwissGlassDialog
      v-model="showModels"
      :ribbon="form.t('settings.tabs.plugins')"
      ribbon-key="settings.tabs.plugins"
      :title="form.t('settings.models.open')"
      title-key="settings.models.open"
      :line1="form.t('settings.models.hint')"
      line1-key="settings.models.hint"
      width="min(36rem, 96vw)"
      dialog-class="language-settings-swiss"
    >
      <SettingsModelsPanel />
    </SwissGlassDialog>
    <GlassesBindModal
      v-model="form.showGlassesBindModal"
      @completed="form.handleGlassesBindCompleted"
    />
    <DingTalkPairModal
      v-model="form.showUnbindDingTalkModal"
      mode="unbind"
      :linked-staff-id="form.dingtalkStaffMasked"
      @completed="form.handleDingtalkBindCompleted"
    />
  </div>
</template>

<style scoped>
@property --account-name-border-angle {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}

.account-name-field--prompt {
  border-radius: 12px;
  padding: 2px;
  background: conic-gradient(
    from var(--account-name-border-angle) at 50% 50%,
    #bfdbfe 0deg,
    #2563eb 140deg,
    #38bdf8 220deg,
    #bfdbfe 360deg
  );
  animation: account-name-border-travel 2.2s linear infinite;
}

.account-name-field--prompt .swiss-glass-field__input {
  display: block;
}

@keyframes account-name-border-travel {
  to {
    --account-name-border-angle: 360deg;
  }
}

@media (prefers-reduced-motion: reduce) {
  .account-name-field--prompt {
    animation: none;
    background: #2563eb;
  }
}

.plugin-card-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.625rem;
}

.plugin-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.55rem;
  min-height: 7.15rem;
  margin: 0;
  padding: 0.85rem 0.6rem 0.7rem;
  border: 1px solid rgb(255 255 255 / 0.9);
  border-radius: 16px;
  background: rgb(255 255 255 / 0.72);
  box-shadow:
    inset 0 0 0 1px rgb(226 232 240 / 0.9),
    0 1px 2px rgb(15 23 42 / 0.04);
  color: var(--ai-ink, #1f2937);
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.35;
  text-align: center;
  text-decoration: none;
  cursor: pointer;
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.plugin-card:hover {
  border-color: #fff;
  background: #fff;
  box-shadow:
    inset 0 0 0 1px rgb(226 232 240 / 0.95),
    0 8px 18px rgb(15 23 42 / 0.06);
}

.plugin-card:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.plugin-card :deep(.i18n-label) {
  width: 100%;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.35;
}

.plugin-card__icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 12px;
  color: #fff;
}

.plugin-card__icon :deep(svg) {
  width: 1.15rem;
  height: 1.15rem;
}

.plugin-card__icon--logo {
  overflow: visible;
  border-radius: 0;
  background: transparent;
}

.plugin-card__icon--logo img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  object-position: center;
}

.plugin-card__icon--word {
  background: #4f46e5;
}

.plugin-card__icon--token {
  background: #57534e;
}

.plugin-card__icon--model {
  background: var(--ai-ribbon-fill, linear-gradient(90deg, #3b82f6 0%, #7c5cbf 100%));
}

.plugin-card__meta {
  max-width: 100%;
  margin-top: -0.2rem;
  overflow: hidden;
  color: var(--lang-settings-muted, #78716c);
  font-size: 0.6875rem;
  font-weight: 500;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

:global(.dark) .plugin-card {
  border-color: rgb(255 255 255 / 0.16);
  background: rgb(15 23 42 / 0.35);
  color: #f8fafc;
  box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.08);
}

:global(.dark) .plugin-card:hover {
  border-color: rgb(255 255 255 / 0.28);
  background: rgb(255 255 255 / 0.1);
}

:global(.dark) .plugin-card__meta {
  color: #94a3b8;
}

@media (prefers-reduced-motion: reduce) {
  .plugin-card {
    transition: none;
  }
}
</style>

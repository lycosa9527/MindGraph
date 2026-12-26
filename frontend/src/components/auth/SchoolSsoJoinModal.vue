<script setup lang="ts">
/**
 * 校外登录 → 加入我们: Swiss glass modal with loaded jump URL and contact QRs.
 */
import { computed, ref } from 'vue'

import wechatMpQr from '@/assets/contact/wechat-mp-qr.png'
import wecomCsQr from '@/assets/contact/wecom-cs-qr.png'
import AuthContactConsultModal from '@/components/auth/AuthContactConsultModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassCard from '@/components/common/SwissGlassCard.vue'
import { useLanguage } from '@/composables'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type SchoolSsoJoin,
  schoolSsoJoinCallbackUrl,
  schoolSsoJoinJumpUrl,
} from '@/utils/schoolSsoPortal'

const visible = defineModel<boolean>({ required: true })

const props = defineProps<{
  join: SchoolSsoJoin
  origin: string
}>()

const { t } = useLanguage()
const notify = useNotifications()
const showConsult = ref(false)

const jumpUrl = computed(() => schoolSsoJoinJumpUrl(props.join, props.origin))
const callbackUrl = computed(() => schoolSsoJoinCallbackUrl(props.join, props.origin))
const wecomSrc = computed(() => (props.join.wecom_qr_url || '').trim() || wecomCsQr)
const mpSrc = computed(() => (props.join.mp_qr_url || '').trim() || wechatMpQr)
const titleKey = computed(() => props.join.name_key || 'auth.schoolSso.joinUs')
const hintKey = computed(() => props.join.hint_key || 'auth.schoolSso.joinHint')

async function copyUrl(value: string): Promise<void> {
  if (!value) {
    return
  }
  try {
    await navigator.clipboard.writeText(value)
    notify.successKey('auth.schoolSso.copied', 2500)
  } catch {
    notify.errorKey('auth.schoolSso.copyFailed', 2500)
  }
}
</script>

<template>
  <SwissGlassCard
    v-model="visible"
    ribbon=""
    :title="t(titleKey)"
    :title-key="titleKey"
    :line1="t(hintKey)"
    :line1-key="hintKey"
    show-close
    card-class="auth-contact-card school-sso-join-card"
  >
    <div class="school-sso-join">
      <p class="school-sso-join__need">
        <I18nText k="auth.schoolSso.joinNeed" />
      </p>
      <div
        v-if="jumpUrl"
        class="school-sso-join__url"
      >
        <p class="school-sso-join__label">
          <I18nText k="auth.schoolSso.startUrlLabel" />
        </p>
        <code class="school-sso-join__code">{{ jumpUrl }}</code>
        <button
          type="button"
          class="school-sso-join__copy"
          @click="copyUrl(jumpUrl)"
        >
          <I18nText k="auth.schoolSso.copy" />
        </button>
      </div>
      <div
        v-if="callbackUrl"
        class="school-sso-join__url"
      >
        <p class="school-sso-join__label">
          <I18nText k="auth.schoolSso.callbackUrlLabel" />
        </p>
        <code class="school-sso-join__code">{{ callbackUrl }}</code>
        <button
          type="button"
          class="school-sso-join__copy"
          @click="copyUrl(callbackUrl)"
        >
          <I18nText k="auth.schoolSso.copy" />
        </button>
      </div>
      <div class="school-sso-join__qrs">
        <figure class="school-sso-join__qr">
          <img
            :src="wecomSrc"
            :alt="t('thinkingCoins.school.wecomAlt')"
            width="112"
            height="112"
            decoding="async"
          />
          <figcaption>
            <I18nText k="thinkingCoins.school.wecomTitle" />
          </figcaption>
        </figure>
        <figure class="school-sso-join__qr">
          <img
            :src="mpSrc"
            :alt="t('thinkingCoins.school.mpAlt')"
            width="112"
            height="112"
            decoding="async"
          />
          <figcaption>
            <I18nText k="thinkingCoins.school.mpName" />
          </figcaption>
        </figure>
      </div>
      <button
        type="button"
        class="school-sso-join__contact"
        @click="showConsult = true"
      >
        <I18nText k="auth.schoolSso.joinContact" />
      </button>
    </div>
  </SwissGlassCard>
  <AuthContactConsultModal v-model="showConsult" />
</template>

<style scoped>
.school-sso-join {
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
  padding: 1.35rem 1.35rem 1.25rem;
}

.school-sso-join__need,
.school-sso-join__label {
  margin: 0;
  color: #475569;
  font-size: 0.8125rem;
  line-height: 1.45;
}

.school-sso-join__url {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.school-sso-join__code {
  display: block;
  padding: 0.55rem 0.65rem;
  border: 1px solid #e2e8f0;
  border-radius: 0.65rem;
  background: #f8fafc;
  color: #1e293b;
  font-size: 0.75rem;
  line-height: 1.4;
  word-break: break-all;
}

.school-sso-join__copy,
.school-sso-join__contact {
  align-self: flex-start;
  padding: 0.4rem 0.75rem;
  border: 1px solid #c7d2fe;
  border-radius: 999px;
  background: #eef2ff;
  color: #4338ca;
  font-size: 0.8125rem;
  font-weight: 600;
  cursor: pointer;
}

.school-sso-join__qrs {
  display: flex;
  gap: 1rem;
}

.school-sso-join__qr {
  margin: 0;
  text-align: center;
}

.school-sso-join__qr img {
  display: block;
  width: 112px;
  height: 112px;
  border: 1px solid #e2e8f0;
  border-radius: 0.65rem;
  background: #fff;
}

.school-sso-join__qr figcaption {
  margin-top: 0.35rem;
  color: #64748b;
  font-size: 0.75rem;
}
</style>

<style>
.swiss-glass-card.school-sso-join-card {
  width: min(94vw, 32rem);
}
</style>

<script setup lang="ts">
/**
 * Shared consultation inquiry: topic chips, contact fields, optional WeCom card.
 */
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { Search } from '@lucide/vue'

import wechatMpQr from '@/assets/contact/wechat-mp-qr.png'
import wecomCsQr from '@/assets/contact/wecom-cs-qr.png'
import AuthDualInput from '@/components/auth/AuthDualInput.vue'
import { useLanguage } from '@/composables'
import { notify } from '@/composables/core/notifications'
import { useAuthStore } from '@/stores'
import { apiRequest } from '@/utils/apiClient'
import {
  SCHOOL_CONSULT_LIMITS,
  SCHOOL_CONSULT_TOPIC_IDS,
  type SchoolConsultTopicId,
  consultProfileFromAccount,
  noteRequiredForTopics,
  organizationRequiredForTopics,
  schoolConsultValidationMessageKey,
  validateSchoolConsultForm,
} from '@/utils/schoolConsultValidation'

const props = withDefaults(
  defineProps<{
    /** Pre-select these topics when the form mounts / resets. */
    initialTopics?: SchoolConsultTopicId[]
    /** Use AuthDualInput bilingual hints (landing `/auth`). */
    dualInput?: boolean
    /** Show WeCom QR card beside / under the form. */
    showWecomCard?: boolean
    /** Landing contact sheet matching the consult mock. */
    sheet?: boolean
  }>(),
  {
    initialTopics: () => [],
    dualInput: false,
    showWecomCard: true,
    sheet: false,
  }
)

const emit = defineEmits<{ success: [] }>()

const { t } = useLanguage()
const authStore = useAuthStore()
const submitting = ref(false)

const form = reactive({
  name: '',
  phone: '',
  organization: '',
  note: '',
  topics: [] as SchoolConsultTopicId[],
})

const orgRequired = computed(() => organizationRequiredForTopics(form.topics))
const noteRequired = computed(() => noteRequiredForTopics(form.topics))
const orgPlaceholderKey = computed(() =>
  orgRequired.value ? 'thinkingCoins.school.fieldOrg' : 'thinkingCoins.school.fieldOrgOptional'
)
const notePlaceholderKey = computed(() =>
  noteRequired.value ? 'thinkingCoins.school.fieldNoteRequired' : 'thinkingCoins.school.fieldNote'
)

function profilePrefill(): { name: string; phone: string; organization: string } {
  const user = authStore.user
  return consultProfileFromAccount({
    username: user?.username,
    phone: user?.phone,
    schoolName: user?.schoolName,
  })
}

function applyProfilePrefill(options?: { onlyEmpty?: boolean }): void {
  const onlyEmpty = options?.onlyEmpty === true
  const prefill = profilePrefill()
  if (!onlyEmpty || !form.name.trim()) {
    form.name = prefill.name
  }
  if (!onlyEmpty || !form.phone.trim()) {
    form.phone = prefill.phone
  }
  if (!onlyEmpty || !form.organization.trim()) {
    form.organization = prefill.organization
  }
}

function resetForm(): void {
  applyProfilePrefill()
  form.note = ''
  form.topics = [...props.initialTopics]
}

function toggleTopic(topic: SchoolConsultTopicId): void {
  const index = form.topics.indexOf(topic)
  if (index >= 0) {
    form.topics.splice(index, 1)
    return
  }
  if (form.topics.length >= SCHOOL_CONSULT_LIMITS.topics) {
    return
  }
  form.topics.push(topic)
}

function isTopicSelected(topic: SchoolConsultTopicId): boolean {
  return form.topics.includes(topic)
}

async function submitConsultation(): Promise<void> {
  if (submitting.value) {
    return
  }

  const validated = validateSchoolConsultForm({
    name: form.name,
    phone: form.phone,
    organization: form.organization,
    note: form.note,
    topics: form.topics,
  })
  if (!validated.ok) {
    notify.warningKey(schoolConsultValidationMessageKey(validated.error))
    return
  }

  submitting.value = true
  try {
    const { name, phone, organization, note, topics } = validated.values
    const response = await apiRequest('/api/auth/thinking-coins/school-consultation', {
      method: 'POST',
      body: JSON.stringify({
        name,
        phone,
        organization,
        note,
        topics,
      }),
    })
    if (response.ok) {
      notify.successKey('thinkingCoins.school.submitSuccess')
      resetForm()
      emit('success')
      return
    }
    if (response.status === 422) {
      notify.warningKey('thinkingCoins.school.validationInvalid')
      return
    }
    if (response.status === 429) {
      notify.errorKey('thinkingCoins.school.submitRateLimit')
      return
    }
    if (response.status === 503) {
      notify.errorKey('thinkingCoins.school.submitNotConfigured')
      return
    }
    notify.errorKey('thinkingCoins.school.submitFailed')
  } catch {
    notify.errorKey('thinkingCoins.school.submitFailed')
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  resetForm()
})

watch(
  () => [authStore.user?.username, authStore.user?.phone, authStore.user?.schoolName] as const,
  () => {
    applyProfilePrefill({ onlyEmpty: true })
  }
)

defineExpose({ resetForm })
</script>

<template>
  <div
    class="consult-inquiry"
    :class="{ 'consult-inquiry--sheet': sheet }"
  >
    <form
      class="consult-inquiry__form"
      @submit.prevent="submitConsultation"
    >
      <div class="consult-inquiry__topics">
        <p class="consult-inquiry__topics-label">
          <I18nText k="thinkingCoins.school.topicsLabel" />
        </p>
        <div
          class="consult-inquiry__chips"
          role="group"
          :aria-label="t('thinkingCoins.school.topicsLabel')"
        >
          <button
            v-for="topic in SCHOOL_CONSULT_TOPIC_IDS"
            :key="topic"
            type="button"
            class="consult-inquiry__chip"
            :class="{ 'consult-inquiry__chip--active': isTopicSelected(topic) }"
            :aria-pressed="isTopicSelected(topic)"
            @click="toggleTopic(topic)"
          >
            <I18nText :k="`thinkingCoins.school.topic.${topic}`" />
          </button>
        </div>
      </div>

      <div class="consult-inquiry__fields">
        <template v-if="dualInput">
          <AuthDualInput
            id="consult-inquiry-name"
            v-model="form.name"
            type="text"
            required
            autocomplete="name"
            :maxlength="SCHOOL_CONSULT_LIMITS.name"
            placeholder-key="thinkingCoins.school.fieldName"
            input-class="consult-inquiry__input"
          />
          <AuthDualInput
            id="consult-inquiry-phone"
            v-model="form.phone"
            type="tel"
            inputmode="tel"
            required
            autocomplete="tel"
            :maxlength="SCHOOL_CONSULT_LIMITS.phone"
            placeholder-key="thinkingCoins.school.fieldPhone"
            input-class="consult-inquiry__input"
          />
          <AuthDualInput
            id="consult-inquiry-org"
            v-model="form.organization"
            type="text"
            :required="orgRequired"
            autocomplete="organization"
            :maxlength="SCHOOL_CONSULT_LIMITS.organization"
            :placeholder-key="orgPlaceholderKey"
            input-class="consult-inquiry__input"
          />
          <AuthDualInput
            id="consult-inquiry-note"
            v-model="form.note"
            multiline
            :rows="2"
            :required="noteRequired"
            :maxlength="SCHOOL_CONSULT_LIMITS.note"
            :placeholder-key="notePlaceholderKey"
            input-class="consult-inquiry__input consult-inquiry__textarea"
          />
        </template>
        <template v-else>
          <input
            v-model="form.name"
            type="text"
            required
            autocomplete="name"
            :maxlength="SCHOOL_CONSULT_LIMITS.name"
            class="consult-inquiry__input consult-inquiry__input--plain"
            :placeholder="t('thinkingCoins.school.fieldName')"
          />
          <input
            v-model="form.phone"
            type="tel"
            inputmode="tel"
            required
            autocomplete="tel"
            :maxlength="SCHOOL_CONSULT_LIMITS.phone"
            class="consult-inquiry__input consult-inquiry__input--plain"
            :placeholder="t('thinkingCoins.school.fieldPhone')"
          />
          <input
            v-model="form.organization"
            type="text"
            :required="orgRequired"
            autocomplete="organization"
            :maxlength="SCHOOL_CONSULT_LIMITS.organization"
            class="consult-inquiry__input consult-inquiry__input--plain"
            :placeholder="t(orgPlaceholderKey)"
          />
          <textarea
            v-model="form.note"
            rows="2"
            :required="noteRequired"
            :maxlength="SCHOOL_CONSULT_LIMITS.note"
            class="consult-inquiry__input consult-inquiry__input--plain consult-inquiry__textarea"
            :placeholder="t(notePlaceholderKey)"
          />
        </template>
      </div>

      <button
        type="submit"
        class="consult-inquiry__submit"
        :class="{ 'consult-inquiry__submit--auth': dualInput }"
        :disabled="submitting"
      >
        <I18nText
          k="thinkingCoins.school.submit"
          :align="dualInput ? 'center' : undefined"
        />
      </button>
    </form>

    <div
      v-if="showWecomCard"
      class="consult-inquiry__rail"
    >
      <div class="consult-inquiry__rail-inner">
        <aside class="consult-inquiry__wecom">
          <div class="consult-inquiry__wecom-head">
            <p class="consult-inquiry__wecom-title">
              <I18nText k="thinkingCoins.school.wecomTitle" />
            </p>
            <p class="consult-inquiry__wecom-hint">
              <I18nText k="thinkingCoins.school.wecomHint" />
            </p>
          </div>
          <div class="consult-inquiry__qr-frame">
            <img
              class="consult-inquiry__wecom-card"
              :src="wecomCsQr"
              :alt="t('thinkingCoins.school.wecomAlt')"
              width="192"
              height="192"
              decoding="async"
            />
          </div>
          <p class="consult-inquiry__wecom-brand">
            <span
              class="consult-inquiry__wecom-live"
              aria-hidden="true"
            />
            <I18nText k="thinkingCoins.school.wecomBrand" />
          </p>
        </aside>
        <aside class="consult-inquiry__mp">
          <img
            class="consult-inquiry__mp-qr"
            :src="wechatMpQr"
            :alt="t('thinkingCoins.school.mpAlt')"
            width="72"
            height="72"
            decoding="async"
          />
          <div class="consult-inquiry__mp-copy">
            <p class="consult-inquiry__mp-search">
              <I18nText k="thinkingCoins.school.mpSearch" />
            </p>
            <p class="consult-inquiry__mp-pill">
              <Search
                class="consult-inquiry__mp-icon"
                :size="13"
                :stroke-width="2.4"
              />
              <I18nText k="thinkingCoins.school.mpName" />
            </p>
          </div>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.consult-inquiry {
  display: grid;
  gap: 1.25rem;
}

@media (min-width: 640px) {
  .consult-inquiry {
    grid-template-columns: minmax(0, 1fr) minmax(11rem, 13.5rem);
    align-items: start;
  }
}

.consult-inquiry__form {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0.85rem;
}

.consult-inquiry__topics-label {
  margin: 0 0 0.55rem;
  font-size: 0.8125rem;
  font-weight: 600;
  color: #334155;
}

.consult-inquiry__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.consult-inquiry__chip {
  border: 1px solid #e2e8f0;
  border-radius: 999px;
  background: #f8fafc;
  padding: 0.35rem 0.75rem;
  font-size: 0.75rem;
  font-weight: 600;
  line-height: 1.3;
  color: #475569;
  cursor: pointer;
  transition:
    background 0.12s ease,
    border-color 0.12s ease,
    color 0.12s ease;
}

.consult-inquiry__chip:hover {
  border-color: #cbd5e1;
  background: #fff;
}

.consult-inquiry__chip--active {
  border-color: #6366f1;
  background: #eef2ff;
  color: #3730a3;
}

.consult-inquiry__fields {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.consult-inquiry :deep(.consult-inquiry__input) {
  width: 100%;
  border-radius: 0.85rem;
  border: 0;
  background: #eef2ff;
  padding: 0.75rem 1rem;
  font-size: 0.9rem;
  color: #0f172a;
  outline: none;
  transition:
    background 0.15s ease,
    box-shadow 0.15s ease;
}

.consult-inquiry :deep(.consult-inquiry__input::placeholder) {
  color: #94a3b8;
}

.consult-inquiry :deep(.consult-inquiry__input:focus) {
  background: #fff;
  box-shadow: 0 0 0 3px rgb(99 102 241 / 0.16);
}

.consult-inquiry__input--plain {
  border: 1px solid #e7e5e4 !important;
  border-radius: 0.75rem !important;
  background: #fff !important;
  padding: 0.625rem 0.875rem !important;
  font-size: 0.875rem !important;
  color: #1c1917 !important;
}

.consult-inquiry__input--plain:focus {
  border-color: #d6d3d1 !important;
  box-shadow: 0 0 0 3px rgba(28, 25, 23, 0.06) !important;
}

.consult-inquiry :deep(.consult-inquiry__textarea),
.consult-inquiry__textarea {
  resize: vertical;
  min-height: 5.5rem;
}

.consult-inquiry__submit {
  align-self: flex-start;
  border: none;
  border-radius: 0.5rem;
  padding: 0.4375rem 0.875rem;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.25;
  color: #fff;
  background: #1c1917;
  cursor: pointer;
  transition:
    background 0.12s ease,
    opacity 0.12s ease;
}

.consult-inquiry__submit:hover:not(:disabled) {
  background: #292524;
}

.consult-inquiry__submit--auth {
  align-self: stretch;
  margin-top: 0.15rem;
  border-radius: 0.75rem;
  padding: 0.85rem 1rem;
  font-size: 0.95rem;
  font-weight: 700;
  background: linear-gradient(90deg, #3b82f6 0%, #7c5cbf 100%);
  box-shadow: 0 10px 24px rgb(99 102 241 / 0.28);
}

.consult-inquiry__submit--auth:hover:not(:disabled) {
  filter: brightness(1.05);
  background: linear-gradient(90deg, #3b82f6 0%, #7c5cbf 100%);
}

.consult-inquiry__submit:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.consult-inquiry__wecom {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.65rem;
  border-radius: 1rem;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  padding: 0.85rem 0.75rem 1rem;
}

.consult-inquiry__wecom-title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 700;
  color: #111827;
  text-align: center;
}

.consult-inquiry__wecom-hint {
  margin: 0.15rem 0 0;
  font-size: 0.72rem;
  line-height: 1.4;
  color: #6b7280;
  text-align: center;
}

.consult-inquiry__qr-frame {
  display: flex;
  justify-content: center;
  width: 100%;
  border-radius: 0.85rem;
  background: transparent;
  padding: 0.7rem;
}

.consult-inquiry__wecom-card {
  width: min(100%, 12rem);
  height: auto;
  border-radius: 0.35rem;
  background: #fff;
}

.consult-inquiry__wecom-brand {
  margin: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: #334155;
}

.consult-inquiry__wecom-live {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 999px;
  background: #22c55e;
}

.consult-inquiry--sheet {
  position: relative;
  align-items: stretch;
  grid-template-columns: minmax(0, 1fr) 15.75rem;
  gap: 1.5rem;
}

.consult-inquiry--sheet .consult-inquiry__form {
  gap: 1rem;
}

.consult-inquiry--sheet .consult-inquiry__topics-label {
  margin-bottom: 0.65rem;
  font-size: 0.875rem;
  font-weight: 700;
  color: #111827;
}

.consult-inquiry--sheet .consult-inquiry__chips {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.55rem;
}

.consult-inquiry--sheet .consult-inquiry__fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.65rem;
}

.consult-inquiry--sheet .consult-inquiry__fields > :nth-child(n + 3) {
  grid-column: 1 / -1;
}

.consult-inquiry--sheet .consult-inquiry__chip {
  width: 100%;
  border-color: #e5e7eb;
  background: #fff;
  padding: 0.5rem 0.65rem;
  font-size: 0.78rem;
  font-weight: 500;
  text-align: center;
  color: #4b5563;
}

.consult-inquiry--sheet .consult-inquiry__chip--active {
  border-color: #8b7cf6;
  background: #f5f3ff;
  color: #5b4cdb;
}

.consult-inquiry--sheet :deep(.consult-inquiry__input) {
  border: 1px solid #e5e7eb;
  border-radius: 0.7rem;
  background: #fff;
  padding: 0.72rem 0.9rem;
  font-size: 0.875rem;
  color: #111827;
}

.consult-inquiry--sheet :deep(.consult-inquiry__input::placeholder) {
  color: #c4c9d4;
}

.consult-inquiry--sheet :deep(.consult-inquiry__input:focus) {
  background: #fff;
  border-color: #c4b5fd;
  box-shadow: 0 0 0 3px rgb(139 124 246 / 0.16);
}

.consult-inquiry--sheet .consult-inquiry__submit--auth {
  border-radius: 0.7rem;
  padding: 0.85rem 1rem;
  font-weight: 650;
  background: linear-gradient(90deg, #7c6cf6 0%, #b06bff 100%);
  box-shadow: 0 10px 22px rgb(140 108 246 / 0.28);
}

.consult-inquiry__rail {
  min-width: 0;
}

.consult-inquiry__rail-inner {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0.65rem;
}

.consult-inquiry__mp {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  border-radius: 0.85rem;
  background: #fff;
  padding: 0.45rem 0.5rem;
}

.consult-inquiry__mp-qr {
  width: 4.25rem;
  height: 4.25rem;
  flex: 0 0 auto;
  object-fit: contain;
}

.consult-inquiry__mp-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 0.4rem;
}

.consult-inquiry__mp-search {
  margin: 0;
  font-size: 0.78rem;
  font-weight: 700;
  color: #111827;
}

.consult-inquiry__mp-pill {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
  border-radius: 0.35rem;
  background: #ebe4ff;
  padding: 0.28rem 0.4rem;
  color: #5b4cdb;
  font-size: 0.68rem;
  font-weight: 700;
  line-height: 1.2;
}

.consult-inquiry__mp-icon {
  flex: 0 0 auto;
}

.consult-inquiry--sheet .consult-inquiry__rail {
  position: relative;
  min-height: 0;
}

.consult-inquiry--sheet .consult-inquiry__rail-inner {
  position: absolute;
  inset: 0;
  min-height: 0;
  overflow: hidden;
}

.consult-inquiry--sheet .consult-inquiry__wecom {
  flex: 1 1 auto;
  justify-content: space-between;
  gap: 0.55rem;
  height: auto;
  min-height: 0;
  border: 0;
  border-radius: 1rem;
  background: #f4f1ff;
  padding: 0.85rem 0.85rem 0.75rem;
}

.consult-inquiry--sheet .consult-inquiry__mp {
  flex: 0 0 auto;
  border: 1px solid #e4dffc;
}

.consult-inquiry--sheet .consult-inquiry__wecom-head {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.consult-inquiry--sheet .consult-inquiry__qr-frame {
  flex: 1 1 0;
  align-items: center;
  min-height: 0;
  margin-block: 0;
  overflow: hidden;
  padding: 0.45rem;
}

.consult-inquiry--sheet .consult-inquiry__wecom-card {
  width: auto;
  max-width: 100%;
  max-height: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

@media (max-width: 720px) {
  .consult-inquiry--sheet {
    grid-template-columns: 1fr;
  }

  .consult-inquiry--sheet .consult-inquiry__rail-inner {
    position: static;
    inset: auto;
    overflow: visible;
  }

  .consult-inquiry--sheet .consult-inquiry__fields,
  .consult-inquiry--sheet .consult-inquiry__chips {
    grid-template-columns: 1fr 1fr;
  }

  .consult-inquiry--sheet .consult-inquiry__fields > :nth-child(n + 3) {
    grid-column: 1 / -1;
  }
}
</style>

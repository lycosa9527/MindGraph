<script setup lang="ts">
/**
 * Create organization dialog — Swiss minimal (stone palette, borderless inputs).
 */
import { computed, ref, watch } from 'vue'

import { Building2, Copy, Loader2, RefreshCw } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassCard from '@/components/common/SwissGlassCard.vue'
import { useLanguage, useNotifications, usePublicSiteUrl } from '@/composables'
import { useCreateAdminOrganization } from '@/composables/queries'
import {
  defaultOrganizationExpiresAtDate,
  generateInvitationCode,
  isValidInvitationCode,
  normalizeInvitationCodeInput,
  resolveSchoolCodeFromName,
} from '@/utils/invitationCode'

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'created', payload: { invitation_code?: string; name?: string }): void
}>()

const { t } = useLanguage()
const notify = useNotifications()
const { publicSiteUrl } = usePublicSiteUrl()
const createOrganization = useCreateAdminOrganization()

const isVisible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const isSubmitting = ref(false)
const form = ref({
  name: '',
  invitation_code: '',
  expires_at: '',
})

function resetForm() {
  form.value = {
    name: '',
    invitation_code: generateInvitationCode(),
    expires_at: defaultOrganizationExpiresAtDate(),
  }
}

function closeModal() {
  isVisible.value = false
}

function regenerateInvitationCode() {
  form.value.invitation_code = generateInvitationCode()
}

function normalizeInvitationField() {
  form.value.invitation_code = normalizeInvitationCodeInput(form.value.invitation_code)
}

async function copyInvitationCode() {
  const code = normalizeInvitationCodeInput(form.value.invitation_code)
  if (!code) {
    return
  }
  const orgName = form.value.name.trim() || t('admin.organizationName')
  const text = t('admin.schoolInviteCopyPayload', {
    orgName,
    siteUrl: publicSiteUrl.value,
    code,
  })
  try {
    await navigator.clipboard.writeText(text)
    notify.successKey('notification.copied')
  } catch {
    notify.errorKey('notification.copyFailed')
  }
}

async function submitCreate() {
  const name = form.value.name.trim()
  if (!name) {
    notify.errorKey('admin.organizationNameRequired')
    return
  }

  const code = resolveSchoolCodeFromName(name)
  const inviteRaw = normalizeInvitationCodeInput(form.value.invitation_code)
  if (inviteRaw && !isValidInvitationCode(inviteRaw)) {
    notify.errorKey('admin.invitationCodeFormatHint')
    return
  }

  const expiresDate = form.value.expires_at.trim()
  if (!expiresDate) {
    notify.errorKey('admin.validityPeriodRequired')
    return
  }

  isSubmitting.value = true
  try {
    const payload: Record<string, string> = {
      name,
      code,
      expires_at: `${expiresDate}T23:59:59+08:00`,
    }
    if (inviteRaw) {
      payload.invitation_code = inviteRaw.toUpperCase()
    }
    const data = (await createOrganization.mutateAsync(payload)) as { invitation_code?: string }
    notify.successKey('notification.saved')
    isVisible.value = false
    emit('created', { invitation_code: data.invitation_code, name })
  } catch (err) {
    const message = err instanceof Error ? err.message : t('admin.organizationCreateFailed')
    notify.error(message)
  } finally {
    isSubmitting.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      resetForm()
    }
  }
)
</script>

<template>
  <SwissGlassCard
    v-model="isVisible"
    :ribbon="t('swissGlass.hero.adminSchool.ribbon')"
    ribbon-key="swissGlass.hero.adminSchool.ribbon"
    :title="t('swissGlass.hero.adminSchool.title')"
    title-key="swissGlass.hero.adminSchool.title"
    :line1="t('swissGlass.hero.adminSchool.line1')"
    line1-key="swissGlass.hero.adminSchool.line1"
    :icon="Building2"
  >
    <form
      class="space-y-5"
      @submit.prevent="submitCreate"
    >
      <div>
        <label
          class="block text-xs font-medium text-[#7a8ca6] tracking-wide mb-2"
          for="create-org-name"
        >
          <I18nText k="admin.organizationName" />
          <span class="text-[#8a9ab5]">*</span>
        </label>
        <input
          id="create-org-name"
          v-model="form.name"
          type="text"
          name="create-org-name"
          :placeholder="t('admin.organizationNamePlaceholder')"
          autocomplete="organization"
          class="w-full px-4 py-3 bg-[#f5f9fe] border-0 rounded-lg text-[#1e3358] placeholder-[#8a9ab5] focus:ring-2 focus:ring-[#1b6be3] focus:bg-white transition-all"
        />
      </div>

      <div>
        <label
          class="block text-xs font-medium text-[#7a8ca6] tracking-wide mb-2"
          for="create-org-invitation"
        >
          <I18nText k="admin.invitationCode" />
        </label>
        <div class="flex gap-2">
          <input
            id="create-org-invitation"
            v-model="form.invitation_code"
            type="text"
            name="create-org-invitation"
            autocomplete="off"
            spellcheck="false"
            class="min-w-0 flex-1 px-4 py-3 bg-[#f5f9fe] border-0 rounded-lg text-[#1e3358] placeholder-[#8a9ab5] focus:ring-2 focus:ring-[#1b6be3] focus:bg-white transition-all uppercase tracking-wider"
            @blur="normalizeInvitationField"
          />
          <button
            type="button"
            class="shrink-0 px-3 py-3 rounded-lg bg-[#eaf2fe] text-[#4c6285] hover:bg-[#d6e5f7] hover:text-[#1e3358] transition-colors"
            :title="t('admin.regenerateInvitationCode')"
            :aria-label="t('admin.regenerateInvitationCode')"
            @click="regenerateInvitationCode"
          >
            <RefreshCw class="w-4 h-4" />
          </button>
        </div>
      </div>

      <div>
        <label
          class="block text-xs font-medium text-[#7a8ca6] tracking-wide mb-2"
          for="create-org-expires"
        >
          <I18nText k="admin.validityPeriod" />
          <span class="text-[#8a9ab5]">*</span>
        </label>
        <input
          id="create-org-expires"
          v-model="form.expires_at"
          type="date"
          name="create-org-expires"
          class="admin-school-create-date w-full px-4 py-3 bg-[#f5f9fe] border-0 rounded-lg text-sm text-[#1e3358] placeholder-[#8a9ab5] focus:ring-2 focus:ring-[#1b6be3] focus:bg-white transition-all"
        />
      </div>
    </form>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="closeModal"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          :disabled="!form.invitation_code.trim()"
          @click="copyInvitationCode"
        >
          <Copy class="w-4 h-4" />
          <I18nText k="admin.copyInvitationCode" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="isSubmitting"
          @click="submitCreate"
        >
          <Loader2
            v-if="isSubmitting"
            class="w-4 h-4 animate-spin"
          />
          <I18nText k="admin.createOrganization" />
        </button>
      </div>
    </template>
  </SwissGlassCard>
</template>

<style scoped>
.admin-school-create-date {
  -webkit-appearance: none;
  appearance: none;
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 400;
  line-height: 1.5;
  letter-spacing: normal;
  color: #1e3358;
}

.admin-school-create-date::-webkit-datetime-edit,
.admin-school-create-date::-webkit-datetime-edit-fields-wrapper,
.admin-school-create-date::-webkit-datetime-edit-text,
.admin-school-create-date::-webkit-datetime-edit-month-field,
.admin-school-create-date::-webkit-datetime-edit-day-field,
.admin-school-create-date::-webkit-datetime-edit-year-field {
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 400;
  line-height: 1.5;
  letter-spacing: normal;
  color: inherit;
}

.admin-school-create-date::-webkit-calendar-picker-indicator {
  opacity: 0.55;
  cursor: pointer;
}
</style>

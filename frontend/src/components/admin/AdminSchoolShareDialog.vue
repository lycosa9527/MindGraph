<script setup lang="ts">
/**
 * Share invitation message dialog — Swiss minimal.
 */
import { computed } from 'vue'

import { Copy, Share2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassCard from '@/components/common/SwissGlassCard.vue'
import { schoolInviteSiteUrl, useLanguage, useNotifications, usePublicSiteUrl } from '@/composables'

const props = defineProps<{
  modelValue: boolean
  invitationCode: string
  organizationName?: string
  publicHostname?: string | null
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
}>()

const { t } = useLanguage()
const notify = useNotifications()
const { publicSiteUrl } = usePublicSiteUrl()
const inviteSiteUrl = computed(() => schoolInviteSiteUrl(props.publicHostname, publicSiteUrl.value))

const isVisible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const resolvedOrgName = computed(
  () => props.organizationName?.trim() || (t('admin.organizationName') as string)
)

const shareMessageText = computed(() =>
  t('admin.shareInviteMessage', {
    orgName: resolvedOrgName.value,
    code: props.invitationCode,
    siteUrl: inviteSiteUrl.value,
  })
)

const shortInviteText = computed(() =>
  t('admin.schoolInviteCopyPayload', {
    orgName: resolvedOrgName.value,
    code: props.invitationCode,
    siteUrl: inviteSiteUrl.value,
  })
)

function closeModal() {
  isVisible.value = false
}

async function copyShareMessage() {
  try {
    await navigator.clipboard.writeText(shareMessageText.value)
    notify.successKey('notification.copied')
  } catch {
    notify.errorKey('notification.copyFailed')
  }
}

async function copyShortInvite() {
  try {
    await navigator.clipboard.writeText(shortInviteText.value)
    notify.successKey('notification.copied')
  } catch {
    notify.errorKey('notification.copyFailed')
  }
}
</script>

<template>
  <SwissGlassCard
    v-model="isVisible"
    :ribbon="t('swissGlass.hero.adminSchoolShare.ribbon')"
    ribbon-key="swissGlass.hero.adminSchoolShare.ribbon"
    :title="t('swissGlass.hero.adminSchoolShare.title')"
    title-key="swissGlass.hero.adminSchoolShare.title"
    :line1="t('swissGlass.hero.adminSchoolShare.line1')"
    line1-key="swissGlass.hero.adminSchoolShare.line1"
    :icon="Share2"
    card-class="swiss-glass-card--wide"
  >
    <p
      class="whitespace-pre-wrap rounded-lg bg-[#f5f9fe] p-4 text-sm text-[#2c4467] leading-relaxed max-h-[min(50vh,320px)] overflow-y-auto"
    >
      {{ shareMessageText }}
    </p>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="closeModal"
        >
          <I18nText k="common.close" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="copyShortInvite"
        >
          <Copy class="w-4 h-4" />
          <I18nText k="admin.copyShortInvite" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          @click="copyShareMessage"
        >
          <Copy class="w-4 h-4" />
          <I18nText k="admin.copyShareMessage" />
        </button>
      </div>
    </template>
  </SwissGlassCard>
</template>

<script setup lang="ts">
/**
 * `/auth` contact modal — topic-aware consultation + WeCom support card.
 */
import { nextTick, ref, watch } from 'vue'

import ConsultInquiryForm from '@/components/auth/ConsultInquiryForm.vue'
import SwissGlassCard from '@/components/common/SwissGlassCard.vue'
import { useLanguage } from '@/composables'

const visible = defineModel<boolean>({ required: true })

const { t } = useLanguage()

const formRef = ref<InstanceType<typeof ConsultInquiryForm> | null>(null)

watch(visible, async (open) => {
  if (!open) {
    return
  }
  await nextTick()
  formRef.value?.resetForm()
})

function handleSuccess(): void {
  visible.value = false
}
</script>

<template>
  <SwissGlassCard
    v-model="visible"
    ribbon=""
    :title="t('thinkingCoins.school.consultTitle')"
    title-key="thinkingCoins.school.consultTitle"
    :line1="t('thinkingCoins.school.consultLead')"
    line1-key="thinkingCoins.school.consultLead"
    show-close
    card-class="auth-contact-card"
  >
    <div class="auth-contact-body">
      <ConsultInquiryForm
        ref="formRef"
        dual-input
        sheet
        show-wecom-card
        @success="handleSuccess"
      />
    </div>
  </SwissGlassCard>
</template>

<style scoped>
.auth-contact-body {
  max-height: min(72vh, 40rem);
  overflow: hidden;
  padding: 1.35rem 1.35rem 1.25rem;
}
</style>

<style>
.swiss-glass-card.auth-contact-card {
  width: min(94vw, 46rem);
  background: #fff !important;
}

.auth-contact-card .ai-glass-hero--compact {
  min-height: 0;
  padding: 22px 3.25rem 16px 1.6rem;
  background:
    radial-gradient(ellipse 48% 140% at 100% -10%, rgb(167 139 250 / 0.62), transparent 62%),
    radial-gradient(ellipse 62% 120% at -8% 120%, rgb(79 70 229 / 0.28), transparent 68%),
    linear-gradient(118deg, #ddd6fe 0%, #ece7ff 22%, #f6f4ff 52%, #fcfbff 78%, #ffffff 100%);
}

.auth-contact-card .ai-glass-hero__icon,
.auth-contact-card .ai-glass-hero__ribbon {
  display: none;
}

.auth-contact-card .ai-glass-hero__title {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #111827;
}

.auth-contact-card .ai-glass-hero__lines {
  margin-top: 6px;
  font-size: 13px;
  font-weight: 400;
  color: #6b7280;
}

.auth-contact-card .ai-glass-hero__corner {
  background: transparent;
  padding: 10px 10px 0 0;
}

.auth-contact-card .ai-glass-hero__corner .mind-map-side-panel-close {
  --el-button-text-color: #9ca3af;
  --el-button-hover-text-color: #4b5563;
  --el-button-hover-bg-color: #f3f4f6;
  background: #f3f4f6;
}
</style>

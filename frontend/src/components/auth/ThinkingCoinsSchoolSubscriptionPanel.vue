<script setup lang="ts">
/**
 * School-tier subscription pitch and consultation form.
 */
import { Building2, Headphones, Server, Settings, UserRound } from '@lucide/vue'

import ConsultInquiryForm from '@/components/auth/ConsultInquiryForm.vue'
import type { SchoolConsultTopicId } from '@/utils/schoolConsultValidation'

const SCHOOL_INITIAL_TOPICS: SchoolConsultTopicId[] = ['school_private']

const SCHOOL_FEATURES = [
  {
    icon: UserRound,
    titleKey: 'thinkingCoins.school.feature.accountManager',
    descKey: 'thinkingCoins.school.feature.accountManagerDesc',
  },
  {
    icon: Server,
    titleKey: 'thinkingCoins.school.feature.privateDeploy',
    descKey: 'thinkingCoins.school.feature.privateDeployDesc',
  },
  {
    icon: Settings,
    titleKey: 'thinkingCoins.school.feature.customization',
    descKey: 'thinkingCoins.school.feature.customizationDesc',
  },
  {
    icon: Headphones,
    titleKey: 'thinkingCoins.school.feature.opsSupport',
    descKey: 'thinkingCoins.school.feature.opsSupportDesc',
  },
] as const
</script>

<template>
  <div class="tc-school-panel">
    <div class="tc-school-layout">
      <section class="tc-school-solution">
        <div class="min-w-0">
          <h3 class="flex items-center gap-2 text-base font-semibold leading-none text-stone-900">
            <Building2 class="h-5 w-5 shrink-0 text-stone-700" />
            <I18nText k="thinkingCoins.school.headline" />
          </h3>
          <p class="tc-school-lead">
            <I18nText k="thinkingCoins.school.description" />
          </p>
        </div>

        <div class="tc-school-features">
          <div
            v-for="feature in SCHOOL_FEATURES"
            :key="feature.titleKey"
            class="tc-school-feature"
          >
            <div class="flex items-start gap-2.5">
              <component
                :is="feature.icon"
                class="tc-school-feature-icon"
              />
              <div class="min-w-0">
                <div class="tc-school-feature-title">
                  <I18nText :k="feature.titleKey" />
                </div>
                <div class="tc-school-feature-desc">
                  <I18nText :k="feature.descKey" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="tc-school-consult">
        <ConsultInquiryForm
          :initial-topics="SCHOOL_INITIAL_TOPICS"
          dual-input
          sheet
          show-wecom-card
        />
      </section>
    </div>
  </div>
</template>

<style scoped>
.tc-school-panel {
  container-type: inline-size;
}

.tc-school-layout {
  display: grid;
  gap: 1.25rem;
  align-items: start;
}

.tc-school-solution {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1rem;
}

.tc-school-lead {
  margin-top: 0.5rem;
  font-size: 0.875rem;
  line-height: 1.65;
  color: #4e6984;
}

.tc-school-features {
  display: grid;
  gap: 0.75rem;
  grid-template-columns: 1fr;
}

.tc-school-feature {
  border-radius: 0.85rem;
  border: 1px solid rgba(186, 214, 237, 0.9);
  background: rgba(255, 255, 255, 0.72);
  padding: 0.85rem 1rem;
}

.tc-school-feature-icon {
  margin-top: 0.125rem;
  height: 1rem;
  width: 1rem;
  flex-shrink: 0;
  color: #4d7eae;
}

.tc-school-feature-title {
  font-size: 0.875rem;
  font-weight: 600;
  color: #1e3a5f;
}

.tc-school-feature-desc {
  margin-top: 0.125rem;
  font-size: 0.75rem;
  color: #5d7590;
}

.tc-school-consult {
  min-width: 0;
  border-radius: 1.15rem;
  border: 1px solid rgba(186, 214, 237, 0.95);
  background: rgba(255, 255, 255, 0.86);
  padding: 1rem;
}

.tc-school-consult :deep(.consult-inquiry--sheet .consult-inquiry__wecom) {
  background: #e9ecfa;
}

.tc-school-consult :deep(.consult-inquiry--sheet .consult-inquiry__chip--active) {
  border-color: #c5c9ee;
  background: #e8ebf8;
  color: #5a6296;
}

.tc-school-consult :deep(.consult-inquiry--sheet .consult-inquiry__submit--auth) {
  color: #4e568c;
  background: linear-gradient(90deg, #dfe4f8 0%, #d4daf4 100%);
  box-shadow: none;
}

.tc-school-consult :deep(.consult-inquiry--sheet .consult-inquiry__submit--auth:hover:not(:disabled)) {
  filter: none;
  background: linear-gradient(90deg, #d4daf4 0%, #c8d0f0 100%);
}

.tc-school-consult :deep(.consult-inquiry--sheet .consult-inquiry__mp-pill) {
  background: #e8ebf8;
  color: #5a6296;
}

@container (min-width: 46rem) {
  .tc-school-layout {
    grid-template-columns: minmax(14rem, 0.72fr) minmax(24rem, 1.28fr);
    gap: 1.5rem;
  }

  .tc-school-features {
    grid-template-columns: 1fr 1fr;
  }
}
</style>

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
  <div class="tc-school-panel space-y-5">
    <div class="flex items-start gap-3">
      <div
        class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-stone-200 bg-stone-50"
      >
        <Building2 class="h-5 w-5 text-stone-600" />
      </div>
      <div class="min-w-0">
        <h3 class="text-base font-semibold text-stone-900">
          <I18nText k="thinkingCoins.school.headline" />
        </h3>
        <p class="mt-1.5 text-sm leading-relaxed text-stone-500">
          <I18nText k="thinkingCoins.school.description" />
        </p>
      </div>
    </div>

    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <div
        v-for="feature in SCHOOL_FEATURES"
        :key="feature.titleKey"
        class="rounded-xl border border-stone-100 bg-stone-50/80 px-4 py-3.5"
      >
        <div class="flex items-start gap-2.5">
          <component
            :is="feature.icon"
            class="mt-0.5 h-4 w-4 shrink-0 text-stone-500"
          />
          <div class="min-w-0">
            <div class="text-sm font-semibold text-stone-800">
              <I18nText :k="feature.titleKey" />
            </div>
            <div class="mt-0.5 text-xs text-stone-500">
              <I18nText :k="feature.descKey" />
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="rounded-2xl border border-stone-200 bg-stone-50/60 p-4 sm:p-5">
      <ConsultInquiryForm
        :initial-topics="SCHOOL_INITIAL_TOPICS"
        show-wecom-card
      />
    </div>
  </div>
</template>

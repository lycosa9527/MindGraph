<script setup lang="ts">
/**
 * School consult vs personal thinking-coin purchase on the upgrade page.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import ThinkingCoinsPersonalPurchasePanel from '@/components/auth/ThinkingCoinsPersonalPurchasePanel.vue'
import ThinkingCoinsSchoolSubscriptionPanel from '@/components/auth/ThinkingCoinsSchoolSubscriptionPanel.vue'
import { useLanguage } from '@/composables'

type SubscriptionPlanTab = 'personal' | 'school'

const emit = defineEmits<{
  credited: []
}>()

const { t } = useLanguage()
const route = useRoute()

function tabFromQuery(tab: unknown): SubscriptionPlanTab {
  const value = Array.isArray(tab) ? tab[0] : tab
  return value === 'personal' ? 'personal' : 'school'
}

const subscriptionTab = ref<SubscriptionPlanTab>(tabFromQuery(route.query.tab))
const rootRef = ref<HTMLElement | null>(null)

const subscriptionTabOptions = computed(() => [
  {
    label: t('thinkingCoins.schoolTab'),
    labelKey: 'thinkingCoins.schoolTab',
    value: 'school' as const,
  },
  {
    label: t('thinkingCoins.personalTab'),
    labelKey: 'thinkingCoins.personalTab',
    value: 'personal' as const,
    badgeKey: 'thinkingCoins.personal.testBadge',
  },
])

watch(
  () => route.query.tab,
  (tab) => {
    subscriptionTab.value = tabFromQuery(tab)
  }
)

async function focusSchoolTab(): Promise<void> {
  subscriptionTab.value = 'school'
  await nextTick()
  rootRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

onMounted(() => {
  if (route.query.alipay === 'return' && subscriptionTab.value === 'personal') {
    rootRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
})

defineExpose({ focusSchoolTab })
</script>

<template>
  <section
    ref="rootRef"
    class="tc-upgrade-card"
  >
    <div class="tc-subscription-header flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
      <h2 class="text-base font-semibold text-stone-900 sm:text-lg">
        <I18nText k="thinkingCoins.subscriptionRef" />
      </h2>

      <AdminSwissSegmented
        v-model="subscriptionTab"
        class="tc-subscription-seg shrink-0"
        equal
        fit
        :options="subscriptionTabOptions"
        :aria-label="t('thinkingCoins.subscriptionRef')"
      />
    </div>

    <ThinkingCoinsPersonalPurchasePanel
      v-if="subscriptionTab === 'personal'"
      class="mt-5"
      @credited="emit('credited')"
    />
    <ThinkingCoinsSchoolSubscriptionPanel
      v-else
      class="mt-5"
    />
  </section>
</template>

<style scoped>
.tc-upgrade-card {
  border-radius: 1.25rem;
  background: #ffffff;
  padding: 1rem 1.25rem 1.25rem;
  box-shadow:
    0 1px 2px rgba(28, 25, 23, 0.04),
    0 8px 24px rgba(28, 25, 23, 0.06);
}

@media (min-width: 640px) {
  .tc-upgrade-card {
    padding: 1.125rem 1.5rem 1.5rem;
  }
}

.tc-subscription-seg {
  border-radius: 0.5rem;
}

.tc-subscription-seg :deep(.admin-swiss-segment) {
  min-height: 1.75rem;
  padding: 0.3125rem 0.625rem;
  font-size: 0.75rem;
}
</style>

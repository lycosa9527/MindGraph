<script setup lang="ts">
/**
 * Personal pricing cards and school consultation on the upgrade page.
 */
import { nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import ThinkingCoinsPersonalPlans from '@/components/auth/ThinkingCoinsPersonalPlans.vue'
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
  return value === 'school' ? 'school' : 'personal'
}

const subscriptionTab = ref<SubscriptionPlanTab>(tabFromQuery(route.query.tab))
const rootRef = ref<HTMLElement | null>(null)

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
    class="tc-plan-section"
  >
    <div
      class="tc-plan-switch"
      role="tablist"
      :aria-label="t('thinkingCoins.subscriptionRef')"
    >
      <button
        type="button"
        role="tab"
        :aria-selected="subscriptionTab === 'personal'"
        :class="{ 'is-on': subscriptionTab === 'personal' }"
        @click="subscriptionTab = 'personal'"
      >
        <I18nText k="thinkingCoins.personalTab" />
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="subscriptionTab === 'school'"
        :class="{ 'is-on': subscriptionTab === 'school' }"
        @click="subscriptionTab = 'school'"
      >
        <I18nText k="thinkingCoins.schoolTab" />
      </button>
    </div>

    <ThinkingCoinsPersonalPlans
      v-if="subscriptionTab === 'personal'"
      @credited="emit('credited')"
    />
    <div
      v-else
      class="tc-school-card"
    >
      <ThinkingCoinsSchoolSubscriptionPanel />
    </div>
  </section>
</template>

<style scoped>
.tc-plan-switch {
  display: flex;
  width: fit-content;
  margin: 0 auto 1.25rem;
  padding: 0.2rem;
  border-radius: 999px;
  background: #f3f1f4;
}

.tc-plan-switch button {
  border: 0;
  border-radius: 999px;
  background: transparent;
  padding: 0.4rem 1rem;
  font-size: 0.8125rem;
  font-weight: 500;
  color: #78716c;
  cursor: pointer;
}

.tc-plan-switch button.is-on {
  background: #fff;
  color: #1c1917;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(28, 25, 23, 0.12);
}

.tc-plan-switch button:focus-visible {
  outline: 2px solid #d6d3d1;
  outline-offset: 2px;
}

.tc-school-card {
  border-radius: 1.35rem;
  background:
    radial-gradient(ellipse 78% 68% at 0% 0%, #d7ebf8 0%, transparent 58%),
    radial-gradient(ellipse 55% 48% at 100% 0%, #e6e9fb 0%, transparent 52%),
    linear-gradient(180deg, #eef6fb 0%, #f7fbfe 46%, #ffffff 100%);
  padding: 1.25rem;
  box-shadow: 0 10px 28px rgba(37, 99, 235, 0.06);
}

@media (min-width: 640px) {
  .tc-school-card {
    padding: 1.5rem;
  }
}
</style>

<script setup lang="ts">
/**
 * Personal pricing cards driven by the published thinking-coin catalog.
 */
import { computed, onMounted, onScopeDispose, ref } from 'vue'

import { Sparkles } from '@lucide/vue'

import ThinkingCoinsPersonalPurchasePanel from '@/components/auth/ThinkingCoinsPersonalPurchasePanel.vue'
import {
  type PublishedCoinPlan,
  canPurchasePlan,
  fetchThinkingCoinPlans,
  formatThinkingCoinYuan,
} from '@/composables/auth/thinkingCoinTopup'
import { eventBus } from '@/composables/core/useEventBus'

defineProps<{ compact?: boolean }>()

const plans = ref<PublishedCoinPlan[]>([])
const loading = ref(true)
const compactPlan = computed(
  () =>
    plans.value.find((plan) => plan.key === 'pack' && canPurchasePlan(plan)) ??
    plans.value.find(canPurchasePlan)
)
let request: AbortController | undefined

async function reloadPlans(): Promise<void> {
  request?.abort()
  request = new AbortController()
  const { signal } = request
  loading.value = true
  try {
    const rows = await fetchThinkingCoinPlans(signal)
    if (!signal.aborted) plans.value = rows
  } catch {
    if (!signal.aborted) plans.value = []
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

onScopeDispose(() => request?.abort())

onMounted(() => {
  void reloadPlans()
})

const offConfigUpdated = eventBus.on('thinking_coins:config_updated', () => {
  void reloadPlans()
})
onScopeDispose(offConfigUpdated)

function onPlansVisibilityChange(): void {
  if (typeof document === 'undefined' || document.visibilityState !== 'visible') {
    return
  }
  void reloadPlans()
}
if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', onPlansVisibilityChange)
  onScopeDispose(() => {
    document.removeEventListener('visibilitychange', onPlansVisibilityChange)
  })
}
</script>

<template>
  <div
    v-if="!plans.length || (compact && !compactPlan)"
    class="text-center text-sm text-stone-500"
  >
    <I18nText :k="loading ? 'common.loading' : 'thinkingCoins.personal.planUnavailable'" />
    <button
      v-if="!loading"
      type="button"
      class="ml-2 underline"
      @click="reloadPlans"
    >
      <I18nText k="common.refresh" />
    </button>
  </div>
  <ThinkingCoinsPersonalPurchasePanel
    v-else-if="compact && compactPlan"
    :key="compactPlan.key"
    :plan="compactPlan"
    :refreshing="loading"
    @refresh="reloadPlans"
  />
  <div
    v-else
    class="tc-plan-grid"
  >
    <template
      v-for="plan in plans"
      :key="plan.key"
    >
      <ThinkingCoinsPersonalPurchasePanel
        v-if="canPurchasePlan(plan)"
        variant="card"
        :plan="plan"
        :refreshing="loading"
        @refresh="reloadPlans"
      />

      <article
        v-else
        class="tc-plan-card"
      >
        <div class="tc-plan-title">
          <Sparkles
            class="h-4 w-4"
            :class="plan.key === 'annual' ? 'text-[#7a6cf0]' : 'text-stone-400'"
          />
          <h3>{{ plan.name }}</h3>
        </div>
        <p class="tc-plan-tagline">
          {{ plan.note }}
        </p>
        <div class="tc-plan-price">
          <span class="tc-plan-currency">¥</span>
          <span class="tc-plan-amount">{{ formatThinkingCoinYuan(plan.price_yuan) }}</span>
        </div>
        <p class="tc-plan-quota">
          <I18nText
            k="thinkingCoins.personal.receive"
            :params="{ n: plan.coins }"
          />
        </p>
        <div class="tc-plan-cta-slot">
          <button
            type="button"
            disabled
            class="tc-plan-cta"
            :class="plan.key === 'trial' ? 'is-current' : 'is-soon'"
          >
            <I18nText
              :k="
                plan.key === 'trial' ? 'thinkingCoins.plan.currentPlan' : 'thinkingCoins.comingSoon'
              "
            />
          </button>
        </div>
      </article>
    </template>
  </div>
</template>

<style scoped>
.tc-plan-grid {
  display: grid;
  gap: 0.9rem;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15.5rem), 1fr));
  align-items: stretch;
}

.tc-plan-card {
  position: relative;
  display: grid;
  grid-row: span 6;
  grid-template-rows: subgrid;
  align-content: start;
  overflow: hidden;
  border-radius: 1.05rem;
  border: 1px solid #f0f0f2;
  background: #fff;
  padding: 0;
  box-shadow: 0 10px 28px rgba(28, 25, 23, 0.04);
}

.tc-plan-grid :deep(.tc-plan-card:has(.tc-plan-cap.is-warm)) {
  background: linear-gradient(90deg, #f7e4be 0%, #fbd3a6 46%, #fbb194 100%);
}

.tc-plan-grid :deep(.has-cap)::before {
  content: '';
  position: absolute;
  z-index: 0;
  top: 2.05rem;
  right: 0;
  bottom: 0;
  left: 0;
  border-radius: 1.05rem 1.05rem 0 0;
  background: #fff;
}

.tc-plan-grid :deep(.has-cap > *) {
  position: relative;
  z-index: 1;
}

.tc-plan-grid :deep(.tc-plan-cap) {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0.42rem 1rem;
  text-align: center;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.2;
  color: #181d27;
  background: transparent;
}

.tc-plan-grid :deep(.has-cap .tc-plan-title) {
  margin-top: 2.4rem;
}

.tc-plan-grid :deep(.tc-plan-title) {
  display: flex;
  align-items: center;
  align-self: end;
  gap: 0.4rem;
  margin: 0.45rem 1.15rem 0;
}

.tc-plan-grid :deep(.tc-plan-title h3) {
  font-size: 1rem;
  font-weight: 650;
  line-height: 1.2;
  color: #181d27;
}

.tc-plan-grid :deep(.tc-plan-tagline) {
  margin: 0 1.15rem;
  font-size: 0.75rem;
  line-height: 1.2;
  color: #9aa0a8;
}

.tc-plan-grid :deep(.tc-plan-price) {
  display: flex;
  align-items: baseline;
  align-self: end;
  gap: 0.2rem;
  margin: 0.15rem 1.15rem 0;
  color: #181d27;
}

.tc-plan-grid :deep(.tc-plan-currency) {
  font-size: 1.35rem;
  font-weight: 700;
  line-height: 1;
}

.tc-plan-grid :deep(.tc-plan-amount) {
  font-size: 2.35rem;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}

.tc-plan-grid :deep(.tc-plan-quota) {
  align-self: end;
  margin: 0.5rem 1.15rem 0;
  border-top: 1px solid #eceef1;
  padding-top: 0.5rem;
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.4;
  color: #181d27;
}

.tc-plan-grid :deep(.tc-plan-cta-slot) {
  margin: 0.6rem 1.15rem 0;
}

.tc-plan-grid :deep(.tc-plan-cta) {
  width: 100%;
  border-radius: 0.7rem;
  padding: 0.58rem 1rem;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.25;
}

.tc-plan-cta:disabled {
  cursor: default;
  opacity: 1;
}

.tc-plan-cta.is-current {
  border: 1px solid #e7e5e4;
  background: #fff;
  color: #44403c;
}

.tc-plan-cta.is-soon,
.tc-plan-cta.is-soon:disabled {
  border: 0;
  background: #e7e5e4;
  color: #a8a29e;
  cursor: not-allowed;
  opacity: 1;
}

.tc-plan-grid :deep(.tc-plan-rows) {
  margin: 0.65rem 1.15rem 0.85rem;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  border-top: 1px solid #f3f1f2;
  padding: 0.55rem 0 0;
  list-style: none;
}

.tc-plan-grid :deep(.tc-plan-rows li) {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  font-size: 0.8125rem;
  line-height: 1.4;
  color: #57534e;
}

.tc-plan-grid :deep(.tc-plan-rows li .i18n-label) {
  flex: 1;
  min-width: 0;
}
</style>

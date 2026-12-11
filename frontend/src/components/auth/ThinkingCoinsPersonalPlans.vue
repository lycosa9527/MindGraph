<script setup lang="ts">
/**
 * Personal pricing cards driven by the published thinking-coin catalog.
 */
import { onMounted, onScopeDispose, ref } from 'vue'

import { Sparkles } from '@lucide/vue'

import ThinkingCoinsPersonalPurchasePanel from '@/components/auth/ThinkingCoinsPersonalPurchasePanel.vue'
import {
  type PublishedCoinPlan,
  THINKING_COIN_PACK_COINS,
  THINKING_COIN_PACK_YUAN,
  fetchThinkingCoinPlans,
  formatThinkingCoinYuan,
} from '@/composables/auth/thinkingCoinTopup'
import { eventBus } from '@/composables/core/useEventBus'

const emit = defineEmits<{
  credited: []
}>()

function fallbackPlans(): PublishedCoinPlan[] {
  return [
    {
      key: 'trial',
      name: '个人体验版',
      note: '注册时发放一次',
      price_yuan: 0,
      coins: 200,
      listed: true,
      purchasable: false,
    },
    {
      key: 'pack',
      name: '思维币加油包',
      note: '个人版 · 购买即到账',
      price_yuan: Number(THINKING_COIN_PACK_YUAN),
      coins: THINKING_COIN_PACK_COINS,
      listed: true,
      purchasable: true,
    },
    {
      key: 'pro',
      name: '个人专业版',
      note: '每月 800 思维币',
      price_yuan: 49,
      coins: 800,
      listed: false,
      purchasable: false,
    },
    {
      key: 'annual',
      name: '个人专业版·年卡',
      note: '每月 900 思维币',
      price_yuan: 398,
      coins: 900,
      listed: false,
      purchasable: false,
    },
  ]
}

const plans = ref<PublishedCoinPlan[]>(fallbackPlans())
const settleKey = ref(plans.value.find((plan) => plan.purchasable)?.key ?? '')

async function reloadPlans(): Promise<void> {
  try {
    const rows = await fetchThinkingCoinPlans()
    if (!rows.length) return
    plans.value = rows
    settleKey.value = rows.find((plan) => plan.purchasable)?.key ?? ''
  } catch {
    /* keep current cards */
  }
}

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
  <div class="tc-plan-grid">
    <template
      v-for="plan in plans"
      :key="plan.key"
    >
      <ThinkingCoinsPersonalPurchasePanel
        v-if="plan.purchasable"
        variant="card"
        :plan-key="plan.key"
        :price-yuan="plan.price_yuan"
        :coins="plan.coins"
        :title="plan.name"
        :note="plan.note"
        :settle-return="plan.key === settleKey"
        @credited="emit('credited')"
      />

      <article
        v-else
        class="tc-plan-card"
        :class="{ 'is-violet': plan.key === 'annual' }"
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

.tc-plan-grid :deep(.tc-plan-card:has(.tc-plan-cap.is-violet)) {
  background: linear-gradient(90deg, #e4d0ff 0%, #d0cfff 52%, #b0abfe 100%);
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

.tc-plan-grid :deep(.tc-plan-unit),
.tc-plan-grid :deep(.tc-plan-compare) {
  font-size: 0.875rem;
  color: #b0b4ba;
}

.tc-plan-grid :deep(.tc-plan-compare) {
  margin-left: 0.2rem;
  text-decoration: line-through;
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

.tc-plan-cta.is-warm {
  border: 0;
  background: #f7987a;
  color: #fff;
}

.tc-plan-cta.is-violet {
  border: 0;
  background: #6e66f9;
  color: #fff;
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

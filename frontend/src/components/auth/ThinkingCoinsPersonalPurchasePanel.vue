<script setup lang="ts">
/**
 * Personal-edition thinking-coin purchase via Alipay PC website checkout.
 */
import { computed, watch } from 'vue'

import { Check, Coins, Loader2 } from '@lucide/vue'

import {
  type PublishedCoinPlan,
  formatThinkingCoinYuan,
} from '@/composables/auth/thinkingCoinTopup'
import { useThinkingCoinCheckout } from '@/composables/auth/useThinkingCoinPayment'
import { useLanguage } from '@/composables/core/useLanguage'

const emit = defineEmits<{ refresh: [] }>()
const props = defineProps<{
  variant?: 'form' | 'card'
  plan: PublishedCoinPlan
  refreshing: boolean
}>()

const { t } = useLanguage()
const shownPrice = computed(() => formatThinkingCoinYuan(props.plan.price_yuan))
const shownTitle = computed(() => props.plan.name || t('thinkingCoins.plan.packName'))
const { paying, confirming, disabled, unavailable, errorKey, pay } = useThinkingCoinCheckout(() =>
  emit('refresh')
)
const buttonKey = computed(() => {
  if (confirming.value) return 'thinkingCoins.personal.confirming'
  return paying.value ? 'thinkingCoins.personal.paying' : 'thinkingCoins.personal.pay'
})
const instructions = ['thinkingCoins.personal.lead', 'thinkingCoins.personal.persist'] as const

watch(
  () => props.plan,
  () => {
    errorKey.value = ''
  }
)
</script>

<template>
  <article
    v-if="variant === 'card'"
    class="tc-plan-card tc-pack-card has-cap"
  >
    <div class="tc-plan-cap is-warm">
      <I18nText k="thinkingCoins.plan.packCap" />
    </div>
    <div class="tc-plan-title">
      <h3 class="tc-pack-name">
        {{ shownTitle }}
      </h3>
    </div>
    <div
      class="tc-plan-tagline"
      aria-hidden="true"
    />
    <div class="tc-plan-price">
      <span class="tc-plan-currency">¥</span>
      <span class="tc-plan-amount">{{ shownPrice }}</span>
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
        class="tc-plan-cta tc-pack-cta"
        :disabled="disabled || refreshing"
        @click="pay(plan)"
      >
        <Loader2
          v-if="paying || confirming"
          class="mr-2 h-4 w-4 animate-spin"
        />
        <I18nText :k="buttonKey" />
      </button>
    </div>
    <ul class="tc-plan-rows">
      <li>
        <template v-if="plan.note">{{ plan.note }}</template>
        <I18nText
          v-else
          k="thinkingCoins.plan.packPersist"
        />
        <Check class="h-4 w-4 shrink-0 text-stone-400" />
      </li>
      <li
        v-if="unavailable"
        class="text-stone-500"
      >
        <I18nText k="thinkingCoins.personal.marketsOff" />
      </li>
      <li
        v-if="errorKey"
        class="text-rose-600"
      >
        <I18nText :k="errorKey" />
      </li>
    </ul>
  </article>

  <div
    v-else
    class="space-y-4"
  >
    <div class="flex items-start gap-3">
      <div
        class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-amber-200 bg-amber-50"
      >
        <Coins class="h-5 w-5 text-amber-600" />
      </div>
      <div class="min-w-0">
        <h3 class="text-base font-semibold text-stone-900">
          <I18nText k="thinkingCoins.personal.headline" />
        </h3>
        <ul class="mt-1.5 list-disc space-y-1 pl-4 text-sm leading-relaxed text-stone-500">
          <li
            v-for="key in instructions"
            :key="key"
          >
            <I18nText :k="key" />
          </li>
        </ul>
      </div>
    </div>

    <div class="rounded-2xl border border-stone-200 bg-stone-50/80 p-4">
      <p class="text-base font-semibold tabular-nums text-stone-900">
        {{ shownTitle }} · ¥{{ shownPrice }}
        <I18nText
          k="thinkingCoins.personal.receive"
          :params="{ n: plan.coins }"
        />
      </p>
    </div>

    <fieldset class="rounded-2xl border border-stone-200 bg-white p-4">
      <legend class="px-1 text-xs font-medium text-stone-500">
        <I18nText k="thinkingCoins.personal.methodLabel" />
      </legend>
      <div class="mt-1 flex flex-col gap-2 sm:flex-row">
        <label
          class="flex flex-1 cursor-pointer items-center gap-3 rounded-xl border border-stone-900 bg-stone-50 px-4 py-3"
        >
          <input
            checked
            class="h-4 w-4 accent-stone-900"
            name="thinking-coin-pay-method"
            type="radio"
            value="alipay"
          />
          <span class="text-sm font-medium text-stone-900">
            <I18nText k="thinkingCoins.personal.alipay" />
          </span>
        </label>
        <label
          class="flex flex-1 cursor-not-allowed items-center gap-3 rounded-xl border border-stone-200 bg-stone-100 px-4 py-3 text-stone-400"
        >
          <input
            class="h-4 w-4"
            disabled
            name="thinking-coin-pay-method"
            type="radio"
            value="wechat"
          />
          <span class="text-sm font-medium">
            <I18nText k="thinkingCoins.personal.wechat" />
          </span>
          <span class="ml-auto text-xs">
            <I18nText k="thinkingCoins.personal.wechatSoon" />
          </span>
        </label>
      </div>
    </fieldset>

    <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <p class="text-xs leading-relaxed text-stone-500">
        <I18nText
          v-if="!unavailable"
          k="thinkingCoins.personal.payWith"
        />
        <I18nText
          v-else
          k="thinkingCoins.personal.marketsOff"
        />
      </p>
      <button
        type="button"
        class="inline-flex shrink-0 items-center justify-center rounded-xl bg-stone-900 px-5 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-stone-300"
        :disabled="disabled || refreshing"
        @click="pay(plan)"
      >
        <Loader2
          v-if="paying || confirming"
          class="mr-2 h-4 w-4 animate-spin"
        />
        <I18nText :k="buttonKey" />
      </button>
    </div>

    <p
      v-if="errorKey"
      class="text-sm text-rose-600"
    >
      <I18nText :k="errorKey" />
    </p>
  </div>
</template>

<style scoped>
.tc-plan-card.tc-pack-card {
  position: relative;
  display: grid;
  grid-row: span 6;
  grid-template-rows: subgrid;
  padding: 0;
}

.tc-pack-name,
.tc-pack-name :deep(.i18n-label__primary) {
  background-image: linear-gradient(100deg, #3b82f6 0%, #6366f1 48%, #8b5cf6 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.tc-pack-cta {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  background: #f7987a;
  color: #fff;
}

.tc-pack-cta:disabled {
  cursor: not-allowed;
  background: #d6d3d1;
  color: #fff;
}
</style>

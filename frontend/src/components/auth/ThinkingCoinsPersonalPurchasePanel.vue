<script setup lang="ts">
/**
 * Personal-edition thinking-coin purchase via Alipay PC website checkout.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Check, Coins, Loader2 } from '@lucide/vue'

import {
  THINKING_COIN_PACK_COINS,
  THINKING_COIN_PACK_YUAN,
  alipayPaymentToast,
  fetchThinkingCoinPlans,
  formatThinkingCoinYuan,
  startThinkingCoinAlipayPay,
} from '@/composables/auth/thinkingCoinTopup'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { fetchMarketOrder, parseAlipayReturnOrderId } from '@/composables/markets/marketPagePay'

const emit = defineEmits<{
  credited: []
}>()

const props = withDefaults(
  defineProps<{
    variant?: 'form' | 'card'
    planKey?: string
    priceYuan?: number | null
    coins?: number | null
    title?: string
    note?: string
    settleReturn?: boolean
  }>(),
  {
    variant: 'form',
    planKey: '',
    priceYuan: null,
    coins: null,
    title: '',
    note: '',
    settleReturn: true,
  }
)

interface Quote {
  key: string
  price: number
  coins: number
  title: string
  note: string
}

function quoteFromProps(): Quote | null {
  if (!props.planKey || props.priceYuan == null || props.coins == null) return null
  return {
    key: props.planKey,
    price: props.priceYuan,
    coins: props.coins,
    title: props.title,
    note: props.note,
  }
}

const quote = ref<Quote>(
  quoteFromProps() ?? {
    key: 'pack',
    price: Number(THINKING_COIN_PACK_YUAN),
    coins: THINKING_COIN_PACK_COINS,
    title: '',
    note: '',
  }
)

const { t } = useLanguage()
const shownPrice = computed(() => formatThinkingCoinYuan(quote.value.price))
const shownTitle = computed(() => quote.value.title || t('thinkingCoins.plan.packName'))
const notify = useNotifications()
const route = useRoute()
const router = useRouter()
const { featureMarkets, isLoading: flagsLoading } = useFeatureFlags()

const payMethod = ref<'alipay' | 'wechat'>('alipay')
const paying = ref(false)
const payError = ref('')
const settling = ref(false)
let settleTimer: ReturnType<typeof setTimeout> | null = null
const toastedPayments = new Set<string>()

const marketsReady = computed(() => flagsLoading.value || featureMarkets.value)
const payDisabled = computed(
  () =>
    paying.value ||
    settling.value ||
    payMethod.value !== 'alipay' ||
    flagsLoading.value ||
    !featureMarkets.value
)

const instructions = ['thinkingCoins.personal.lead', 'thinkingCoins.personal.persist'] as const

function clearTimer(timer: ReturnType<typeof setTimeout> | null): void {
  if (timer !== null) {
    clearTimeout(timer)
  }
}

function toastPayment(id: number, state: string | null | undefined): void {
  const toast = alipayPaymentToast(state)
  if (toast === null) {
    return
  }
  const mark = `${id}:${toast.type}`
  if (toastedPayments.has(mark)) {
    return
  }
  toastedPayments.add(mark)
  if (toast.type === 'success') {
    notify.successKey(toast.key)
    return
  }
  if (toast.type === 'info') {
    notify.infoKey(toast.key)
    return
  }
  if (toast.type === 'warning') {
    notify.warningKey(toast.key)
    return
  }
  notify.errorKey(toast.key)
}

function markPayFailed(): void {
  paying.value = false
  payError.value = t('thinkingCoins.personal.payFailed')
  notify.errorKey('thinkingCoins.personal.payFailed')
}

async function pay(): Promise<void> {
  if (payDisabled.value) {
    return
  }
  paying.value = true
  payError.value = ''
  let formBlocked = false
  const onPolicyViolation = (event: SecurityPolicyViolationEvent) => {
    if (event.violatedDirective.startsWith('form-action')) {
      formBlocked = true
    }
  }
  document.addEventListener('securitypolicyviolation', onPolicyViolation)
  try {
    await startThinkingCoinAlipayPay(quote.value.key)
    await new Promise<void>((resolve) => {
      window.setTimeout(resolve, 0)
    })
    if (formBlocked) {
      markPayFailed()
    }
  } catch {
    markPayFailed()
  } finally {
    document.removeEventListener('securitypolicyviolation', onPolicyViolation)
  }
}

async function wait(ms: number): Promise<void> {
  await new Promise<void>((resolve) => {
    settleTimer = setTimeout(resolve, ms)
  })
}

async function settleReturnOrder(): Promise<void> {
  const orderIdFromReturn = parseAlipayReturnOrderId(route.query as Record<string, unknown>)
  if (orderIdFromReturn === null || route.query.alipay !== 'return') {
    return
  }
  settling.value = true
  let lastState: string | null = null
  try {
    for (let attempt = 0; attempt < 5; attempt += 1) {
      const order = await fetchMarketOrder(orderIdFromReturn)
      lastState = order.status === 'paid' ? 'paid' : (order.alipay_state ?? null)
      if (order.status === 'paid') {
        toastPayment(orderIdFromReturn, 'paid')
        emit('credited')
        await router.replace({ query: { tab: 'personal' } })
        return
      }
      if (attempt < 4) {
        await wait(1500)
      }
    }
    const outcome = lastState === 'closed' || lastState === 'failed' ? lastState : 'pending'
    toastPayment(orderIdFromReturn, outcome)
    await router.replace({ query: { tab: 'personal' } })
  } catch {
    payError.value = t('thinkingCoins.personal.payFailed')
    notify.errorKey('thinkingCoins.personal.payFailed')
  } finally {
    settling.value = false
    clearTimer(settleTimer)
    settleTimer = null
  }
}

onMounted(() => {
  if (props.settleReturn) {
    void settleReturnOrder()
  }
  if (quoteFromProps()) return
  void fetchThinkingCoinPlans()
    .then((plans) => {
      const match =
        plans.find((plan) => plan.key === 'pack' && plan.purchasable) ??
        plans.find((plan) => plan.purchasable)
      if (!match) return
      quote.value = {
        key: match.key,
        price: match.price_yuan,
        coins: match.coins,
        title: match.name,
        note: match.note,
      }
    })
    .catch(() => undefined)
})

onUnmounted(() => {
  clearTimer(settleTimer)
})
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
      <span class="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
        <I18nText k="thinkingCoins.personal.testBadge" />
      </span>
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
        :params="{ n: quote.coins }"
      />
    </p>
    <div class="tc-plan-cta-slot">
      <button
        type="button"
        class="tc-plan-cta tc-pack-cta"
        :disabled="payDisabled"
        @click="pay"
      >
        <Loader2
          v-if="paying || settling"
          class="mr-2 h-4 w-4 animate-spin"
        />
        <I18nText
          :k="paying || settling ? 'thinkingCoins.personal.paying' : 'thinkingCoins.personal.pay'"
        />
      </button>
    </div>
    <ul class="tc-plan-rows">
      <li>
        <template v-if="quote.note">{{ quote.note }}</template>
        <I18nText
          v-else
          k="thinkingCoins.plan.packPersist"
        />
        <Check class="h-4 w-4 shrink-0 text-stone-400" />
      </li>
      <li class="text-rose-600">
        <I18nText k="thinkingCoins.personal.doNotPay" />
      </li>
      <li
        v-if="!marketsReady"
        class="text-stone-500"
      >
        <I18nText k="thinkingCoins.personal.marketsOff" />
      </li>
      <li
        v-if="payError"
        class="text-rose-600"
      >
        {{ payError }}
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

    <div
      class="flex flex-col gap-1 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between sm:gap-6"
    >
      <p class="font-semibold text-amber-950">
        <I18nText k="thinkingCoins.personal.rate" />
      </p>
      <p class="font-semibold text-rose-700">
        <I18nText k="thinkingCoins.personal.doNotPay" />
      </p>
    </div>

    <div class="rounded-2xl border border-stone-200 bg-stone-50/80 p-4">
      <p class="text-base font-semibold tabular-nums text-stone-900">
        ¥{{ shownPrice }}
        <I18nText
          k="thinkingCoins.personal.receive"
          :params="{ n: quote.coins }"
        />
      </p>
    </div>

    <fieldset class="rounded-2xl border border-stone-200 bg-white p-4">
      <legend class="px-1 text-xs font-medium text-stone-500">
        <I18nText k="thinkingCoins.personal.methodLabel" />
      </legend>
      <div class="mt-1 flex flex-col gap-2 sm:flex-row">
        <label
          class="flex flex-1 cursor-pointer items-center gap-3 rounded-xl border px-4 py-3"
          :class="
            payMethod === 'alipay' ? 'border-stone-900 bg-stone-50' : 'border-stone-200 bg-white'
          "
        >
          <input
            v-model="payMethod"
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
            v-model="payMethod"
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
          v-if="marketsReady"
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
        :disabled="payDisabled"
        @click="pay"
      >
        <Loader2
          v-if="paying || settling"
          class="mr-2 h-4 w-4 animate-spin"
        />
        <I18nText
          :k="paying || settling ? 'thinkingCoins.personal.paying' : 'thinkingCoins.personal.pay'"
        />
      </button>
    </div>

    <p
      v-if="payError"
      class="text-sm text-rose-600"
    >
      {{ payError }}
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

<script setup lang="ts">
/**
 * Personal-edition thinking-coin purchase via Alipay PC website checkout.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Coins, Loader2 } from '@lucide/vue'

import {
  THINKING_COIN_YUAN_MAX,
  THINKING_COIN_YUAN_PRESETS,
  alipayPaymentToast,
  coinsForYuan,
  parseTopupYuan,
  startThinkingCoinAlipayPay,
} from '@/composables/auth/thinkingCoinTopup'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { fetchMarketOrder, parseAlipayReturnOrderId } from '@/composables/markets/marketPagePay'

const emit = defineEmits<{
  credited: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const route = useRoute()
const router = useRouter()
const { featureMarkets, isLoading: flagsLoading } = useFeatureFlags()

const yuanText = ref('1')
const payMethod = ref<'alipay' | 'wechat'>('alipay')
const paying = ref(false)
const payError = ref('')
const settling = ref(false)
let settleTimer: ReturnType<typeof setTimeout> | null = null
const toastedPayments = new Set<string>()

const yuan = computed(() => parseTopupYuan(yuanText.value))
const coins = computed(() => (yuan.value === null ? 0 : coinsForYuan(yuan.value)))
const marketsReady = computed(() => flagsLoading.value || featureMarkets.value)
const payDisabled = computed(
  () =>
    paying.value ||
    settling.value ||
    yuan.value === null ||
    payMethod.value !== 'alipay' ||
    flagsLoading.value ||
    !featureMarkets.value
)

const instructions = ['thinkingCoins.personal.lead', 'thinkingCoins.personal.persist'] as const

function selectPreset(amount: number): void {
  yuanText.value = String(amount)
  payError.value = ''
}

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
  const amount = yuan.value
  if (amount === null || payDisabled.value) {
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
    await startThinkingCoinAlipayPay(amount)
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
  void settleReturnOrder()
})

onUnmounted(() => {
  clearTimer(settleTimer)
})
</script>

<template>
  <div class="space-y-4">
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
      <div class="text-xs font-medium text-stone-500">
        <I18nText k="thinkingCoins.personal.amountLabel" />
      </div>
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <button
          v-for="preset in THINKING_COIN_YUAN_PRESETS"
          :key="preset"
          type="button"
          class="rounded-full border px-3 py-1.5 text-sm font-medium transition"
          :class="
            yuan === preset
              ? 'border-stone-900 bg-stone-900 text-white'
              : 'border-stone-200 bg-white text-stone-700 hover:border-stone-400'
          "
          @click="selectPreset(preset)"
        >
          {{ preset }}
          <I18nText k="thinkingCoins.personal.yuanUnit" />
        </button>
        <label class="flex items-center gap-2 text-sm text-stone-700">
          <input
            v-model="yuanText"
            class="w-20 rounded-lg border border-stone-200 bg-white px-3 py-1.5 text-stone-900 tabular-nums outline-none focus:border-stone-400"
            inputmode="numeric"
            :max="THINKING_COIN_YUAN_MAX"
            min="1"
            type="text"
            @input="payError = ''"
          />
          <I18nText k="thinkingCoins.personal.yuanUnit" />
        </label>
      </div>
      <p
        v-if="yuan !== null"
        class="mt-4 border-t border-stone-200/80 pt-3 text-base font-semibold tabular-nums text-stone-900"
      >
        <I18nText
          k="thinkingCoins.personal.receive"
          :params="{ n: coins }"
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

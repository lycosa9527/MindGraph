<script setup lang="ts">
/**
 * Personal-edition thinking-coin purchase: test warning and an Alipay QR code.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Coins, Loader2 } from '@lucide/vue'

import {
  THINKING_COIN_QR_GRACE_MS,
  THINKING_COIN_QR_POLL_MS,
  THINKING_COIN_QR_TTL_SECONDS,
  THINKING_COIN_YUAN_MAX,
  THINKING_COIN_YUAN_PRESETS,
  alipayPaymentToast,
  coinsForYuan,
  createThinkingCoinTopup,
  formatQrCountdown,
  parseTopupYuan,
  thinkingCoinQrImageUrl,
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
const qrCode = ref('')
const orderId = ref<number | null>(null)
const qrLoading = ref(false)
const qrReady = ref(false)
const watching = ref(false)
const expiresAt = ref(0)
const nowMs = ref(Date.now())
const buyerState = ref<string | null>(null)
const payError = ref('')
const settling = ref(false)
let qrSeq = 0
let graceOrderId: number | null = null
let graceUntil = 0
let qrDelay: ReturnType<typeof setTimeout> | null = null
let pollTimer: ReturnType<typeof setTimeout> | null = null
let settleTimer: ReturnType<typeof setTimeout> | null = null
let clockTimer: ReturnType<typeof setInterval> | null = null
const toastedPayments = new Set<string>()

const yuan = computed(() => parseTopupYuan(yuanText.value))
const coins = computed(() => (yuan.value === null ? 0 : coinsForYuan(yuan.value)))
const qrImageSrc = computed(() => (qrCode.value ? thinkingCoinQrImageUrl(qrCode.value) : ''))
const marketsReady = computed(() => flagsLoading.value || featureMarkets.value)
const showQrSpinner = computed(() => {
  if (yuan.value === null || (!flagsLoading.value && !featureMarkets.value)) {
    return false
  }
  if (flagsLoading.value || qrLoading.value) {
    return true
  }
  return Boolean(qrImageSrc.value) && !qrReady.value
})
const remainingSeconds = computed(() => {
  if (expiresAt.value <= 0) {
    return 0
  }
  return Math.max(0, Math.ceil((expiresAt.value - nowMs.value) / 1000))
})
const countdownLabel = computed(() => formatQrCountdown(remainingSeconds.value))
const paymentStatus = computed(() => alipayPaymentToast(buyerState.value))
const paymentStatusKey = computed(() => paymentStatus.value?.key ?? '')
const paymentStatusClass = computed(() => {
  const type = paymentStatus.value?.type
  if (type === 'success') {
    return 'text-emerald-700'
  }
  if (type === 'info') {
    return 'text-stone-800'
  }
  return 'text-rose-700'
})

const instructions = ['thinkingCoins.personal.lead', 'thinkingCoins.personal.persist'] as const

watch(qrImageSrc, () => {
  qrReady.value = false
})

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

function stopPolling(): void {
  clearTimer(pollTimer)
  pollTimer = null
  watching.value = false
}

async function pollOrder(seq: number): Promise<void> {
  if (seq !== qrSeq) {
    return
  }
  const ids: number[] = []
  if (orderId.value !== null) {
    ids.push(orderId.value)
  }
  if (graceOrderId !== null && graceOrderId !== orderId.value && Date.now() < graceUntil) {
    ids.push(graceOrderId)
  } else if (graceOrderId !== null && Date.now() >= graceUntil) {
    graceOrderId = null
  }
  try {
    for (const id of ids) {
      const order = await fetchMarketOrder(id)
      if (seq !== qrSeq) {
        return
      }
      const state = order.status === 'paid' ? 'paid' : order.alipay_state
      if (state === 'paid' || id === orderId.value) {
        buyerState.value = state ?? null
      }
      toastPayment(id, state)
      if (state === 'paid') {
        watching.value = false
        expiresAt.value = 0
        graceOrderId = null
        emit('credited')
        payError.value = ''
        return
      }
    }
  } catch {
    if (seq !== qrSeq) {
      return
    }
  }
  const graceLive = graceOrderId !== null && Date.now() < graceUntil
  if (seq !== qrSeq || (!watching.value && !graceLive)) {
    return
  }
  pollTimer = setTimeout(() => {
    void pollOrder(seq)
  }, THINKING_COIN_QR_POLL_MS)
}

async function loadQr(amount: number | null): Promise<void> {
  stopPolling()
  qrCode.value = ''
  orderId.value = null
  expiresAt.value = 0
  buyerState.value = null
  if (amount === null || flagsLoading.value || !featureMarkets.value) {
    qrLoading.value = false
    return
  }
  const seq = ++qrSeq
  qrLoading.value = true
  payError.value = ''
  try {
    const order = await createThinkingCoinTopup(amount)
    if (seq !== qrSeq) {
      return
    }
    qrCode.value = order.qr_code
    orderId.value = order.order_id
    const ttlSeconds =
      order.expires_in_seconds && order.expires_in_seconds > 0
        ? order.expires_in_seconds
        : THINKING_COIN_QR_TTL_SECONDS
    expiresAt.value = Date.now() + ttlSeconds * 1000
    nowMs.value = Date.now()
    watching.value = true
    void pollOrder(seq)
  } catch {
    if (seq !== qrSeq) {
      return
    }
    payError.value = t('thinkingCoins.personal.payFailed')
    notify.errorKey('thinkingCoins.personal.payFailed')
    if (graceOrderId !== null && Date.now() < graceUntil) {
      watching.value = true
      void pollOrder(seq)
    }
  } finally {
    if (seq === qrSeq) {
      qrLoading.value = false
    }
  }
}

function tickQrClock(): void {
  nowMs.value = Date.now()
  if (qrLoading.value || !watching.value || expiresAt.value <= 0) {
    return
  }
  if (nowMs.value < expiresAt.value) {
    return
  }
  expiresAt.value = 0
  if (orderId.value !== null) {
    graceOrderId = orderId.value
    graceUntil = Date.now() + THINKING_COIN_QR_GRACE_MS
  }
  void loadQr(yuan.value)
}

function scheduleQr(amount: number | null): void {
  clearTimer(qrDelay)
  qrDelay = setTimeout(() => {
    qrDelay = null
    void loadQr(amount)
  }, 400)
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
  try {
    for (let attempt = 0; attempt < 5; attempt += 1) {
      const order = await fetchMarketOrder(orderIdFromReturn)
      if (order.status === 'paid') {
        emit('credited')
        await router.replace({ query: { tab: 'personal' } })
        return
      }
      if (attempt < 4) {
        await wait(1500)
      }
    }
  } catch {
    payError.value = t('thinkingCoins.personal.payFailed')
    notify.errorKey('thinkingCoins.personal.payFailed')
  } finally {
    settling.value = false
    clearTimer(settleTimer)
    settleTimer = null
  }
}

watch([yuan, featureMarkets, flagsLoading], () => {
  scheduleQr(yuan.value)
})

onMounted(() => {
  scheduleQr(yuan.value)
  void settleReturnOrder()
  clockTimer = setInterval(tickQrClock, 1000)
})

onUnmounted(() => {
  qrSeq += 1
  graceOrderId = null
  clearTimer(qrDelay)
  stopPolling()
  clearTimer(settleTimer)
  if (clockTimer !== null) {
    clearInterval(clockTimer)
    clockTimer = null
  }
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

    <div class="flex flex-col gap-3 sm:flex-row sm:items-stretch">
      <div
        class="flex min-w-0 flex-1 flex-col justify-between rounded-2xl border border-stone-200 bg-stone-50/80 p-4"
      >
        <div>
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

      <div
        class="flex w-full shrink-0 flex-col items-center justify-center rounded-2xl border border-stone-200 bg-white px-4 py-4 sm:w-60"
      >
        <p
          v-if="!marketsReady"
          class="px-2 text-center text-sm text-stone-500"
        >
          <I18nText k="thinkingCoins.personal.marketsOff" />
        </p>
        <template v-else>
          <div
            class="relative flex h-44 w-44 items-center justify-center overflow-hidden rounded-xl"
          >
            <img
              v-if="qrImageSrc"
              :src="qrImageSrc"
              :alt="t('thinkingCoins.personal.scanHint')"
              class="h-44 w-44 transition"
              :class="[
                qrReady ? 'opacity-100' : 'opacity-0',
                paymentStatus ? 'scale-105 blur-sm' : '',
              ]"
              width="176"
              height="176"
              @load="qrReady = true"
            />
            <div
              v-if="paymentStatusKey && qrReady"
              class="absolute inset-0 flex items-center justify-center bg-white/80 px-3"
            >
              <p
                class="text-center text-sm font-semibold leading-snug"
                :class="paymentStatusClass"
              >
                <I18nText :k="paymentStatusKey" />
              </p>
            </div>
            <Loader2
              v-if="showQrSpinner"
              class="absolute h-6 w-6 animate-spin text-stone-300"
            />
          </div>
          <p
            v-if="qrReady && remainingSeconds > 0 && !paymentStatusKey"
            class="mt-2 text-center text-xs font-medium text-stone-600"
          >
            <I18nText
              k="thinkingCoins.personal.qrCountdown"
              :params="{ time: countdownLabel }"
            />
          </p>
          <p
            v-if="settling"
            class="mt-1 text-center text-xs text-stone-400"
          >
            <I18nText k="thinkingCoins.personal.confirming" />
          </p>
        </template>
      </div>
    </div>

    <p class="text-xs leading-relaxed text-stone-500">
      <I18nText k="thinkingCoins.personal.payWith" />
    </p>

    <p
      v-if="payError"
      class="text-sm text-rose-600"
    >
      {{ payError }}
    </p>
  </div>
</template>

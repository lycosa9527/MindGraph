import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  type PublishedCoinPlan,
  alipayPaymentToast,
  canPurchasePlan,
  startThinkingCoinAlipayPay,
  thinkingCoinPayErrorKey,
} from '@/composables/auth/thinkingCoinTopup'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  MarketPayError,
  fetchMarketOrder,
  parseAlipayReturnOrderId,
} from '@/composables/markets/marketPagePay'

// The wallet dialog and all upgrade cards share one same-window cashier.
const checkoutBusy = ref(false)
const confirming = ref(false)

export function useThinkingCoinCheckout(reloadPlans: () => void) {
  const notify = useNotifications()
  const { featureThinkingCoins, isLoading } = useFeatureFlags()
  const paying = ref(false)
  const errorKey = ref('')
  const disabled = computed(
    () => checkoutBusy.value || confirming.value || isLoading.value || !featureThinkingCoins.value
  )
  const unavailable = computed(() => !isLoading.value && !featureThinkingCoins.value)
  let active: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let form: HTMLFormElement | undefined

  function reset(): void {
    if (!active) return
    active.abort()
    active = undefined
    clearTimeout(timer)
    document.removeEventListener('securitypolicyviolation', onPolicyViolation)
    window.removeEventListener('pagehide', reset)
    form?.remove()
    form = undefined
    checkoutBusy.value = paying.value = false
  }

  function fail(error?: unknown): void {
    reset()
    errorKey.value = thinkingCoinPayErrorKey(error)
    notify.errorKey(errorKey.value)
    if (errorKey.value === 'thinkingCoins.personal.planUnavailable') reloadPlans()
  }

  function onPolicyViolation(event: SecurityPolicyViolationEvent): void {
    if (
      form &&
      event.disposition !== 'report' &&
      event.violatedDirective.startsWith('form-action')
    ) {
      fail()
    }
  }

  async function pay(plan: PublishedCoinPlan): Promise<void> {
    if (disabled.value || !canPurchasePlan(plan)) return
    const controller = new AbortController()
    active = controller
    checkoutBusy.value = paying.value = true
    errorKey.value = ''
    window.addEventListener('pagehide', reset)
    document.addEventListener('securitypolicyviolation', onPolicyViolation)
    // A blocked or cancelled navigation may never fire pagehide.
    timer = setTimeout(fail, 30_000)
    try {
      const submitted = await startThinkingCoinAlipayPay(plan, controller.signal)
      if (controller.signal.aborted) submitted.remove()
      else form = submitted
    } catch (error) {
      if (!controller.signal.aborted) fail(error)
    }
  }

  onScopeDispose(reset)
  return { paying, confirming, disabled, unavailable, errorKey, pay }
}

const RETURN_FIELDS = [
  'alipay',
  'order_id',
  'app_id',
  'auth_app_id',
  'charset',
  'method',
  'out_trade_no',
  'seller_id',
  'sign',
  'sign_type',
  'timestamp',
  'total_amount',
  'trade_no',
  'version',
  'passback_params',
  'notify_id',
  'alipay_cert_sn',
]

/** The upgrade page owns reconciliation, independent of which cards or tab are mounted. */
export function useThinkingCoinReturn(onCredited: () => void): void {
  const route = useRoute()
  const router = useRouter()
  const notify = useNotifications()

  function clearReturn(): void {
    const query = { ...route.query }
    for (const field of RETURN_FIELDS) delete query[field]
    void router.replace({ query, hash: route.hash })
  }

  watch(
    () => (route.path === '/thinking-coins/upgrade' ? parseAlipayReturnOrderId(route.query) : null),
    (id, _, onCleanup) => {
      if (id === null) return
      const controller = new AbortController()
      const { signal } = controller
      let retry: ReturnType<typeof setTimeout> | undefined
      let attempts = 0
      confirming.value = true

      function stop(): void {
        clearTimeout(retry)
        clearTimeout(deadline)
        controller.abort()
        confirming.value = false
      }

      function finish(state: string): void {
        stop()
        const toast = alipayPaymentToast(state)
        if (toast) notify[`${toast.type}Key`](toast.key)
        if (state === 'paid') onCredited()
        clearReturn()
      }

      function unavailable(error?: unknown): void {
        stop()
        notify.errorKey(
          error instanceof MarketPayError && error.status === 401
            ? 'auth.sessionExpired'
            : 'thinkingCoins.orders.loadFailed'
        )
      }

      async function poll(orderId: number): Promise<void> {
        attempts++
        try {
          const order = await fetchMarketOrder(orderId, signal)
          if (signal.aborted) return
          if (order.id !== orderId || order.listing_kind !== 'thinking_coin_topup') {
            unavailable()
            clearReturn()
            return
          }
          if (
            order.status === 'paid' ||
            order.status === 'closed' ||
            order.status === 'cancelled' ||
            order.status === 'failed'
          ) {
            finish(order.status)
            return
          }
          if (order.alipay_state === 'closed' || order.alipay_state === 'failed') {
            finish(order.alipay_state)
            return
          }
          if (attempts >= 5) {
            // A gateway hint alone never proves that the wallet was credited.
            if (order.alipay_state === 'pending' || order.alipay_state === 'waiting') {
              finish(order.alipay_state)
            } else {
              unavailable()
            }
            return
          }
        } catch (error) {
          if (signal.aborted) return
          if (attempts >= 5 || (error instanceof MarketPayError && error.status < 500)) {
            unavailable(error)
            return
          }
        }
        retry = setTimeout(() => void poll(orderId), 1500)
      }

      const deadline = setTimeout(unavailable, 30_000)
      onCleanup(stop)
      void poll(id)
    },
    { immediate: true }
  )
}

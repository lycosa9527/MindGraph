import { type App, createApp, h, nextTick, ref } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AdminThinkingCoinOrdersPanel from '@/components/admin/AdminThinkingCoinOrdersPanel.vue'
import ThinkingCoinsOrdersModal from '@/components/auth/ThinkingCoinsOrdersModal.vue'
import ThinkingCoinsPersonalPlans from '@/components/auth/ThinkingCoinsPersonalPlans.vue'
import { useAdminThinkingCoinConfig } from '@/composables/admin/useAdminThinkingCoinConfig'
import { useThinkingCoins } from '@/composables/auth/useThinkingCoins'
import { apiRequest, apiRequestJson } from '@/utils/apiClient'

const notify = { successKey: vi.fn(), errorKey: vi.fn() }
const useLanguage = () => ({ t: (key: string) => key })
const sync = vi.fn()
let reload: () => void
const eventBus = {
  on: (_: string, callback: () => void) => {
    reload = callback
    return vi.fn()
  },
  emit: vi.fn(),
}

vi.mock('element-plus', () => ({
  ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /></section>' },
}))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ patchThinkingCoinsSummary: sync }) }))
vi.mock('@/composables/core/useLanguage', () => ({ useLanguage: () => useLanguage() }))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => notify }))
vi.mock('@/composables/core/useFeatureFlags', () => ({
  useFeatureFlags: () => ({ featureThinkingCoins: { value: true }, isLoading: { value: false } }),
}))
vi.mock('@/composables/core/useEventBus', () => ({
  get eventBus() {
    return eventBus
  },
}))
vi.mock('@/composables', () => ({
  useLanguage: () => useLanguage(),
  useNotifications: () => notify,
  get eventBus() {
    return eventBus
  },
}))
vi.mock('@/composables/common/useSwissGlassConfirm', () => ({ swissGlassConfirm: vi.fn() }))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/utils/apiClient', () => ({ apiRequest: vi.fn(), apiRequestJson: vi.fn() }))

const request = vi.mocked(apiRequest)
const requestJson = vi.mocked(apiRequestJson)
const pack = {
  key: 'pack',
  name: 'Starter',
  note: '',
  price_yuan: 9.9,
  coins: 200,
  listed: true,
  purchasable: true,
}
const order = {
  id: 1,
  listing_title: 'Starter',
  listing_kind: 'thinking_coin_topup',
  out_trade_no: 'MG123',
  amount_minor: 990,
  currency: 'CNY',
  status: 'paid',
  created_at: '2026-12-01T00:00:00',
}
let app: App | undefined
let host: HTMLDivElement

function mount(render: () => ReturnType<typeof h>, setup?: () => void) {
  const component = { setup, render }
  app = createApp(component)
  app.component('I18nText', (props: { k: string; params?: { n: number } }) =>
    h('span', `${props.k} ${props.params?.n ?? ''}`)
  )
  app.mount(host)
}

beforeEach(() => {
  host = document.createElement('div')
  request.mockReset()
  requestJson.mockReset()
  vi.useFakeTimers()
})

afterEach(() => {
  app?.unmount()
  app = undefined
  vi.useRealTimers()
})

describe('published checkout quotes', () => {
  it.each([true, false])(
    'never offers fallback pricing, updates the same plan key (compact: %s)',
    async (compact) => {
      request.mockResolvedValueOnce(Response.json({ plans: [pack] }))
      mount(() => h(ThinkingCoinsPersonalPlans, { compact }))
      expect(host.textContent).not.toContain('9.9')
      await vi.advanceTimersByTimeAsync(0)
      expect(host.textContent).toContain('9.9')
      expect(host.textContent).toContain('200')
      request.mockResolvedValueOnce(
        Response.json({ plans: [{ ...pack, price_yuan: 5.01, coins: 80 }] })
      )
      reload()
      await vi.advanceTimersByTimeAsync(0)
      expect(host.textContent).toContain('5.01')
      expect(host.textContent).toContain('80')
      expect(host.textContent).not.toContain('9.9')
      request.mockRejectedValueOnce(new TypeError('network'))
      reload()
      await vi.advanceTimersByTimeAsync(0)
      expect(host.textContent).toContain('thinkingCoins.personal.planUnavailable')
      expect(host.textContent).not.toContain('thinkingCoins.personal.pay')
    }
  )

  it('does not let a slower catalog request revive a delisted pack', async () => {
    request
      .mockResolvedValueOnce(Response.json({ plans: [pack] }))
      .mockResolvedValueOnce(Response.json({ plans: [{ ...pack, listed: false }] }))
    mount(() => h(ThinkingCoinsPersonalPlans))
    reload()
    await vi.advanceTimersByTimeAsync(0)
    expect(request.mock.calls[0][1]?.signal?.aborted).toBe(true)
    expect(host.querySelector('.tc-pack-cta')).toBeNull()
  })

  it('does not republish paid defaults over an invalid catalog when changing settings', async () => {
    const settings = { signup_grant: 25, catalog_json: '{' }
    requestJson.mockResolvedValueOnce({ tasks: [] }).mockResolvedValueOnce(settings)
    let config!: ReturnType<typeof useAdminThinkingCoinConfig>
    mount(
      () => h('div'),
      () => {
        config = useAdminThinkingCoinConfig()
      }
    )
    await vi.advanceTimersByTimeAsync(0)
    expect(config.plans.value.map((plan) => plan.key)).toEqual(['trial'])
    expect(notify.errorKey).toHaveBeenCalledWith('thinkingCoins.admin.planInvalid')
    requestJson
      .mockResolvedValueOnce(settings)
      .mockResolvedValueOnce({ tasks: [] })
      .mockResolvedValueOnce(settings)
    await config.publish()
    expect(JSON.parse(String(requestJson.mock.calls[2][1]?.body))).not.toHaveProperty(
      'catalog_json'
    )
    config.addPlan()
    Object.assign(config.plans.value[1], { name: 'Pack', coins: 10, price: 0.001 })
    await config.publish()
    expect(requestJson).toHaveBeenCalledTimes(5)
  })
})

describe('payment record lifecycle', () => {
  it('cancels initial and refreshed order requests on close and supersession', async () => {
    const open = ref(true)
    const revision = ref(0)
    let resolveOld!: (rows: unknown[]) => void
    requestJson
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveOld = resolve
        })
      )
      .mockResolvedValueOnce([order])
      .mockResolvedValueOnce([{ ...order, status: 'cancelled' }])
    mount(() => h(ThinkingCoinsOrdersModal, { modelValue: open.value, revision: revision.value }))
    open.value = false
    await nextTick()
    expect(requestJson.mock.calls[0][1]?.signal?.aborted).toBe(true)
    open.value = true
    await vi.advanceTimersByTimeAsync(0)
    expect(host.textContent).toContain('¥9.90')
    expect(host.textContent).toContain('thinkingCoins.orders.status.paid')
    revision.value++
    await vi.advanceTimersByTimeAsync(0)
    resolveOld([])
    await vi.advanceTimersByTimeAsync(0)
    expect(host.textContent).toContain('thinkingCoins.orders.status.cancelled')
    expect(host.textContent).not.toContain('thinkingCoins.plan.trialName')
  })

  it('keeps filtered admin results and displays the reconciliation code', async () => {
    let resolveOld!: (value: unknown) => void
    const page = { page: 1, page_size: 50, total: 1, status_counts: { paid: 1 }, plans: [] }
    requestJson
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveOld = resolve
        })
      )
      .mockResolvedValueOnce({ ...page, orders: [{ ...order, review_reason: 'refund' }] })
    mount(() => h(AdminThinkingCoinOrdersPanel))
    host.querySelectorAll<HTMLButtonElement>('.tc-chip')[2].click()
    await vi.advanceTimersByTimeAsync(0)
    expect(requestJson.mock.calls[0][1]?.signal?.aborted).toBe(true)
    expect(requestJson.mock.calls[1][0]).toContain('?status=paid')
    resolveOld({ ...page, orders: [] })
    await vi.advanceTimersByTimeAsync(0)
    expect(host.textContent).toContain('refund')
    expect(host.textContent).toContain('MG123')
  })

  it('never lets a pre-payment wallet response undo a credit', async () => {
    let resolveOld!: (value: unknown) => void
    requestJson
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveOld = resolve
        })
      )
      .mockResolvedValueOnce({ eligible: true, balance: 210 })
    const wallet = useThinkingCoins()
    const before = wallet.fetchWallet()
    await wallet.fetchWallet()
    resolveOld({ eligible: true, balance: 10 })
    await before
    expect(sync).toHaveBeenCalledExactlyOnceWith({ eligible: true, balance: 210 })
    expect(wallet.wallet.value?.balance).toBe(210)
  })

  it('drops a stale ledger page when the post-payment refresh takes over', async () => {
    let resolveRefresh!: (value: unknown) => void
    requestJson
      .mockResolvedValueOnce({ page: 1, items: [{ id: 2 }] })
      .mockResolvedValueOnce({ page: 2, items: [{ id: 1 }] })
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveRefresh = resolve
        })
      )
    const wallet = useThinkingCoins()
    await wallet.fetchLedger()
    const append = wallet.fetchLedger(2, 10, true)
    const refresh = wallet.fetchLedger()
    expect(await append).toBeNull()
    expect(wallet.ledgerLoading.value).toBe(true)
    resolveRefresh({ page: 1, items: [{ id: 3 }] })
    await refresh
    expect(wallet.ledgerLoading.value).toBe(false)
    expect(wallet.ledger.value?.items).toEqual([{ id: 3 }])
  })
})

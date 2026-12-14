/**
 * Thinking coin (思维币) wallet API composable.
 */
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  fetchThinkingCoinsWallet,
  syncThinkingCoinsWalletSummary,
} from '@/composables/auth/fetchThinkingCoinsWallet'
import { ledgerItemLabel as resolveLedgerItemLabel } from '@/composables/auth/thinkingCoinsLedgerLabel'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useAuthStore } from '@/stores/auth'
import type {
  AdminThinkingCoinTask,
  ThinkingCoinLedgerResponse,
  ThinkingCoinSettings,
  ThinkingCoinsWallet,
} from '@/types/thinkingCoins'
import { apiRequestJson } from '@/utils/apiClient'

export function formatThinkingCoinBalance(value: number): string {
  return new Intl.NumberFormat(undefined).format(Math.max(0, value))
}

export function useThinkingCoins() {
  const { t, isZh } = useLanguage()
  const notify = useNotifications()
  const router = useRouter()
  const authStore = useAuthStore()
  const wallet = ref<ThinkingCoinsWallet | null>(null)
  const ledger = ref<ThinkingCoinLedgerResponse | null>(null)
  const loading = ref(false)
  const ledgerLoading = ref(false)
  let walletRequest = 0
  let ledgerRequest = 0

  async function fetchWallet(): Promise<ThinkingCoinsWallet | null> {
    const request = ++walletRequest
    loading.value = true
    try {
      const data = await fetchThinkingCoinsWallet()
      // A pre-payment fetch must not overwrite the post-credit balance.
      if (request !== walletRequest) return null
      syncThinkingCoinsWalletSummary(data)
      wallet.value = data
      return data
    } catch {
      if (request === walletRequest) notify.errorKey('thinkingCoins.walletLoadFailed')
      return null
    } finally {
      if (request === walletRequest) loading.value = false
    }
  }

  async function fetchLedger(
    page = 1,
    limit = 20,
    append = false
  ): Promise<ThinkingCoinLedgerResponse | null> {
    const request = ++ledgerRequest
    ledgerLoading.value = true
    let data: ThinkingCoinLedgerResponse
    try {
      data = await apiRequestJson<ThinkingCoinLedgerResponse>(
        `/api/auth/thinking-coins/ledger?page=${page}&limit=${limit}`,
        { method: 'GET' }
      )
    } catch {
      if (request === ledgerRequest) notify.errorKey('thinkingCoins.walletLoadFailed')
      return null
    } finally {
      if (request === ledgerRequest) ledgerLoading.value = false
    }
    if (request !== ledgerRequest) return null
    if (append && ledger.value) {
      ledger.value = {
        ...data,
        items: [...ledger.value.items, ...data.items],
      }
    } else {
      ledger.value = data
    }
    return data
  }

  function taskTitle(task: { title: string; title_en?: string | null }): string {
    if (!isZh.value && task.title_en) {
      return task.title_en
    }
    return task.title
  }

  function taskSubtitle(task: { subtitle?: string | null; subtitle_en?: string | null }): string {
    if (!isZh.value && task.subtitle_en) {
      return task.subtitle_en ?? ''
    }
    return task.subtitle ?? ''
  }

  function ledgerItemLabel(item: ThinkingCoinLedgerResponse['items'][number]): string {
    return resolveLedgerItemLabel(item, t, isZh.value)
  }

  async function handleTaskClick(task: ThinkingCoinsWallet['earn_tasks'][number]): Promise<void> {
    if (task.handler_key === 'copy_referral_link') {
      const userId = authStore.user?.id
      if (!userId) return
      const url = `${window.location.origin}/?ref=${userId}`
      try {
        await navigator.clipboard.writeText(url)
        notify.successKey('thinkingCoins.inviteLinkCopied')
      } catch {
        notify.errorKey('thinkingCoins.admin.orderCopyFailed')
      }
      return
    }
    if (task.handler_key === 'navigate') {
      const route = String(task.action_config?.route ?? '/community')
      await router.push(route)
      return
    }
    if (task.handler_key === 'auto_login' && !task.completed_today) {
      await apiRequestJson<{ credited: number; balance: number }>(
        '/api/auth/thinking-coins/check-in',
        {
          method: 'POST',
        }
      )
      notify.successKey('thinkingCoins.checkInSuccess')
      await fetchWallet()
    }
  }

  return {
    wallet,
    ledger,
    ledgerLoading,
    loading,
    fetchWallet,
    fetchLedger,
    taskTitle,
    taskSubtitle,
    ledgerItemLabel,
    handleTaskClick,
    formatBalance: formatThinkingCoinBalance,
  }
}

export async function fetchAdminThinkingCoinTasks(): Promise<AdminThinkingCoinTask[]> {
  const data = await apiRequestJson<{ tasks: AdminThinkingCoinTask[] }>(
    '/api/auth/admin/thinking-coins/tasks',
    { method: 'GET' }
  )
  return data.tasks
}

export async function updateAdminThinkingCoinTask(
  id: number,
  body: Partial<AdminThinkingCoinTask>
): Promise<AdminThinkingCoinTask> {
  const data = await apiRequestJson<{ task: AdminThinkingCoinTask }>(
    `/api/auth/admin/thinking-coins/tasks/${id}`,
    { method: 'PUT', body: JSON.stringify(body) }
  )
  return data.task
}

export async function fetchAdminThinkingCoinSettings(): Promise<ThinkingCoinSettings> {
  return apiRequestJson<ThinkingCoinSettings>('/api/auth/admin/thinking-coins/settings', {
    method: 'GET',
  })
}

export async function updateAdminThinkingCoinSettings(
  body: ThinkingCoinSettings
): Promise<ThinkingCoinSettings> {
  return apiRequestJson<ThinkingCoinSettings>('/api/auth/admin/thinking-coins/settings', {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export type CreateAdminThinkingCoinTaskBody = {
  slug: string
  title: string
  subtitle?: string
  title_en?: string
  subtitle_en?: string
  reward_amount: number
  monthly_cap?: number | null
  handler_key: string
  action_config?: Record<string, unknown> | null
  sort_order?: number
  is_active?: boolean
}

export async function createAdminThinkingCoinTask(
  body: CreateAdminThinkingCoinTaskBody
): Promise<AdminThinkingCoinTask> {
  const data = await apiRequestJson<{ task: AdminThinkingCoinTask }>(
    '/api/auth/admin/thinking-coins/tasks',
    { method: 'POST', body: JSON.stringify(body) }
  )
  return data.task
}

export async function deleteAdminThinkingCoinTask(id: number): Promise<void> {
  await apiRequestJson<{ ok: boolean }>(`/api/auth/admin/thinking-coins/tasks/${id}`, {
    method: 'DELETE',
  })
}

export interface AdminThinkingCoinOrderRow {
  id: number
  user_id: number
  user_name: string | null
  phone: string | null
  organization_name: string | null
  listing_id: number
  listing_title: string | null
  listing_slug: string | null
  order_type: string
  coins: number | null
  review_reason: string | null
  credited: boolean
  amount_minor: number
  currency: string
  status: string
  payment_method: string | null
  out_trade_no: string
  alipay_trade_no: string | null
  paid_at: string | null
  created_at: string | null
}

export interface AdminThinkingCoinOrderQuery {
  status?: string
  q?: string
  org?: string
  plan?: string
  order_type?: string
  payment?: string
  credited?: string
  created_from?: string
  created_to?: string
  page?: number
}

export interface AdminThinkingCoinOrdersPage {
  total: number
  page: number
  page_size: number
  status_counts: Record<string, number>
  plans: Array<{ key: string; label_key: string }>
  orders: AdminThinkingCoinOrderRow[]
}

export interface AdminThinkingCoinCouponRow {
  id: number
  code: string
  coins: number
  status: string
  note: string | null
  batch_id?: string | null
  redeemed_by_user_id: number | null
  redeemed_by_name: string | null
  redeemed_by_phone?: string | null
  redeemed_at: string | null
  expires_at?: string | null
  created_at: string | null
}

export interface AdminThinkingCoinCouponBatchRow {
  batch_id: string
  note: string | null
  coins: number
  quantity: number
  unused: number
  redeemed: number
  voided: number
  created_by_user_id: number | null
  created_by_name: string | null
  created_at: string | null
  expires_at: string | null
}

export interface AdminThinkingCoinCouponSummary {
  unused: number
  redeemed: number
  void: number
  issued: number
  coins_unused: number
  coins_redeemed: number
  redeemed_today: number
}

export interface AdminThinkingCoinCouponsPage {
  total: number
  page: number
  page_size: number
  scope: string
  status_counts: Record<string, number>
  coupons: AdminThinkingCoinCouponRow[]
}

export interface AdminThinkingCoinCouponBatchesPage {
  total: number
  page: number
  page_size: number
  status_counts: Record<string, number>
  batches: AdminThinkingCoinCouponBatchRow[]
}

export interface AdminThinkingCoinCouponBatchCodes {
  batch_id: string
  note: string | null
  coins: number
  expires_at: string | null
  quantity: number
  codes: string[]
  unused_codes: string[]
}

export interface AdminThinkingCoinDashboard {
  trial_users: number
  wallet_users: number
  paying_users: number
  paid_orders: number
  pending_orders: number
  paid_amount_minor: number
  paid_amount_today_minor: number
  paid_amount_month_minor: number
  pending_amount_minor: number
  coins_outstanding: number
  coins_daily: number
  coins_lasting: number
  coins_sold: number
  coins_granted: number
  coins_spent: number
  coupons_unused: number
  coupons_redeemed: number
  coupons_void: number
  products: Array<{ title: string; orders: number; amount_minor: number }>
}

export interface AdminThinkingCoinTrialUser {
  user_id: number
  name: string | null
  phone: string | null
  organization_name: string | null
  balance: number
  daily_balance: number
  lasting_balance: number
  recharged: boolean
  recharge_count: number
  paid_products: string[]
}

export interface AdminThinkingCoinTrialUsersPage {
  total: number
  page: number
  page_size: number
  users: AdminThinkingCoinTrialUser[]
}

export interface AdminThinkingCoinLedgerEntry {
  id: number
  delta: number
  balance_after: number
  reason: string
  created_at: string | null
}

export async function fetchAdminThinkingCoinDashboard(): Promise<AdminThinkingCoinDashboard> {
  return apiRequestJson<AdminThinkingCoinDashboard>('/api/auth/admin/thinking-coins/dashboard', {
    method: 'GET',
  })
}

export async function fetchAdminThinkingCoinTrialUsers(
  query: { q?: string; page?: number } = {}
): Promise<AdminThinkingCoinTrialUsersPage> {
  const params = new URLSearchParams()
  if (query.q) params.set('q', query.q)
  if (query.page && query.page > 1) params.set('page', String(query.page))
  const suffix = params.toString() ? `?${params.toString()}` : ''
  return apiRequestJson<AdminThinkingCoinTrialUsersPage>(
    `/api/auth/admin/thinking-coins/trial-users${suffix}`,
    { method: 'GET' }
  )
}

export async function fetchAdminThinkingCoinLedger(userId: number): Promise<{
  user_id: number
  name: string | null
  entries: AdminThinkingCoinLedgerEntry[]
}> {
  return apiRequestJson<{
    user_id: number
    name: string | null
    entries: AdminThinkingCoinLedgerEntry[]
  }>(`/api/auth/admin/thinking-coins/trial-users/${userId}/ledger`, {
    method: 'GET',
  })
}

export async function fetchAdminThinkingCoinOrders(
  query: AdminThinkingCoinOrderQuery = {},
  signal?: AbortSignal
): Promise<AdminThinkingCoinOrdersPage> {
  const params = new URLSearchParams()
  if (query.status) params.set('status', query.status)
  if (query.q) params.set('q', query.q)
  if (query.org) params.set('org', query.org)
  if (query.plan) params.set('plan', query.plan)
  if (query.order_type) params.set('order_type', query.order_type)
  if (query.payment) params.set('payment', query.payment)
  if (query.credited) params.set('credited', query.credited)
  if (query.created_from) params.set('created_from', query.created_from)
  if (query.created_to) params.set('created_to', query.created_to)
  if (query.page && query.page > 1) params.set('page', String(query.page))
  const queryText = params.toString()
  const suffix = queryText ? `?${queryText}` : ''
  return apiRequestJson<AdminThinkingCoinOrdersPage>(
    `/api/auth/admin/thinking-coins/orders${suffix}`,
    { method: 'GET', signal, cache: 'no-store' }
  )
}

export async function fetchAdminThinkingCoinCouponSummary(): Promise<AdminThinkingCoinCouponSummary> {
  return apiRequestJson<AdminThinkingCoinCouponSummary>(
    '/api/auth/admin/thinking-coins/coupons/summary',
    { method: 'GET' }
  )
}

export async function fetchAdminThinkingCoinCoupons(
  query: { scope?: string; q?: string; page?: number } = {}
): Promise<AdminThinkingCoinCouponsPage> {
  const params = new URLSearchParams()
  if (query.scope) params.set('scope', query.scope)
  if (query.q) params.set('q', query.q)
  if (query.page && query.page > 1) params.set('page', String(query.page))
  const suffix = params.toString() ? `?${params.toString()}` : ''
  return apiRequestJson<AdminThinkingCoinCouponsPage>(
    `/api/auth/admin/thinking-coins/coupons${suffix}`,
    { method: 'GET' }
  )
}

export async function fetchAdminThinkingCoinCouponBatches(
  query: { q?: string; page?: number } = {}
): Promise<AdminThinkingCoinCouponBatchesPage> {
  const params = new URLSearchParams()
  if (query.q) params.set('q', query.q)
  if (query.page && query.page > 1) params.set('page', String(query.page))
  const suffix = params.toString() ? `?${params.toString()}` : ''
  return apiRequestJson<AdminThinkingCoinCouponBatchesPage>(
    `/api/auth/admin/thinking-coins/coupons/batches${suffix}`,
    { method: 'GET' }
  )
}

export async function fetchAdminThinkingCoinCouponBatchCodes(
  batchId: string
): Promise<AdminThinkingCoinCouponBatchCodes> {
  return apiRequestJson<AdminThinkingCoinCouponBatchCodes>(
    `/api/auth/admin/thinking-coins/coupons/batches/${encodeURIComponent(batchId)}/codes`,
    { method: 'GET' }
  )
}

export async function issueAdminThinkingCoinCoupon(body: {
  coins: number
  quantity?: number
  code?: string
  note?: string
  expires_at?: string | null
}): Promise<{
  batch_id: string
  code: string
  codes: string[]
  count: number
  coins: number
  note: string | null
}> {
  return apiRequestJson<{
    batch_id: string
    code: string
    codes: string[]
    count: number
    coins: number
    note: string | null
  }>('/api/auth/admin/thinking-coins/coupons', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export async function voidAdminThinkingCoinCouponBatch(
  batchId: string
): Promise<{ ok: boolean; voided: number }> {
  return apiRequestJson<{ ok: boolean; voided: number }>(
    `/api/auth/admin/thinking-coins/coupons/batches/${encodeURIComponent(batchId)}/void`,
    { method: 'POST' }
  )
}

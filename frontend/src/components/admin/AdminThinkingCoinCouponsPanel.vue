<script setup lang="ts">
/**
 * Coupon admin: summary, issued batches with create dialog, and redemptions.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { Ticket } from '@lucide/vue'

import ThinkingCoinGiftCard from '@/components/admin/ThinkingCoinGiftCard.vue'
import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  buildCouponBatchCopywriting,
  defaultCouponExpiryIso,
  formatCouponExpiryFromIso,
} from '@/composables/auth/thinkingCoinCouponCards'
import {
  type AdminThinkingCoinCouponBatchRow,
  type AdminThinkingCoinCouponBatchesPage,
  type AdminThinkingCoinCouponSummary,
  type AdminThinkingCoinCouponsPage,
  fetchAdminThinkingCoinCouponBatchCodes,
  fetchAdminThinkingCoinCouponBatches,
  fetchAdminThinkingCoinCouponSummary,
  fetchAdminThinkingCoinCoupons,
  issueAdminThinkingCoinCoupon,
  voidAdminThinkingCoinCouponBatch,
} from '@/composables/auth/useThinkingCoins'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { formatInBeijing } from '@/utils/beijingClock'

type CouponView = 'summary' | 'issued' | 'redeemed'

const { t } = useLanguage()
const notify = useNotifications()

const view = ref<CouponView>('summary')
const loading = ref(false)
const failed = ref(false)
const summary = ref<AdminThinkingCoinCouponSummary | null>(null)
const batchPage = ref<AdminThinkingCoinCouponBatchesPage | null>(null)
const pageData = ref<AdminThinkingCoinCouponsPage | null>(null)
const keyword = ref('')
const page = ref(1)
const showCreate = ref(false)
const cardTitle = ref('')
const cardCoins = ref(200)
const quantity = ref(1)
const expiresOn = ref(defaultCouponExpiryIso())
const issuing = ref(false)
let searchTimer: ReturnType<typeof setTimeout> | null = null

const viewOptions = computed(() => [
  { value: 'summary' as const, labelKey: 'thinkingCoins.admin.couponSegmentSummary' },
  { value: 'issued' as const, labelKey: 'thinkingCoins.admin.couponSegmentIssued' },
  { value: 'redeemed' as const, labelKey: 'thinkingCoins.admin.couponSegmentRedeemed' },
])

const previewTitle = computed(
  () => cardTitle.value.trim() || t('thinkingCoins.admin.couponCustomTitle')
)
const previewCoins = computed(() => Math.max(1, Math.floor(Number(cardCoins.value) || 0)))

const metrics = computed(() => {
  const data = summary.value
  if (!data) return []
  return [
    { label: 'thinkingCoins.admin.couponMetricUnused', value: String(data.unused) },
    { label: 'thinkingCoins.admin.couponMetricRedeemed', value: String(data.redeemed) },
    { label: 'thinkingCoins.admin.couponMetricVoid', value: String(data.void) },
    { label: 'thinkingCoins.admin.couponMetricIssued', value: String(data.issued) },
    { label: 'thinkingCoins.admin.couponMetricCoinsUnused', value: String(data.coins_unused) },
    { label: 'thinkingCoins.admin.couponMetricCoinsRedeemed', value: String(data.coins_redeemed) },
    { label: 'thinkingCoins.admin.couponMetricRedeemedToday', value: String(data.redeemed_today) },
  ]
})

const batches = computed(() => batchPage.value?.batches ?? [])
const coupons = computed(() => pageData.value?.coupons ?? [])
const pageCount = computed(() => {
  if (view.value === 'issued') {
    const total = batchPage.value?.total ?? 0
    const size = batchPage.value?.page_size ?? 50
    return Math.max(1, Math.ceil(total / size))
  }
  const total = pageData.value?.total ?? 0
  const size = pageData.value?.page_size ?? 50
  return Math.max(1, Math.ceil(total / size))
})

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return '—'
  return formatInBeijing(iso) || iso
}

function batchStatusKey(row: AdminThinkingCoinCouponBatchRow): string {
  if (row.unused <= 0 && row.redeemed > 0) {
    return 'thinkingCoins.admin.couponStatusRedeemed'
  }
  if (row.unused <= 0 && row.voided > 0) {
    return 'thinkingCoins.admin.couponStatusVoid'
  }
  if (row.redeemed > 0 && row.unused > 0) {
    return 'thinkingCoins.admin.couponStatusRedeeming'
  }
  return 'thinkingCoins.admin.couponStatusUnused'
}

function batchStatusClass(row: AdminThinkingCoinCouponBatchRow): string {
  if (row.unused <= 0 && row.redeemed > 0) return 'is-redeemed'
  if (row.unused <= 0 && row.voided > 0) return 'is-void'
  if (row.redeemed > 0 && row.unused > 0) return 'is-redeeming'
  return 'is-unused'
}

function resetCreateForm(): void {
  cardTitle.value = ''
  cardCoins.value = 200
  quantity.value = 1
  expiresOn.value = defaultCouponExpiryIso()
}

function openCreate(): void {
  resetCreateForm()
  showCreate.value = true
}

async function copyText(value: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(value)
    notify.successKey('thinkingCoins.admin.orderCopied')
    return true
  } catch {
    notify.errorKey('thinkingCoins.admin.orderCopyFailed')
    return false
  }
}

async function loadSummary(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    summary.value = await fetchAdminThinkingCoinCouponSummary()
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function loadBatches(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    batchPage.value = await fetchAdminThinkingCoinCouponBatches({
      q: keyword.value.trim(),
      page: page.value,
    })
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function loadRedeemed(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    pageData.value = await fetchAdminThinkingCoinCoupons({
      scope: 'redeemed',
      q: keyword.value.trim(),
      page: page.value,
    })
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function loadCurrent(): Promise<void> {
  if (view.value === 'summary') {
    await loadSummary()
    return
  }
  if (view.value === 'issued') {
    await loadBatches()
    return
  }
  await loadRedeemed()
}

function scheduleSearch(): void {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    if (page.value !== 1) {
      page.value = 1
      return
    }
    void loadCurrent()
  }, 300)
}

async function onIssue(): Promise<void> {
  const coins = previewCoins.value
  if (!Number.isFinite(coins) || coins < 1) {
    notify.errorKey('thinkingCoins.admin.couponCoinsInvalid')
    return
  }
  const title = cardTitle.value.trim()
  if (!title) {
    notify.errorKey('thinkingCoins.admin.couponTitleRequired')
    return
  }
  const count = Math.max(1, Math.min(100, Math.floor(Number(quantity.value) || 1)))
  issuing.value = true
  try {
    const created = await issueAdminThinkingCoinCoupon({
      coins,
      quantity: count,
      note: title,
      expires_at: expiresOn.value ? `${expiresOn.value}T23:59:59+08:00` : null,
    })
    showCreate.value = false
    notify.successKey('thinkingCoins.admin.couponBatchIssued', { n: created.count })
    view.value = 'issued'
    page.value = 1
    await loadBatches()
  } catch {
    notify.errorKey('thinkingCoins.admin.couponIssueFailed')
  } finally {
    issuing.value = false
  }
}

async function onCopyCopywriting(row: AdminThinkingCoinCouponBatchRow): Promise<void> {
  try {
    const detail = await fetchAdminThinkingCoinCouponBatchCodes(row.batch_id)
    const codes = detail.unused_codes.length > 0 ? detail.unused_codes : detail.codes
    if (codes.length === 0) {
      notify.errorKey('thinkingCoins.admin.couponCopyCodesEmpty')
      return
    }
    const text = buildCouponBatchCopywriting({
      title: row.note || detail.note || '',
      coins: row.coins,
      quantity: codes.length,
      expiresLabel: formatCouponExpiryFromIso(row.expires_at ?? detail.expires_at),
      codes,
    })
    await copyText(text)
  } catch {
    notify.errorKey('thinkingCoins.admin.orderCopyFailed')
  }
}

async function onCopyCodes(row: AdminThinkingCoinCouponBatchRow): Promise<void> {
  try {
    const detail = await fetchAdminThinkingCoinCouponBatchCodes(row.batch_id)
    const codes = detail.unused_codes.length > 0 ? detail.unused_codes : detail.codes
    if (codes.length === 0) {
      notify.errorKey('thinkingCoins.admin.couponCopyCodesEmpty')
      return
    }
    await copyText(codes.join('\n'))
  } catch {
    notify.errorKey('thinkingCoins.admin.orderCopyFailed')
  }
}

async function onVoidBatch(row: AdminThinkingCoinCouponBatchRow): Promise<void> {
  if (row.unused < 1) return
  try {
    await swissGlassConfirm(
      t('thinkingCoins.admin.couponVoidBatchConfirm', {
        title: row.note || row.batch_id,
        n: row.unused,
      }),
      {
        confirmButtonText: t('thinkingCoins.admin.couponVoid'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  try {
    const result = await voidAdminThinkingCoinCouponBatch(row.batch_id)
    notify.successKey('thinkingCoins.admin.couponBatchVoided', { n: result.voided })
    await loadBatches()
  } catch {
    notify.errorKey('thinkingCoins.admin.couponVoidFailed')
  }
}

watch(view, () => {
  keyword.value = ''
  page.value = 1
  void loadCurrent()
})

watch(page, () => {
  if (view.value === 'issued' || view.value === 'redeemed') {
    void loadCurrent()
  }
})

void loadCurrent()

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="tc-coupons space-y-6">
    <div>
      <h2 class="mb-1 text-base font-semibold text-[#1e3358]">
        <I18nText k="thinkingCoins.admin.navCoupons" />
      </h2>
      <p class="text-sm text-[#7a8ca6]">
        <I18nText k="thinkingCoins.admin.couponsLead" />
      </p>
    </div>

    <AdminSwissSegmented
      v-model="view"
      :options="viewOptions"
      :aria-label="t('thinkingCoins.admin.couponSegmentAria')"
      fit
    />

    <p
      v-if="loading"
      class="tc-state"
    >
      <I18nText k="thinkingCoins.orders.loading" />
    </p>
    <p
      v-else-if="failed"
      class="tc-state is-error"
    >
      <I18nText k="thinkingCoins.admin.loadFailed" />
    </p>

    <div
      v-else-if="view === 'summary' && summary"
      class="tc-metrics"
    >
      <article
        v-for="item in metrics"
        :key="item.label"
        class="tc-metric"
      >
        <span><I18nText :k="item.label" /></span>
        <strong>{{ item.value }}</strong>
      </article>
    </div>

    <template v-else-if="view === 'issued'">
      <div class="tc-toolbar">
        <input
          v-model="keyword"
          class="tc-search"
          type="search"
          :placeholder="t('thinkingCoins.admin.couponSearch')"
          @input="scheduleSearch"
        />
        <button
          type="button"
          class="tc-create"
          @click="openCreate"
        >
          <I18nText k="thinkingCoins.admin.couponCreate" />
        </button>
      </div>

      <p
        v-if="!loading && batches.length === 0"
        class="tc-state"
      >
        <I18nText k="thinkingCoins.admin.emptyCouponIssued" />
      </p>
      <div
        v-else-if="batches.length > 0"
        class="tc-table-wrap"
      >
        <table>
          <thead>
            <tr>
              <th><I18nText k="thinkingCoins.admin.couponCardTitle" /></th>
              <th><I18nText k="thinkingCoins.admin.colCoins" /></th>
              <th><I18nText k="thinkingCoins.admin.colQuantity" /></th>
              <th><I18nText k="thinkingCoins.admin.colStatus" /></th>
              <th><I18nText k="thinkingCoins.admin.couponMetricUnused" /></th>
              <th><I18nText k="thinkingCoins.admin.couponMetricRedeemed" /></th>
              <th><I18nText k="thinkingCoins.admin.colCreator" /></th>
              <th><I18nText k="thinkingCoins.admin.colCreated" /></th>
              <th><I18nText k="thinkingCoins.admin.colExpires" /></th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in batches"
              :key="row.batch_id"
            >
              <td>{{ row.note || '—' }}</td>
              <td class="is-num">{{ row.coins }}</td>
              <td class="is-num">{{ row.quantity }}</td>
              <td>
                <span
                  class="tc-status"
                  :class="batchStatusClass(row)"
                >
                  <I18nText :k="batchStatusKey(row)" />
                </span>
              </td>
              <td class="is-num">{{ row.unused }}</td>
              <td class="is-num">{{ row.redeemed }}</td>
              <td>{{ row.created_by_name || '—' }}</td>
              <td>{{ formatWhen(row.created_at) }}</td>
              <td>{{ formatWhen(row.expires_at) }}</td>
              <td>
                <div class="tc-actions">
                  <button
                    type="button"
                    class="tc-action"
                    @click="onCopyCopywriting(row)"
                  >
                    <I18nText k="thinkingCoins.admin.couponCopyCopywriting" />
                  </button>
                  <button
                    type="button"
                    class="tc-action"
                    @click="onCopyCodes(row)"
                  >
                    <I18nText k="thinkingCoins.admin.couponCopyCodes" />
                  </button>
                  <button
                    v-if="row.unused > 0"
                    type="button"
                    class="tc-void"
                    @click="onVoidBatch(row)"
                  >
                    <I18nText k="thinkingCoins.admin.couponVoid" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div
        v-if="pageCount > 1"
        class="tc-pager"
      >
        <button
          type="button"
          :disabled="page <= 1 || loading"
          @click="page -= 1"
        >
          <I18nText k="thinkingCoins.admin.orderPrev" />
        </button>
        <span>{{ page }} / {{ pageCount }}</span>
        <button
          type="button"
          :disabled="page >= pageCount || loading"
          @click="page += 1"
        >
          <I18nText k="thinkingCoins.admin.orderNext" />
        </button>
      </div>
    </template>

    <template v-else-if="view === 'redeemed'">
      <div class="tc-toolbar">
        <input
          v-model="keyword"
          class="tc-search"
          type="search"
          :placeholder="t('thinkingCoins.admin.couponSearch')"
          @input="scheduleSearch"
        />
      </div>

      <p
        v-if="!loading && coupons.length === 0"
        class="tc-state"
      >
        <I18nText k="thinkingCoins.admin.emptyCouponRedeemed" />
      </p>
      <div
        v-else-if="coupons.length > 0"
        class="tc-table-wrap"
      >
        <table>
          <thead>
            <tr>
              <th><I18nText k="thinkingCoins.admin.colCode" /></th>
              <th><I18nText k="thinkingCoins.admin.colCoins" /></th>
              <th><I18nText k="thinkingCoins.admin.colRedeemedBy" /></th>
              <th><I18nText k="thinkingCoins.admin.colPhone" /></th>
              <th><I18nText k="thinkingCoins.admin.colRedeemedAt" /></th>
              <th><I18nText k="thinkingCoins.admin.couponCardTitle" /></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in coupons"
              :key="row.id"
            >
              <td class="is-mono">{{ row.code }}</td>
              <td class="is-num">{{ row.coins }}</td>
              <td>{{ row.redeemed_by_name || '—' }}</td>
              <td>{{ row.redeemed_by_phone || '—' }}</td>
              <td>{{ formatWhen(row.redeemed_at) }}</td>
              <td>{{ row.note || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div
        v-if="pageCount > 1"
        class="tc-pager"
      >
        <button
          type="button"
          :disabled="page <= 1 || loading"
          @click="page -= 1"
        >
          <I18nText k="thinkingCoins.admin.orderPrev" />
        </button>
        <span>{{ page }} / {{ pageCount }}</span>
        <button
          type="button"
          :disabled="page >= pageCount || loading"
          @click="page += 1"
        >
          <I18nText k="thinkingCoins.admin.orderNext" />
        </button>
      </div>
    </template>

    <SwissGlassDialog
      v-model="showCreate"
      :ribbon="t('swissGlass.hero.adminInline.ribbon')"
      ribbon-key="swissGlass.hero.adminInline.ribbon"
      :title="t('swissGlass.hero.adminInline.title')"
      title-key="swissGlass.hero.adminInline.title"
      :line1="t('swissGlass.hero.adminInline.line1')"
      line1-key="swissGlass.hero.adminInline.line1"
      :line2="t('thinkingCoins.admin.couponCreateTitle')"
      line2-key="thinkingCoins.admin.couponCreateTitle"
      :icon="Ticket"
      width="min(720px, 94vw)"
      @close="resetCreateForm"
    >
      <div class="tc-create-grid">
        <div class="tc-create-form space-y-3 text-sm">
          <label class="block">
            <I18nText k="thinkingCoins.admin.couponCardTitle" />
            <input
              v-model="cardTitle"
              type="text"
              maxlength="40"
              class="mt-1 w-full rounded-lg border border-[#e3edfa] px-3 py-2"
              :placeholder="t('thinkingCoins.admin.couponCardTitlePlaceholder')"
            />
          </label>
          <label class="block">
            <I18nText k="thinkingCoins.admin.colCoins" />
            <input
              v-model.number="cardCoins"
              type="number"
              min="1"
              max="100000"
              class="mt-1 w-full rounded-lg border border-[#e3edfa] px-3 py-2"
            />
          </label>
          <label class="block">
            <I18nText k="thinkingCoins.admin.couponQuantity" />
            <input
              v-model.number="quantity"
              type="number"
              min="1"
              max="100"
              class="mt-1 w-full rounded-lg border border-[#e3edfa] px-3 py-2"
            />
          </label>
          <label class="block">
            <I18nText k="thinkingCoins.admin.colExpires" />
            <input
              v-model="expiresOn"
              type="date"
              class="mt-1 w-full rounded-lg border border-[#e3edfa] px-3 py-2"
            />
          </label>
          <button
            type="button"
            class="tc-create"
            :disabled="issuing"
            @click="onIssue"
          >
            <I18nText k="thinkingCoins.admin.couponIssue" />
          </button>
        </div>

        <div class="tc-preview">
          <p class="tc-preview-label">
            <I18nText k="thinkingCoins.admin.couponPreview" />
          </p>
          <ThinkingCoinGiftCard
            :coins="previewCoins"
            :title="previewTitle"
            :expires-on="expiresOn"
          />
        </div>
      </div>
    </SwissGlassDialog>
  </section>
</template>

<style scoped>
.tc-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
  gap: 0.75rem;
}

.tc-metric {
  padding: 0.85rem 0.95rem;
  border: 1px solid #ece7f4;
  border-radius: 0.95rem;
  background: #fff;
}

.tc-metric span {
  color: #7a8ca6;
  font-size: 0.75rem;
}

.tc-metric strong {
  display: block;
  margin-top: 0.35rem;
  font-size: 1.2rem;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.tc-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}

.tc-search {
  width: min(100%, 22rem);
  height: 2.25rem;
  padding: 0 0.7rem;
  border: 1px solid #e3edfa;
  border-radius: 0.65rem;
  background: #fff;
  font-size: 0.875rem;
}

.tc-create,
.tc-void,
.tc-action,
.tc-pager button {
  height: 2.25rem;
  padding: 0 0.9rem;
  border: 0;
  border-radius: 999px;
  font-size: 0.8125rem;
  cursor: pointer;
}

.tc-create {
  background: linear-gradient(90deg, #247aeb 0%, #47adfa 100%);
  color: #fff;
  box-shadow: 0 4px 10px rgb(38 115 217 / 0.25);
}

.tc-create:disabled,
.tc-pager button:disabled {
  opacity: 0.5;
  cursor: default;
}

.tc-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.tc-action {
  background: #eaf2fe;
  color: #1e3358;
}

.tc-void {
  background: #eaf2fe;
  color: #4c6285;
}

.tc-state {
  margin: 0;
  font-size: 0.875rem;
  color: #7a8ca6;
}

.tc-state.is-error {
  color: #b45309;
}

.tc-table-wrap {
  overflow-x: auto;
  border: 1px solid #e3edfa;
  border-radius: 0.9rem;
  background: #fff;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}

th,
td {
  padding: 0.7rem 0.85rem;
  text-align: left;
  border-bottom: 1px solid #eaf2fe;
  white-space: nowrap;
}

th {
  font-size: 0.75rem;
  font-weight: 600;
  color: #7a8ca6;
  background: #f5f9fe;
}

td.is-num {
  font-variant-numeric: tabular-nums;
}

td.is-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.8125rem;
}

.tc-status {
  display: inline-flex;
  padding: 0.1rem 0.5rem;
  border-radius: 999px;
  font-size: 0.75rem;
  background: #eaf2fe;
  color: #4c6285;
}

.tc-status.is-unused {
  background: #ecfdf3;
  color: #047857;
}

.tc-status.is-redeeming {
  background: #fff7ed;
  color: #c2410c;
}

.tc-status.is-redeemed {
  background: #eef2ff;
  color: #4338ca;
}

.tc-status.is-void {
  background: #eaf2fe;
  color: #7a8ca6;
}

.tc-pager {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: #4c6285;
  font-size: 0.8125rem;
}

.tc-pager button {
  background: #eaf2fe;
  color: #1e3358;
}

.tc-create-grid {
  display: grid;
  grid-template-columns: minmax(0, 16rem) minmax(0, 1fr);
  gap: 1rem;
  align-items: start;
}

.tc-preview-label {
  margin: 0 0 0.55rem;
  color: #7a8ca6;
  font-size: 0.75rem;
}

@media (max-width: 760px) {
  .tc-create-grid {
    grid-template-columns: 1fr;
  }
}
</style>

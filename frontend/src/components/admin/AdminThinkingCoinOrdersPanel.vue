<script setup lang="ts">
/**
 * Admin order list: payment, credit and reconciliation.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { ListFilter } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  ORDER_STATUSES,
  type OrderFilter,
  formatOrderPrice,
  orderFilterOptions,
  orderStatusKey,
} from '@/composables/auth/thinkingCoinOrders'
import {
  type AdminThinkingCoinOrdersPage,
  fetchAdminThinkingCoinOrders,
} from '@/composables/auth/useThinkingCoins'
import { formatInBeijing } from '@/utils/beijingClock'

const { t } = useLanguage()
const notify = useNotifications()

const loading = ref(false)
const failed = ref(false)
const pageData = ref<AdminThinkingCoinOrdersPage | null>(null)
const status = ref('')
const keyword = ref('')
const orgKeyword = ref('')
const plan = ref('')
const orderType = ref('')
const payment = ref('')
const credited = ref('')
const createdFrom = ref('')
const createdTo = ref('')
const page = ref(1)
const openFilter = ref<OrderFilter | null>(null)
const popoverStyle = ref({ top: '0px', left: '0px' })
const orgInput = ref<HTMLInputElement | null>(null)

const menuItems = computed(() => orderFilterOptions(openFilter.value, pageData.value?.plans ?? []))
const filters = { plan, type: orderType, credited, payment, status, org: orgKeyword }
const menuValue = computed(() => (openFilter.value ? filters[openFilter.value].value : ''))
let searchTimer: ReturnType<typeof setTimeout> | undefined
let request: AbortController | undefined

const orders = computed(() => (loading.value || failed.value ? [] : (pageData.value?.orders ?? [])))
const total = computed(() => pageData.value?.total ?? 0)
const pageSize = computed(() => pageData.value?.page_size ?? 50)
const pageCount = computed(() =>
  Math.min(200, Math.max(1, Math.ceil(total.value / pageSize.value)))
)
const filtered = computed(
  () =>
    status.value !== '' ||
    keyword.value.trim() !== '' ||
    orgKeyword.value.trim() !== '' ||
    plan.value !== '' ||
    orderType.value !== '' ||
    payment.value !== '' ||
    credited.value !== '' ||
    createdFrom.value !== '' ||
    createdTo.value !== ''
)
function formatWhen(iso: string | null): string {
  if (!iso) return '—'
  return formatInBeijing(iso) || iso
}

function typeKey(value: string): string {
  if (value === 'topup' || value === 'subscription') {
    return `thinkingCoins.orders.type.${value}`
  }
  return 'thinkingCoins.admin.orderTypeOther'
}

function countFor(name: string): number {
  if (!name) return Object.values(pageData.value?.status_counts ?? {}).reduce((a, b) => a + b, 0)
  return pageData.value?.status_counts[name] ?? 0
}

async function load(): Promise<void> {
  clearTimeout(searchTimer)
  request?.abort()
  request = new AbortController()
  const { signal } = request
  loading.value = true
  failed.value = false
  try {
    const result = await fetchAdminThinkingCoinOrders(
      {
        status: status.value || undefined,
        q: keyword.value.trim() || undefined,
        org: orgKeyword.value.trim() || undefined,
        plan: plan.value || undefined,
        order_type: orderType.value || undefined,
        payment: payment.value || undefined,
        credited: credited.value || undefined,
        created_from: createdFrom.value || undefined,
        created_to: createdTo.value || undefined,
        page: page.value,
      },
      signal
    )
    if (signal.aborted) return
    pageData.value = result
    if (page.value > pageCount.value) page.value = pageCount.value
  } catch {
    if (!signal.aborted) failed.value = true
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

function resetPage(): void {
  if (page.value === 1) void load()
  else page.value = 1
}

function scheduleSearch(): void {
  request?.abort()
  loading.value = true
  clearTimeout(searchTimer)
  searchTimer = setTimeout(resetPage, 300)
}

function toggleFilter(key: OrderFilter, event: MouseEvent): void {
  if (openFilter.value === key) {
    openFilter.value = null
    return
  }
  const target = event.currentTarget
  if (!(target instanceof HTMLElement)) return
  const rect = target.getBoundingClientRect()
  const width = 220
  popoverStyle.value = {
    top: `${rect.bottom + 6}px`,
    left: `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`,
  }
  openFilter.value = key
  if (key === 'org') {
    void nextTick(() => orgInput.value?.focus())
  }
}

function pickFilter(value: string): void {
  if (openFilter.value) filters[openFilter.value].value = value
  openFilter.value = null
}

function closeFilterFromPointer(event: Event): void {
  const target = event.target
  if (!(target instanceof Element)) return
  if (target.closest('.th-filter-btn, .th-popover')) return
  openFilter.value = null
}

async function copyText(value: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(value)
    notify.successKey('thinkingCoins.admin.orderCopied')
  } catch {
    notify.errorKey('thinkingCoins.admin.orderCopyFailed')
  }
}

watch([status, plan, orderType, payment, credited, createdFrom, createdTo], resetPage)
watch(page, load, { immediate: true })

onMounted(() => {
  document.addEventListener('pointerdown', closeFilterFromPointer)
})

onBeforeUnmount(() => {
  request?.abort()
  clearTimeout(searchTimer)
  document.removeEventListener('pointerdown', closeFilterFromPointer)
})
</script>

<template>
  <div class="tc-orders">
    <div class="tc-filters">
      <div
        class="tc-status-row"
        role="tablist"
      >
        <button
          type="button"
          class="tc-chip"
          :class="{ 'is-on': status === '' }"
          @click="status = ''"
        >
          <I18nText k="thinkingCoins.admin.orderFilterAll" />
          <span>{{ countFor('') }}</span>
        </button>
        <button
          v-for="name in ORDER_STATUSES"
          :key="name"
          type="button"
          class="tc-chip"
          :class="{ 'is-on': status === name }"
          @click="status = name"
        >
          <I18nText :k="`thinkingCoins.orders.status.${name}`" />
          <span>{{ countFor(name) }}</span>
        </button>
      </div>
      <label class="tc-search">
        <input
          v-model="keyword"
          type="search"
          maxlength="80"
          :placeholder="t('thinkingCoins.admin.orderSearchPlaceholder')"
          @input="scheduleSearch"
        />
      </label>
      <label>
        <span><I18nText k="thinkingCoins.admin.orderDateFrom" /></span>
        <input
          v-model="createdFrom"
          type="date"
        />
      </label>
      <label>
        <span><I18nText k="thinkingCoins.admin.orderDateTo" /></span>
        <input
          v-model="createdTo"
          type="date"
        />
      </label>
    </div>

    <p class="tc-orders-meta flex items-center gap-3">
      <I18nText
        v-if="!loading && !failed"
        k="thinkingCoins.admin.orderTotal"
        :params="{ n: total }"
      />
      <button
        type="button"
        :disabled="loading"
        class="underline"
        @click="load"
      >
        <I18nText k="common.refresh" />
      </button>
    </p>

    <p
      v-if="loading"
      class="tc-orders-state"
    >
      <I18nText k="thinkingCoins.orders.loading" />
    </p>
    <p
      v-else-if="failed"
      class="tc-orders-state is-error"
    >
      <I18nText k="thinkingCoins.admin.loadFailed" />
    </p>
    <div class="tc-orders-table">
      <p
        v-if="!loading && !failed && orders.length === 0"
        class="tc-orders-state"
      >
        <I18nText
          :k="
            filtered ? 'thinkingCoins.admin.emptyOrdersFiltered' : 'thinkingCoins.admin.emptyOrders'
          "
        />
      </p>
      <table>
        <thead>
          <tr>
            <th><I18nText k="thinkingCoins.admin.colOrderId" /></th>
            <th><I18nText k="thinkingCoins.admin.colUser" /></th>
            <th><I18nText k="thinkingCoins.admin.colPhone" /></th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.admin.colOrg" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': orgKeyword.trim() !== '', 'is-open': openFilter === 'org' }"
                  :aria-label="t('thinkingCoins.admin.colOrg')"
                  @click="toggleFilter('org', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.orders.col.product" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': plan !== '', 'is-open': openFilter === 'plan' }"
                  :aria-label="t('thinkingCoins.orders.col.product')"
                  @click="toggleFilter('plan', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.orders.col.type" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': orderType !== '', 'is-open': openFilter === 'type' }"
                  :aria-label="t('thinkingCoins.orders.col.type')"
                  @click="toggleFilter('type', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.admin.colCoinsGranted" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': credited !== '', 'is-open': openFilter === 'credited' }"
                  :aria-label="t('thinkingCoins.admin.colCoinsGranted')"
                  @click="toggleFilter('credited', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th><I18nText k="thinkingCoins.orders.col.price" /></th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.orders.col.payment" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': payment !== '', 'is-open': openFilter === 'payment' }"
                  :aria-label="t('thinkingCoins.orders.col.payment')"
                  @click="toggleFilter('payment', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th>
              <span class="th-label">
                <I18nText k="thinkingCoins.orders.col.status" />
                <button
                  type="button"
                  class="th-filter-btn"
                  :class="{ 'is-on': status !== '', 'is-open': openFilter === 'status' }"
                  :aria-label="t('thinkingCoins.orders.col.status')"
                  @click="toggleFilter('status', $event)"
                >
                  <ListFilter :size="13" />
                </button>
              </span>
            </th>
            <th><I18nText k="thinkingCoins.admin.colCreatedAt" /></th>
            <th><I18nText k="thinkingCoins.admin.colPaidAt" /></th>
            <th><I18nText k="thinkingCoins.orders.col.tradeNo" /></th>
            <th><I18nText k="thinkingCoins.admin.colAlipayNo" /></th>
          </tr>
        </thead>
        <tbody v-if="orders.length > 0">
          <tr
            v-for="row in orders"
            :key="row.id"
          >
            <td class="is-num">{{ row.id }}</td>
            <td>
              <div>{{ row.user_name || '—' }}</div>
              <div class="is-sub">{{ row.user_id }}</div>
            </td>
            <td>{{ row.phone || '—' }}</td>
            <td>{{ row.organization_name || '—' }}</td>
            <td>{{ row.listing_title || '—' }}</td>
            <td><I18nText :k="typeKey(row.order_type)" /></td>
            <td class="is-num">
              <template v-if="row.coins == null">—</template>
              <template v-else>
                {{ row.coins }}
                <span
                  class="tc-credit"
                  :class="{ 'is-yes': row.credited }"
                >
                  <I18nText
                    :k="
                      row.credited
                        ? 'thinkingCoins.admin.orderCredited'
                        : 'thinkingCoins.admin.orderNotCredited'
                    "
                  />
                </span>
              </template>
            </td>
            <td class="is-num">{{ formatOrderPrice(row.amount_minor, row.currency) }}</td>
            <td>
              <I18nText
                v-if="row.payment_method === 'alipay'"
                k="thinkingCoins.admin.orderPaymentAlipay"
              />
              <template v-else>—</template>
            </td>
            <td>
              <span
                class="tc-status"
                :class="`is-${row.status}`"
              >
                <I18nText
                  v-if="orderStatusKey(row.status)"
                  :k="`thinkingCoins.orders.status.${row.status}`"
                />
                <template v-else>{{ row.status }}</template>
              </span>
              <div
                v-if="row.review_reason"
                class="text-xs text-amber-700"
              >
                <I18nText k="admin.showcase.stats.pending" /> · <code>{{ row.review_reason }}</code>
              </div>
            </td>
            <td>{{ formatWhen(row.created_at) }}</td>
            <td>{{ formatWhen(row.paid_at) }}</td>
            <td>
              <button
                type="button"
                class="tc-copy"
                @click="copyText(row.out_trade_no)"
              >
                {{ row.out_trade_no }}
              </button>
            </td>
            <td>
              <button
                v-if="row.alipay_trade_no"
                type="button"
                class="tc-copy"
                @click="copyText(row.alipay_trade_no)"
              >
                {{ row.alipay_trade_no }}
              </button>
              <template v-else>—</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Teleport to="body">
      <div
        v-if="openFilter"
        class="th-popover"
        :style="popoverStyle"
        @pointerdown.stop
      >
        <input
          v-if="openFilter === 'org'"
          ref="orgInput"
          v-model="orgKeyword"
          maxlength="80"
          class="th-filter"
          type="search"
          :placeholder="t('thinkingCoins.admin.orderSearchPlaceholder')"
          @input="scheduleSearch"
        />
        <div
          v-else
          class="th-menu"
          role="menu"
        >
          <button
            v-for="[value, key] in menuItems"
            :key="value || 'all'"
            type="button"
            role="menuitem"
            class="th-menu-item"
            :class="{ 'is-current': value === menuValue }"
            @click="pickFilter(value)"
          >
            <I18nText :k="key" />
          </button>
        </div>
      </div>
    </Teleport>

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
  </div>
</template>

<style scoped>
.tc-orders {
  margin-top: 1rem;
}

.tc-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 0.75rem;
}

.tc-status-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.tc-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  height: 2rem;
  padding: 0 0.7rem;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  color: #57534e;
  font-size: 0.8125rem;
  cursor: pointer;
}

.tc-chip span {
  color: #a8a29e;
  font-variant-numeric: tabular-nums;
}

.tc-chip.is-on {
  border-color: #1c1917;
  background: #1c1917;
  color: #fff;
}

.tc-chip.is-on span {
  color: #d6d3d1;
}

.tc-filters label {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  font-size: 0.75rem;
  color: #57534e;
}

.tc-search {
  flex: 1;
  min-width: 12rem;
}

.tc-filters input {
  height: 2.25rem;
  padding: 0 0.7rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.55rem;
  background: #fff;
  color: #1c1917;
  font-size: 0.875rem;
}

.tc-orders-meta,
.tc-orders-state {
  margin: 0.85rem 0 0;
  font-size: 0.8125rem;
  color: #78716c;
}

.tc-orders-state.is-error {
  color: #b45309;
}

.tc-orders-table {
  margin-top: 0.75rem;
  overflow-x: auto;
  border: 1px solid #e7e5e4;
  border-radius: 0.9rem;
  background: #fff;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8125rem;
}

th,
td {
  padding: 0.65rem 0.75rem;
  text-align: left;
  border-bottom: 1px solid #f5f5f4;
  white-space: nowrap;
  vertical-align: top;
}

th {
  font-size: 0.75rem;
  font-weight: 600;
  color: #78716c;
  background: #fafaf9;
}

.th-label {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
}

.th-filter-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.25rem;
  height: 1.25rem;
  padding: 0;
  border: 0;
  border-radius: 0.3rem;
  background: transparent;
  color: #a8a29e;
  opacity: 0;
  cursor: pointer;
}

th:hover .th-filter-btn,
.th-filter-btn.is-on,
.th-filter-btn.is-open {
  opacity: 1;
}

.th-filter-btn.is-on,
.th-filter-btn.is-open {
  color: #1c1917;
  background: #e7e5e4;
}

.th-popover {
  position: fixed;
  z-index: 40;
  min-width: 168px;
  padding: 0.3rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.65rem;
  background: #fff;
  box-shadow: 0 8px 24px rgba(28, 25, 23, 0.08);
}

.th-menu {
  display: flex;
  flex-direction: column;
}

.th-menu-item {
  padding: 0.4rem 0.6rem;
  border: 0;
  border-radius: 0.4rem;
  background: transparent;
  color: #1c1917;
  font-size: 0.8125rem;
  text-align: left;
  cursor: pointer;
}

.th-menu-item:hover,
.th-menu-item.is-current {
  background: #f5f5f4;
}

.th-filter {
  display: block;
  width: 100%;
  height: 2rem;
  padding: 0 0.45rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.4rem;
  background: #fff;
  color: #1c1917;
  font-size: 0.8125rem;
  font-weight: 400;
}

.is-num {
  font-variant-numeric: tabular-nums;
}

.is-sub {
  margin-top: 0.1rem;
  color: #a8a29e;
  font-size: 0.75rem;
}

.tc-credit {
  display: inline-flex;
  margin-left: 0.35rem;
  padding: 0.05rem 0.4rem;
  border-radius: 999px;
  background: #f5f5f4;
  color: #78716c;
  font-size: 0.6875rem;
}

.tc-credit.is-yes {
  background: #ecfdf3;
  color: #047857;
}

.tc-status {
  display: inline-flex;
  padding: 0.1rem 0.5rem;
  border-radius: 999px;
  font-size: 0.75rem;
  background: #f5f5f4;
  color: #57534e;
}

.tc-status.is-paid {
  background: #ecfdf3;
  color: #047857;
}

.tc-status.is-pending {
  background: #fff7ed;
  color: #c2410c;
}

.tc-copy {
  padding: 0;
  border: 0;
  background: transparent;
  color: #44403c;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.75rem;
  cursor: pointer;
}

.tc-pager {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.85rem;
  font-size: 0.8125rem;
  color: #57534e;
}

.tc-pager button {
  height: 2rem;
  padding: 0 0.75rem;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  cursor: pointer;
}

.tc-pager button:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>

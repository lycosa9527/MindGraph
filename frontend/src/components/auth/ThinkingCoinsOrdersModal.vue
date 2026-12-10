<script setup lang="ts">
/**
 * Personal order management: current plan + payment records (no self-serve refund).
 */
import { computed, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'
import { Loader2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import {
  fetchMyMarketOrders,
  formatOrderYuan,
  type ThinkingCoinMarketOrder,
} from '@/composables/auth/thinkingCoinOrders'
import { useLanguage } from '@/composables/core/useLanguage'
import { formatInBeijing } from '@/utils/beijingClock'

const visible = defineModel<boolean>({ required: true })

const { t } = useLanguage()

const loading = ref(false)
const loadError = ref('')
const orders = ref<ThinkingCoinMarketOrder[]>([])

const currentPlanName = computed(() => t('thinkingCoins.plan.trialName'))

function statusLabel(status: string): string {
  const key = `thinkingCoins.orders.status.${status}`
  const label = t(key)
  return label === key ? status : label
}

function typeLabel(order: ThinkingCoinMarketOrder): string {
  if (order.listing_kind === 'subscription_plan' || order.subscription_id) {
    return t('thinkingCoins.orders.type.subscription')
  }
  return t('thinkingCoins.orders.type.topup')
}

function productLabel(order: ThinkingCoinMarketOrder): string {
  const title = (order.listing_title ?? '').trim()
  if (title) {
    return title
  }
  if (order.listing_slug === 'thinking-coin-topup') {
    return t('thinkingCoins.plan.packName')
  }
  return t('thinkingCoins.orders.unknownProduct')
}

function paymentLabel(order: ThinkingCoinMarketOrder): string {
  if (order.payment_method === 'alipay') {
    return t('thinkingCoins.personal.alipay')
  }
  return t('thinkingCoins.orders.paymentUnknown')
}

function formatTime(iso: string): string {
  return formatInBeijing(iso) || iso
}

function shortTradeNo(value: string): string {
  if (value.length <= 18) {
    return value
  }
  return `${value.slice(0, 10)}…${value.slice(-4)}`
}

async function copyTradeNo(value: string) {
  try {
    await navigator.clipboard.writeText(value)
  } catch {
    // Ignore clipboard failures; the full number is still visible via title.
  }
}

async function loadOrders() {
  loading.value = true
  loadError.value = ''
  try {
    orders.value = await fetchMyMarketOrders()
  } catch (error) {
    orders.value = []
    loadError.value = error instanceof Error ? error.message : t('thinkingCoins.orders.loadFailed')
  } finally {
    loading.value = false
  }
}

watch(visible, (open) => {
  if (open) {
    void loadOrders()
  }
})

function close() {
  visible.value = false
}
</script>

<template>
  <ElDialog
    v-model="visible"
    width="min(920px, 94vw)"
    top="8vh"
    append-to-body
    destroy-on-close
    :show-close="false"
    class="tc-orders-dialog"
    @closed="close"
  >
    <template #header>
      <div class="tc-orders-head">
        <h2 class="tc-orders-title">
          <I18nText k="thinkingCoins.orders.title" />
        </h2>
        <button
          type="button"
          class="tc-orders-close"
          :aria-label="t('common.close')"
          @click="close"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </template>

    <div class="tc-orders-body">
      <section class="tc-orders-block">
        <p class="tc-orders-label">
          <I18nText k="thinkingCoins.orders.currentPlan" />
        </p>
        <div class="tc-orders-plan">
          {{ currentPlanName }}
        </div>
      </section>

      <section class="tc-orders-block">
        <p class="tc-orders-label">
          <I18nText k="thinkingCoins.orders.paymentRecords" />
        </p>

        <div
          v-if="loading && orders.length === 0"
          class="tc-orders-empty"
        >
          <Loader2 class="h-4 w-4 animate-spin" />
          <I18nText k="thinkingCoins.orders.loading" />
        </div>

        <div
          v-else-if="loadError"
          class="tc-orders-empty tc-orders-empty--error"
        >
          {{ loadError }}
        </div>

        <div
          v-else-if="orders.length === 0"
          class="tc-orders-empty"
        >
          <I18nText k="thinkingCoins.orders.empty" />
        </div>

        <div
          v-else
          class="tc-orders-table-wrap"
        >
          <table class="tc-orders-table">
            <thead>
              <tr>
                <th>
                  <I18nText k="thinkingCoins.orders.col.product" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.type" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.price" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.time" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.tradeNo" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.payment" />
                </th>
                <th>
                  <I18nText k="thinkingCoins.orders.col.status" />
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="order in orders"
                :key="order.id"
              >
                <td>{{ productLabel(order) }}</td>
                <td>{{ typeLabel(order) }}</td>
                <td>{{ formatOrderYuan(order.amount_minor) }}</td>
                <td>{{ formatTime(order.paid_at || order.created_at) }}</td>
                <td>
                  <button
                    type="button"
                    class="tc-orders-trade"
                    :title="order.out_trade_no"
                    @click="copyTradeNo(order.out_trade_no)"
                  >
                    {{ shortTradeNo(order.out_trade_no) }}
                  </button>
                </td>
                <td>{{ paymentLabel(order) }}</td>
                <td>
                  <span
                    class="tc-orders-status"
                    :data-status="order.status"
                  >
                    {{ statusLabel(order.status) }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </ElDialog>
</template>

<style scoped>
.tc-orders-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.tc-orders-title {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  color: #1c1917;
}

.tc-orders-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #78716c;
  cursor: pointer;
}

.tc-orders-close:hover {
  background: #f5f5f4;
  color: #1c1917;
}

.tc-orders-body {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.tc-orders-block {
  min-width: 0;
}

.tc-orders-label {
  margin: 0 0 0.5rem;
  font-size: 0.8125rem;
  color: #78716c;
}

.tc-orders-plan {
  border: 1px solid #e7e5e4;
  border-radius: 0.85rem;
  background: #fff;
  padding: 0.9rem 1rem;
  font-size: 0.95rem;
  font-weight: 600;
  color: #1c1917;
}

.tc-orders-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  min-height: 7rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.85rem;
  background: #fafaf9;
  color: #78716c;
  font-size: 0.875rem;
}

.tc-orders-empty--error {
  color: #b91c1c;
}

.tc-orders-table-wrap {
  overflow-x: auto;
  border: 1px solid #e7e5e4;
  border-radius: 0.85rem;
}

.tc-orders-table {
  width: 100%;
  min-width: 44rem;
  border-collapse: collapse;
  font-size: 0.8125rem;
}

.tc-orders-table th {
  padding: 0.7rem 0.85rem;
  background: #f5f5f4;
  color: #78716c;
  font-weight: 600;
  text-align: left;
  white-space: nowrap;
}

.tc-orders-table td {
  padding: 0.85rem;
  border-top: 1px solid #f0eeec;
  color: #1c1917;
  white-space: nowrap;
}

.tc-orders-trade {
  border: 0;
  background: transparent;
  padding: 0;
  color: #57534e;
  cursor: pointer;
  font: inherit;
}

.tc-orders-trade:hover {
  color: #1c1917;
  text-decoration: underline;
}

.tc-orders-status {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  background: #f5f5f4;
  padding: 0.15rem 0.55rem;
  color: #57534e;
  font-size: 0.75rem;
  font-weight: 600;
}

.tc-orders-status[data-status='paid'] {
  background: #ecfdf5;
  color: #047857;
}

.tc-orders-status[data-status='pending'] {
  background: #fff7ed;
  color: #c2410c;
}

.tc-orders-status[data-status='closed'],
.tc-orders-status[data-status='cancelled'] {
  background: #f5f5f4;
  color: #a8a29e;
}
</style>

<style>
.tc-orders-dialog.el-dialog {
  border-radius: 1rem;
  overflow: hidden;
}

.tc-orders-dialog .el-dialog__header {
  margin: 0;
  padding: 1.1rem 1.25rem 0.75rem;
}

.tc-orders-dialog .el-dialog__body {
  padding: 0.5rem 1.25rem 1.35rem;
}
</style>

<script setup lang="ts">
/**
 * Platform thinking-coin operating figures: revenue, stock, users, coupons.
 */
import { computed, onMounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import {
  type AdminThinkingCoinDashboard,
  fetchAdminThinkingCoinDashboard,
} from '@/composables/auth/useThinkingCoins'

const loading = ref(true)
const failed = ref(false)
const stats = ref<AdminThinkingCoinDashboard | null>(null)

function formatMinor(minor: number): string {
  return `¥${(minor / 100).toFixed(2)}`
}

const groups = computed(() => {
  const data = stats.value
  if (!data) return []
  return [
    {
      title: 'thinkingCoins.admin.dashSectionRevenue',
      items: [
        { label: 'thinkingCoins.admin.dashPaidTotal', value: formatMinor(data.paid_amount_minor) },
        {
          label: 'thinkingCoins.admin.dashPaidToday',
          value: formatMinor(data.paid_amount_today_minor),
        },
        {
          label: 'thinkingCoins.admin.dashPaidMonth',
          value: formatMinor(data.paid_amount_month_minor),
        },
        { label: 'thinkingCoins.admin.dashPaidOrders', value: String(data.paid_orders) },
        { label: 'thinkingCoins.admin.dashPendingOrders', value: String(data.pending_orders) },
        {
          label: 'thinkingCoins.admin.dashPendingAmount',
          value: formatMinor(data.pending_amount_minor),
        },
        { label: 'thinkingCoins.admin.dashPayingUsers', value: String(data.paying_users) },
      ],
    },
    {
      title: 'thinkingCoins.admin.dashSectionCoins',
      items: [
        {
          label: 'thinkingCoins.admin.dashCoinsOutstanding',
          value: String(data.coins_outstanding),
        },
        { label: 'thinkingCoins.admin.dashCoinsDaily', value: String(data.coins_daily) },
        { label: 'thinkingCoins.admin.dashCoinsLasting', value: String(data.coins_lasting) },
        { label: 'thinkingCoins.admin.dashCoinsSold', value: String(data.coins_sold) },
        { label: 'thinkingCoins.admin.dashCoinsGranted', value: String(data.coins_granted) },
        { label: 'thinkingCoins.admin.dashCoinsSpent', value: String(data.coins_spent) },
      ],
    },
    {
      title: 'thinkingCoins.admin.dashSectionUsers',
      items: [
        { label: 'thinkingCoins.admin.dashTrialUsers', value: String(data.trial_users) },
        { label: 'thinkingCoins.admin.dashWalletUsers', value: String(data.wallet_users) },
      ],
    },
    {
      title: 'thinkingCoins.admin.dashSectionCoupons',
      items: [
        { label: 'thinkingCoins.admin.dashCouponUnused', value: String(data.coupons_unused) },
        { label: 'thinkingCoins.admin.dashCouponRedeemed', value: String(data.coupons_redeemed) },
        { label: 'thinkingCoins.admin.dashCouponVoid', value: String(data.coupons_void) },
      ],
    },
  ]
})

onMounted(() => {
  void fetchAdminThinkingCoinDashboard()
    .then((payload) => {
      stats.value = payload
    })
    .catch(() => {
      failed.value = true
    })
    .finally(() => {
      loading.value = false
    })
})
</script>

<template>
  <section class="tc-dash">
    <p
      v-if="loading"
      class="tc-dash-state"
    >
      <I18nText k="thinkingCoins.orders.loading" />
    </p>
    <p
      v-else-if="failed || !stats"
      class="tc-dash-state is-error"
    >
      <I18nText k="thinkingCoins.admin.loadFailed" />
    </p>
    <template v-else>
      <section
        v-for="group in groups"
        :key="group.title"
        class="tc-dash-group"
      >
        <h3><I18nText :k="group.title" /></h3>
        <div class="tc-metrics">
          <article
            v-for="item in group.items"
            :key="item.label"
            class="tc-metric"
          >
            <span><I18nText :k="item.label" /></span>
            <strong>{{ item.value }}</strong>
          </article>
        </div>
      </section>

      <section class="tc-dash-group">
        <h3><I18nText k="thinkingCoins.admin.dashProducts" /></h3>
        <p
          v-if="stats.products.length === 0"
          class="tc-dash-state"
        >
          <I18nText k="thinkingCoins.admin.dashEmptyProducts" />
        </p>
        <div
          v-else
          class="tc-table-wrap"
        >
          <table>
            <thead>
              <tr>
                <th><I18nText k="thinkingCoins.admin.orderProduct" /></th>
                <th><I18nText k="thinkingCoins.admin.dashProductOrders" /></th>
                <th><I18nText k="thinkingCoins.admin.dashProductAmount" /></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in stats.products"
                :key="row.title"
              >
                <td>{{ row.title }}</td>
                <td class="is-num">{{ row.orders }}</td>
                <td class="is-num">{{ formatMinor(row.amount_minor) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.tc-dash-group h3 {
  margin: 0;
  color: #1c1917;
}

.tc-dash-state {
  margin: 0;
  font-size: 0.875rem;
  line-height: 1.5;
  color: #78716c;
}

.tc-dash-state.is-error {
  color: #b45309;
}

.tc-dash-group {
  margin-top: 1.25rem;
}

.tc-dash-group h3 {
  margin-bottom: 0.65rem;
  font-size: 0.8125rem;
  font-weight: 600;
}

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
  color: #78716c;
  font-size: 0.75rem;
}

.tc-metric strong {
  display: block;
  margin-top: 0.35rem;
  font-size: 1.2rem;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.tc-table-wrap {
  overflow-x: auto;
  border: 1px solid #e7e5e4;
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
  border-bottom: 1px solid #f5f5f4;
}

th {
  font-size: 0.75rem;
  font-weight: 600;
  color: #78716c;
  background: #fafaf9;
}

td.is-num {
  font-variant-numeric: tabular-nums;
}
</style>

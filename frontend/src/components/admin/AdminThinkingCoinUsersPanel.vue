<script setup lang="ts">
/**
 * Trial accounts: balance, recharge, paid products, and a ledger dialog.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  type AdminThinkingCoinLedgerEntry,
  type AdminThinkingCoinTrialUser,
  type AdminThinkingCoinTrialUsersPage,
  fetchAdminThinkingCoinLedger,
  fetchAdminThinkingCoinTrialUsers,
} from '@/composables/auth/useThinkingCoins'
import { formatInBeijing } from '@/utils/beijingClock'

const REASONS = new Set([
  'signup_grant',
  'daily_checkin',
  'daily_expire',
  'task_reward',
  'ai_spend',
  'admin_adjust',
  'referral_reward',
  'case_reward',
  'subscription_grant',
  'alipay_purchase',
  'coupon_redeem',
])

const { t } = useLanguage()
const loading = ref(false)
const failed = ref(false)
const pageData = ref<AdminThinkingCoinTrialUsersPage | null>(null)
const keyword = ref('')
const page = ref(1)
const ledgerUser = ref<AdminThinkingCoinTrialUser | null>(null)
const ledgerLoading = ref(false)
const ledgerFailed = ref(false)
const ledger = ref<AdminThinkingCoinLedgerEntry[]>([])
let searchTimer: ReturnType<typeof setTimeout> | null = null

const users = computed(() => pageData.value?.users ?? [])
const pageCount = computed(() => {
  const total = pageData.value?.total ?? 0
  const size = pageData.value?.page_size ?? 50
  return Math.max(1, Math.ceil(total / size))
})

function reasonLabel(reason: string): string {
  if (!REASONS.has(reason)) return reason
  return t(`thinkingCoins.reason.${reason}`)
}

function formatWhen(iso: string | null): string {
  if (!iso) return '—'
  return formatInBeijing(iso) || iso
}

function formatDelta(delta: number): string {
  return delta > 0 ? `+${delta}` : String(delta)
}

async function load(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    pageData.value = await fetchAdminThinkingCoinTrialUsers({
      q: keyword.value.trim(),
      page: page.value,
    })
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

function scheduleSearch(): void {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    if (page.value !== 1) {
      page.value = 1
      return
    }
    void load()
  }, 300)
}

async function openLedger(row: AdminThinkingCoinTrialUser): Promise<void> {
  ledgerUser.value = row
  ledger.value = []
  ledgerFailed.value = false
  ledgerLoading.value = true
  try {
    const payload = await fetchAdminThinkingCoinLedger(row.user_id)
    ledger.value = payload.entries
  } catch {
    ledgerFailed.value = true
  } finally {
    ledgerLoading.value = false
  }
}

function closeLedger(): void {
  ledgerUser.value = null
}

watch(page, () => {
  void load()
})

void load()

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="tc-users">
    <p class="tc-users-lead">
      <I18nText k="thinkingCoins.admin.usersLead" />
    </p>

    <input
      v-model="keyword"
      class="tc-search"
      type="search"
      :placeholder="t('thinkingCoins.admin.userSearch')"
      @input="scheduleSearch"
    />

    <p
      v-if="loading && !pageData"
      class="tc-users-state"
    >
      <I18nText k="thinkingCoins.orders.loading" />
    </p>
    <p
      v-else-if="failed"
      class="tc-users-state is-error"
    >
      <I18nText k="thinkingCoins.admin.loadFailed" />
    </p>
    <p
      v-else-if="users.length === 0"
      class="tc-users-state"
    >
      <I18nText k="thinkingCoins.admin.emptyUsers" />
    </p>
    <div
      v-else
      class="tc-table-wrap"
    >
      <table>
        <thead>
          <tr>
            <th><I18nText k="thinkingCoins.admin.colUser" /></th>
            <th><I18nText k="thinkingCoins.admin.colPhone" /></th>
            <th><I18nText k="thinkingCoins.admin.colOrg" /></th>
            <th><I18nText k="thinkingCoins.admin.colBalance" /></th>
            <th><I18nText k="thinkingCoins.admin.colDaily" /></th>
            <th><I18nText k="thinkingCoins.admin.colLasting" /></th>
            <th><I18nText k="thinkingCoins.admin.colRecharged" /></th>
            <th><I18nText k="thinkingCoins.admin.colRechargeCount" /></th>
            <th><I18nText k="thinkingCoins.admin.colPaidProducts" /></th>
            <th><I18nText k="thinkingCoins.admin.colLedger" /></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in users"
            :key="row.user_id"
          >
            <td>{{ row.name || '—' }}</td>
            <td>{{ row.phone || '—' }}</td>
            <td>{{ row.organization_name || '—' }}</td>
            <td class="is-num">{{ row.balance }}</td>
            <td class="is-num">{{ row.daily_balance }}</td>
            <td class="is-num">{{ row.lasting_balance }}</td>
            <td>
              <I18nText
                :k="
                  row.recharged
                    ? 'thinkingCoins.admin.rechargedYes'
                    : 'thinkingCoins.admin.rechargedNo'
                "
              />
            </td>
            <td class="is-num">{{ row.recharge_count }}</td>
            <td>{{ row.paid_products.join('、') || '—' }}</td>
            <td>
              <button
                type="button"
                class="tc-link"
                @click="openLedger(row)"
              >
                <I18nText k="thinkingCoins.admin.viewLedger" />
              </button>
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

    <div
      v-if="ledgerUser"
      class="tc-mask"
      @click.self="closeLedger"
    >
      <div
        class="tc-ledger"
        role="dialog"
        aria-modal="true"
      >
        <header>
          <h3>{{ ledgerUser.name || ledgerUser.user_id }}</h3>
          <button
            type="button"
            @click="closeLedger"
          >
            <I18nText k="common.close" />
          </button>
        </header>
        <p
          v-if="ledgerLoading"
          class="tc-users-state"
        >
          <I18nText k="thinkingCoins.orders.loading" />
        </p>
        <p
          v-else-if="ledgerFailed"
          class="tc-users-state is-error"
        >
          <I18nText k="thinkingCoins.admin.loadFailed" />
        </p>
        <p
          v-else-if="ledger.length === 0"
          class="tc-users-state"
        >
          <I18nText k="thinkingCoins.admin.ledgerEmpty" />
        </p>
        <div
          v-else
          class="tc-table-wrap"
        >
          <table>
            <thead>
              <tr>
                <th><I18nText k="thinkingCoins.admin.colCreated" /></th>
                <th><I18nText k="thinkingCoins.admin.colDelta" /></th>
                <th><I18nText k="thinkingCoins.admin.colBalance" /></th>
                <th><I18nText k="thinkingCoins.admin.colReason" /></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="entry in ledger"
                :key="entry.id"
              >
                <td>{{ formatWhen(entry.created_at) }}</td>
                <td
                  class="is-num"
                  :class="entry.delta < 0 ? 'is-down' : 'is-up'"
                >
                  {{ formatDelta(entry.delta) }}
                </td>
                <td class="is-num">{{ entry.balance_after }}</td>
                <td>{{ reasonLabel(entry.reason) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.tc-users-lead,
.tc-users-state {
  margin: 0;
  font-size: 0.875rem;
  color: #78716c;
}

.tc-users-state.is-error,
.is-down {
  color: #b45309;
}

.is-up {
  color: #047857;
}

.tc-search {
  width: min(100%, 22rem);
  height: 2.25rem;
  margin-top: 0.85rem;
  padding: 0 0.75rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.65rem;
  background: #fff;
  font-size: 0.875rem;
}

.tc-table-wrap {
  margin-top: 1rem;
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
  white-space: nowrap;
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

.tc-link,
.tc-ledger header button,
.tc-pager button {
  border: 0;
  background: transparent;
  color: #4338ca;
  font-size: 0.8125rem;
  cursor: pointer;
}

.tc-pager {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.85rem;
  color: #57534e;
  font-size: 0.8125rem;
}

.tc-pager button {
  height: 2rem;
  padding: 0 0.75rem;
  border-radius: 999px;
  background: #f5f5f4;
  color: #1c1917;
}

.tc-pager button:disabled {
  opacity: 0.45;
  cursor: default;
}

.tc-mask {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 8vh 1rem 1rem;
  background: rgba(28, 25, 23, 0.35);
}

.tc-ledger {
  width: min(720px, 100%);
  max-height: 76vh;
  overflow: auto;
  padding: 1rem 1.1rem 1.2rem;
  border-radius: 1rem;
  background: #fff;
  box-shadow: 0 16px 40px rgba(28, 25, 23, 0.16);
}

.tc-ledger header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.tc-ledger h3 {
  margin: 0;
  font-size: 1rem;
}

.tc-ledger header button {
  color: #57534e;
}
</style>

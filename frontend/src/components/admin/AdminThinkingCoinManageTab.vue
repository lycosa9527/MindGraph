<script setup lang="ts">
/**
 * 思维币管理 — overview (dashboard/users), orders, coupons, and config.
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AdminThinkingCoinConfigCards from '@/components/admin/AdminThinkingCoinConfigCards.vue'
import AdminThinkingCoinCouponsPanel from '@/components/admin/AdminThinkingCoinCouponsPanel.vue'
import AdminThinkingCoinDashboard from '@/components/admin/AdminThinkingCoinDashboard.vue'
import AdminThinkingCoinOrdersPanel from '@/components/admin/AdminThinkingCoinOrdersPanel.vue'
import AdminThinkingCoinUsersPanel from '@/components/admin/AdminThinkingCoinUsersPanel.vue'
import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  THINKING_COIN_OVERVIEW_OPTIONS,
  type ThinkingCoinAdminSubtab,
  type ThinkingCoinOverviewView,
  isThinkingCoinOverviewView,
  resolveThinkingCoinAdminSubtab,
} from '@/composables/admin/adminThinkingCoinNav'

const route = useRoute()
const router = useRouter()
const { t } = useLanguage()

const subtab = computed((): ThinkingCoinAdminSubtab => {
  const raw = route.query.subtab
  return resolveThinkingCoinAdminSubtab(typeof raw === 'string' ? raw : null)
})

const overviewView = computed((): ThinkingCoinOverviewView =>
  isThinkingCoinOverviewView(subtab.value) ? subtab.value : 'dashboard'
)

const overviewOptions = computed(() =>
  THINKING_COIN_OVERVIEW_OPTIONS.map((item) => ({
    value: item.value,
    labelKey: item.labelKey,
  }))
)

function setOverviewView(view: ThinkingCoinOverviewView): void {
  void router.replace({
    query: {
      ...route.query,
      tab: 'thinking_coins',
      subtab: view,
    },
  })
}
</script>

<template>
  <section
    v-if="isThinkingCoinOverviewView(subtab)"
    class="tc-overview space-y-6"
  >
    <div>
      <h2 class="mb-1 text-base font-semibold text-[#1e3358]">
        <I18nText k="thinkingCoins.admin.navDashboard" />
      </h2>
      <p class="text-sm text-[#7a8ca6]">
        <I18nText k="thinkingCoins.admin.overviewLead" />
      </p>
    </div>

    <AdminSwissSegmented
      :model-value="overviewView"
      :options="overviewOptions"
      :aria-label="t('thinkingCoins.admin.overviewSegmentAria')"
      fit
      @update:model-value="setOverviewView"
    />

    <AdminThinkingCoinDashboard v-if="overviewView === 'dashboard'" />
    <AdminThinkingCoinUsersPanel v-else />
  </section>
  <AdminThinkingCoinCouponsPanel v-else-if="subtab === 'coupons'" />
  <AdminThinkingCoinConfigCards v-else-if="subtab === 'config'" />
  <section
    v-else
    class="tc-admin tc-admin--wide"
  >
    <header class="tc-admin-head">
      <h2>
        <I18nText k="thinkingCoins.admin.navOrders" />
      </h2>
      <p><I18nText k="thinkingCoins.admin.ordersLead" /></p>
    </header>

    <AdminThinkingCoinOrdersPanel />
  </section>
</template>

<style scoped>
.tc-admin--wide {
  max-width: none;
}

.tc-admin-head h2 {
  margin: 0;
  font-size: 1.125rem;
  font-weight: 600;
  color: #1e3358;
}

.tc-admin-head p {
  margin: 0.35rem 0 0;
  max-width: 40rem;
  font-size: 0.875rem;
  line-height: 1.5;
  color: #7a8ca6;
}
</style>

<script setup lang="ts">
/**
 * Thinking-coins upgrade landing content: wallet, earn tasks, ledger, subscription plans.
 */
import { computed, nextTick, onMounted, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Check, ChevronDown, Gift } from '@lucide/vue'

import thinkingCoinIcon from '@/assets/thinking-coin-icon.png'
import ThinkingCoinsCouponRedeemModal from '@/components/auth/ThinkingCoinsCouponRedeemModal.vue'
import ThinkingCoinsOrdersModal from '@/components/auth/ThinkingCoinsOrdersModal.vue'
import ThinkingCoinsSubscriptionSection from '@/components/auth/ThinkingCoinsSubscriptionSection.vue'
import { useLanguage } from '@/composables'
import {
  buildUpgradePageTaskCards,
  taskIcon,
  taskIsActionable,
  taskTheme,
} from '@/composables/auth/thinkingCoinsUpgradeUi'
import { formatThinkingCoinBalance, useThinkingCoins } from '@/composables/auth/useThinkingCoins'
import { eventBus } from '@/composables/core/useEventBus'
import { useAuthStore } from '@/stores'
import type { ThinkingCoinEarnTask } from '@/types/thinkingCoins'

const { t } = useLanguage()
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const {
  wallet,
  ledger,
  loading,
  fetchWallet,
  fetchLedger,
  taskTitle,
  ledgerItemLabel,
  handleTaskClick,
} = useThinkingCoins()

const tasksOpen = ref(false)
const ledgerOpen = ref(false)
const ledgerPage = ref(1)
const ledgerLoading = ref(false)
const ordersOpen = ref(false)
const couponOpen = ref(false)
const subscriptionSectionRef = ref<InstanceType<typeof ThinkingCoinsSubscriptionSection> | null>(
  null
)
const LEDGER_PAGE_SIZE = 10

const balanceText = computed(() =>
  formatThinkingCoinBalance(wallet.value?.balance ?? authStore.user?.thinkingCoins?.balance ?? 0)
)
const isWalletEligible = computed(
  () => wallet.value?.eligible === true || authStore.user?.thinkingCoins?.eligible === true
)
const earnTasks = computed(() => wallet.value?.earn_tasks ?? [])

const taskCards = computed(() => buildUpgradePageTaskCards(earnTasks.value))

const ledgerHasMore = computed(() => {
  if (!ledger.value) {
    return false
  }
  return ledger.value.items.length < ledger.value.total
})

function taskStatusHint(task: ThinkingCoinEarnTask): string {
  if (task.completed_today && task.handler_key === 'auto_login') {
    return t('thinkingCoins.checkedInToday')
  }
  if (task.completed_today) {
    return t('thinkingCoins.usageDoneToday')
  }
  if (task.coming_soon || task.slug === 'publish_case') {
    return t('thinkingCoins.comingSoon')
  }
  return task.status_hint ?? ''
}

async function loadWallet() {
  await fetchWallet()
}

async function loadLedgerPage(page: number, append: boolean): Promise<boolean> {
  return (await fetchLedger(page, LEDGER_PAGE_SIZE, append)) !== null
}

async function toggleLedger() {
  ledgerOpen.value = !ledgerOpen.value
  if (!ledgerOpen.value) {
    return
  }
  ledgerPage.value = 1
  ledgerLoading.value = true
  try {
    await loadLedgerPage(1, false)
  } finally {
    ledgerLoading.value = false
  }
}

async function loadMoreLedger() {
  if (ledgerLoading.value || !ledgerHasMore.value) {
    return
  }
  ledgerLoading.value = true
  try {
    const nextPage = ledgerPage.value + 1
    if (await loadLedgerPage(nextPage, true)) {
      ledgerPage.value = nextPage
    }
  } finally {
    ledgerLoading.value = false
  }
}

async function focusSchoolSubscription(): Promise<void> {
  await nextTick()
  await subscriptionSectionRef.value?.focusSchoolTab()
}

function clearSchoolTabQuery(): void {
  if (route.query.tab !== 'school') {
    return
  }
  const nextQuery = { ...route.query }
  delete nextQuery.tab
  void router.replace({ query: nextQuery })
}

async function handleSchoolFocusRequest(): Promise<void> {
  await focusSchoolSubscription()
  clearSchoolTabQuery()
}

watch(
  () => route.query.tab,
  (tab) => {
    if (tab === 'school' && route.path === '/thinking-coins/upgrade') {
      void handleSchoolFocusRequest()
    }
  },
  { immediate: true }
)

const offFocusSchool = eventBus.on('thinking_coins:focus_school', () => {
  if (route.path === '/thinking-coins/upgrade') {
    void focusSchoolSubscription()
  }
})

onScopeDispose(offFocusSchool)

onMounted(() => {
  void loadWallet()
})
</script>

<template>
  <div class="tc-upgrade-panel mx-auto w-full max-w-6xl px-4 pb-8 pt-3 sm:px-6 sm:pb-10 sm:pt-4">
    <section class="tc-upgrade-card">
      <div
        v-if="loading && !wallet"
        class="py-10 text-center text-sm text-stone-500"
      >
        …
      </div>

      <template v-else-if="isWalletEligible">
        <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div class="flex min-w-0 flex-1 items-center gap-2">
            <img
              class="tc-coin"
              :src="thinkingCoinIcon"
              alt=""
              aria-hidden="true"
            />
            <div class="flex min-w-0 items-baseline gap-2">
              <span class="tc-balance">{{ balanceText }}</span>
              <span class="tc-balance-label">
                <I18nText k="thinkingCoins.balanceRemaining" />
              </span>
            </div>
          </div>
          <div class="flex shrink-0 items-center gap-2">
            <button
              type="button"
              class="tc-action-pill"
              @click="ordersOpen = true"
            >
              <I18nText k="thinkingCoins.orders.entry" />
            </button>
            <button
              type="button"
              class="tc-action-pill"
              @click="couponOpen = true"
            >
              <I18nText k="thinkingCoins.coupon.entry" />
            </button>
          </div>
        </div>

        <button
          type="button"
          class="tc-fold mt-6"
          :aria-expanded="tasksOpen"
          @click="tasksOpen = !tasksOpen"
        >
          <span class="tc-fold-label">
            <ChevronDown
              class="h-4 w-4 shrink-0 text-stone-400 transition-transform"
              :class="tasksOpen ? 'rotate-180' : ''"
            />
            <I18nText k="thinkingCoins.earnSection" />
          </span>
          <span
            v-if="!tasksOpen"
            class="tc-fold-hint"
          >
            <I18nText k="thinkingCoins.tasksExpandHint" />
          </span>
        </button>

        <div
          v-if="tasksOpen && taskCards.length"
          class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
        >
          <template
            v-for="card in taskCards"
            :key="card.key"
          >
            <button
              v-if="card.kind === 'task'"
              type="button"
              class="tc-task-card flex items-center gap-3 rounded-2xl border p-4 text-left transition hover:-translate-y-px hover:shadow-md"
              :class="[
                taskTheme(card.themeIndex).card,
                taskIsActionable(card.task) ? 'cursor-pointer' : 'cursor-default',
              ]"
              @click="taskIsActionable(card.task) && handleTaskClick(card.task)"
            >
              <div
                class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl"
                :class="taskTheme(card.themeIndex).iconWrap"
              >
                <component
                  :is="taskIcon(card.task.slug)"
                  class="h-5 w-5"
                />
              </div>
              <div class="min-w-0 flex-1">
                <div class="text-xs font-medium text-stone-500">
                  {{ taskTitle(card.task) }}
                </div>
                <div
                  class="mt-0.5 text-sm font-bold tabular-nums"
                  :class="taskTheme(card.themeIndex).reward"
                >
                  +{{ card.task.reward_amount }}
                  <I18nText k="thinkingCoins.balanceUnit" />
                </div>
                <div
                  v-if="taskStatusHint(card.task)"
                  class="mt-0.5 text-xs text-stone-500"
                >
                  {{ taskStatusHint(card.task) }}
                </div>
              </div>
              <Check
                v-if="card.task.completed_today"
                class="h-4 w-4 shrink-0 text-emerald-600"
              />
            </button>

            <div
              v-else
              class="tc-task-card flex items-center gap-3 rounded-2xl border p-4 transition hover:-translate-y-px hover:shadow-md"
              :class="taskTheme(card.themeIndex).card"
            >
              <div
                class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl"
                :class="taskTheme(card.themeIndex).iconWrap"
              >
                <Gift class="h-5 w-5" />
              </div>
              <div class="min-w-0 flex-1">
                <div class="text-xs font-medium text-stone-500">
                  <I18nText :k="card.titleKey" />
                </div>
                <div
                  class="mt-0.5 text-sm font-bold tabular-nums"
                  :class="taskTheme(card.themeIndex).reward"
                >
                  +{{ card.rewardAmount }}
                  <I18nText k="thinkingCoins.balanceUnit" />
                </div>
              </div>
            </div>
          </template>
        </div>

        <button
          type="button"
          class="tc-fold mt-3"
          :aria-expanded="ledgerOpen"
          @click="toggleLedger"
        >
          <span class="tc-fold-label">
            <ChevronDown
              class="h-4 w-4 shrink-0 text-stone-400 transition-transform"
              :class="ledgerOpen ? 'rotate-180' : ''"
            />
            <I18nText k="thinkingCoins.spendSection" />
          </span>
          <span
            v-if="!ledgerOpen"
            class="tc-fold-hint"
          >
            <I18nText k="thinkingCoins.ledgerExpandHint" />
          </span>
        </button>

        <div
          v-if="ledgerOpen"
          class="mt-2 overflow-hidden rounded-xl border border-stone-200 bg-white"
        >
          <div
            v-if="!ledger?.items.length"
            class="py-10 text-center text-sm text-stone-400"
          >
            <I18nText k="thinkingCoins.ledgerEmpty" />
          </div>
          <ul
            v-else
            class="divide-y divide-stone-100"
          >
            <li
              v-for="item in ledger.items"
              :key="item.id"
              class="flex items-center justify-between gap-3 px-4 py-3 text-sm"
            >
              <span class="truncate text-stone-600">{{ ledgerItemLabel(item) }}</span>
              <span
                class="shrink-0 font-semibold tabular-nums"
                :class="item.delta >= 0 ? 'text-emerald-600' : 'text-stone-800'"
              >
                {{ item.delta >= 0 ? '+' : '' }}{{ item.delta }}
              </span>
            </li>
          </ul>
          <div
            v-if="ledgerHasMore"
            class="flex justify-center border-t border-stone-100 px-4 py-3"
          >
            <button
              type="button"
              class="tc-ledger-more"
              :disabled="ledgerLoading"
              @click="loadMoreLedger"
            >
              <I18nText
                v-if="ledgerLoading"
                k="thinkingCoins.ledgerLoading"
              />
              <I18nText
                v-else
                k="thinkingCoins.ledgerLoadMore"
              />
            </button>
          </div>
        </div>
      </template>
    </section>

    <ThinkingCoinsSubscriptionSection
      v-if="isWalletEligible"
      ref="subscriptionSectionRef"
      class="mt-5"
      @credited="loadWallet"
    />

    <ThinkingCoinsOrdersModal v-model="ordersOpen" />
    <ThinkingCoinsCouponRedeemModal
      v-model="couponOpen"
      @credited="loadWallet"
    />
  </div>
</template>

<style scoped>
.tc-upgrade-card {
  border-radius: 1.5rem;
  background: #ffffff;
  padding: 1.5rem 1.5rem 1.25rem;
  box-shadow:
    0 1px 2px rgba(28, 25, 23, 0.04),
    0 12px 32px rgba(88, 28, 80, 0.06);
}

.tc-coin {
  height: 5.25rem;
  width: 5.25rem;
  flex-shrink: 0;
  object-fit: contain;
  animation: tc-coin-float 2.8s ease-in-out infinite;
}

@keyframes tc-coin-float {
  0%,
  100% {
    transform: translateY(0);
  }

  50% {
    transform: translateY(-0.4rem);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tc-coin {
    animation: none;
  }
}

.tc-balance {
  font-size: 2.75rem;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.03em;
  color: #1c1917;
  font-variant-numeric: tabular-nums;
}

.tc-balance-label {
  font-size: 0.875rem;
  color: #a8a29e;
}

.tc-action-pill {
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  padding: 0.4rem 0.85rem;
  color: #44403c;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background 0.15s ease,
    color 0.15s ease;
}

.tc-action-pill:hover {
  border-color: #d6d3d1;
  background: #fafaf9;
  color: #1c1917;
}

.tc-fold {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  border: none;
  border-radius: 0.875rem;
  background: #f6f5f7;
  padding: 0.8rem 1rem;
  text-align: left;
  cursor: pointer;
  font: inherit;
  color: inherit;
}

.tc-fold:hover {
  background: #f1eff2;
}

.tc-fold:focus-visible {
  outline: 2px solid #d6d3d1;
  outline-offset: 2px;
}

.tc-fold-label {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.875rem;
  font-weight: 500;
  color: #44403c;
}

.tc-fold-hint {
  flex-shrink: 0;
  font-size: 0.75rem;
  color: #a8a29e;
}

.tc-ledger-more {
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fafaf9;
  padding: 0.4rem 1.15rem;
  font-size: 0.75rem;
  font-weight: 600;
  line-height: 1.2;
  color: #57534e;
  cursor: pointer;
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.tc-ledger-more:hover:not(:disabled) {
  border-color: #d6d3d1;
  background: #fff;
  color: #1c1917;
}

.tc-ledger-more:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

@media (min-width: 640px) {
  .tc-upgrade-card {
    padding: 1.75rem 1.75rem 1.5rem;
  }
}
</style>

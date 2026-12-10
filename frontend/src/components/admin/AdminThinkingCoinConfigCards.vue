<script setup lang="ts">
/**
 * Thinking-coin configuration cards: plans, tasks, spend order, and publish.
 */
import { computed, onMounted, ref } from 'vue'

import { Plus, Settings2, Trash2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  THINKING_COIN_PACK_COINS,
  THINKING_COIN_PACK_YUAN,
} from '@/composables/auth/thinkingCoinTopup'
import {
  type CreateAdminThinkingCoinTaskBody,
  createAdminThinkingCoinTask,
  deleteAdminThinkingCoinTask,
  fetchAdminThinkingCoinSettings,
  fetchAdminThinkingCoinTasks,
  updateAdminThinkingCoinSettings,
  updateAdminThinkingCoinTask,
} from '@/composables/auth/useThinkingCoins'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import type { AdminThinkingCoinTask, ThinkingCoinSettings } from '@/types/thinkingCoins'

interface PlanDraft {
  key: string
  name: string
  note: string
  price: number
  coins: number
  listed: boolean
}

const PLAN_KEY_RE = /^[a-z][a-z0-9_]{0,31}$/
const PLAN_LIMIT = 16

interface CatalogDraft {
  plans: PlanDraft[]
  spend: string[]
  grace_days: number
  low_balance: number
  refund_self: boolean
}

const SPEND_META: Record<string, { titleKey: string; noteKey: string }> = {
  daily: {
    titleKey: 'thinkingCoins.admin.spendDaily',
    noteKey: 'thinkingCoins.admin.spendDailyNote',
  },
  month: {
    titleKey: 'thinkingCoins.admin.spendMonth',
    noteKey: 'thinkingCoins.admin.spendMonthNote',
  },
  balance: {
    titleKey: 'thinkingCoins.admin.spendBalance',
    noteKey: 'thinkingCoins.admin.spendBalanceNote',
  },
}

const PHASE1_HANDLERS = [
  'auto_login',
  'usage_daily',
  'client_event',
  'navigate',
  'custom_cta',
] as const

const { t } = useLanguage()
const notify = useNotifications()

const loading = ref(true)
const publishing = ref(false)
const showCreateDialog = ref(false)
const tasks = ref<AdminThinkingCoinTask[]>([])
const settings = ref<ThinkingCoinSettings | null>(null)
const plans = ref<PlanDraft[]>(defaultPlans(0))
const spend = ref<string[]>(['daily', 'month', 'balance'])
const graceDays = ref(3)
const lowBalance = ref(100)
const refundSelf = ref(false)
const baseline = ref('')

const createForm = ref<CreateAdminThinkingCoinTaskBody>(emptyCreateForm())

const TASK_ORDER = [
  'daily_mindmate',
  'daily_diagram_ai',
  'daily_checkin',
  'daily_workshop_join',
  'daily_mindmate_share',
  'daily_diagram_export',
  'daily_learning_sheet',
  'daily_drag_practice',
  'referral_register',
  'publish_case',
]

const visibleTasks = computed(() => {
  const rank = new Map(TASK_ORDER.map((slug, index) => [slug, index]))
  return tasks.value
    .filter((task) => rank.has(task.slug) || !task.is_system)
    .slice()
    .sort((left, right) => (rank.get(left.slug) ?? 100) - (rank.get(right.slug) ?? 100))
})

const dirty = computed(() => baseline.value !== '' && fingerprint() !== baseline.value)

const handlerOptions = computed(() =>
  PHASE1_HANDLERS.map((key) => ({ value: key, label: handlerLabel(key) }))
)

function defaultPlans(signupGrant: number): PlanDraft[] {
  return [
    {
      key: 'trial',
      name: t('thinkingCoins.plan.trialName'),
      note: t('thinkingCoins.admin.planTrialNote'),
      price: 0,
      coins: signupGrant,
      listed: true,
    },
    {
      key: 'pack',
      name: t('thinkingCoins.plan.packName'),
      note: t('thinkingCoins.admin.planPackNote'),
      price: Number(THINKING_COIN_PACK_YUAN),
      coins: THINKING_COIN_PACK_COINS,
      listed: true,
    },
    {
      key: 'pro',
      name: t('thinkingCoins.tier.sub'),
      note: t('thinkingCoins.plan.badge.monthlyCoins'),
      price: 49,
      coins: 800,
      listed: false,
    },
    {
      key: 'annual',
      name: t('thinkingCoins.tier.annual'),
      note: t('thinkingCoins.plan.badge.annualCoins'),
      price: 398,
      coins: 900,
      listed: false,
    },
  ]
}

function restorePlans(rows: unknown, signupGrant: number): PlanDraft[] | null {
  if (!Array.isArray(rows) || rows.length === 0) return null
  const defaults = new Map(defaultPlans(signupGrant).map((row) => [row.key, row]))
  const parsed: PlanDraft[] = []
  const seen = new Set<string>()
  for (const item of rows) {
    if (!item || typeof item !== 'object') continue
    const row = item as Record<string, unknown>
    if (typeof row.key !== 'string' || !PLAN_KEY_RE.test(row.key) || seen.has(row.key)) continue
    const base = defaults.get(row.key)
    const name = typeof row.name === 'string' && row.name.trim() ? row.name.trim() : base?.name
    if (!name) continue
    const note = typeof row.note === 'string' ? row.note.trim() : (base?.note ?? '')
    const price =
      typeof row.price === 'number' && Number.isFinite(row.price) ? row.price : (base?.price ?? 0)
    const coins =
      typeof row.coins === 'number' && Number.isFinite(row.coins)
        ? Math.floor(row.coins)
        : (base?.coins ?? 0)
    const listed =
      row.key === 'trial'
        ? true
        : typeof row.listed === 'boolean'
          ? row.listed
          : (base?.listed ?? false)
    seen.add(row.key)
    parsed.push({
      key: row.key,
      name,
      note,
      price: row.key === 'trial' ? 0 : Math.max(0, price),
      coins: Math.max(0, coins),
      listed,
    })
  }
  if (!parsed.some((row) => row.key === 'trial')) return null
  return parsed
}

function plansReady(): boolean {
  if (plans.value.length === 0 || plans.value.length > PLAN_LIMIT) return false
  if (!plans.value.some((row) => row.key === 'trial')) return false
  const seen = new Set<string>()
  for (const row of plans.value) {
    if (!PLAN_KEY_RE.test(row.key) || seen.has(row.key)) return false
    seen.add(row.key)
    const name = row.name.trim()
    if (!name || name.length > 40 || row.note.trim().length > 80) return false
    if (!Number.isFinite(row.price) || row.price < 0) return false
    if (!Number.isFinite(row.coins) || row.coins < 0) return false
    if (row.key === 'trial' && row.price !== 0) return false
  }
  return true
}

function addPlan(): void {
  if (plans.value.length >= PLAN_LIMIT) return
  const key = `plan_${Math.random().toString(36).slice(2, 8)}`
  plans.value.push({ key, name: '', note: '', price: 0, coins: 0, listed: false })
}

function removePlan(key: string): void {
  if (key === 'trial') return
  plans.value = plans.value.filter((row) => row.key !== key)
}

function onPlanCoins(plan: PlanDraft): void {
  plan.coins = Math.max(0, Math.floor(Number(plan.coins) || 0))
  if (plan.key === 'trial' && settings.value) {
    settings.value.signup_grant = plan.coins
  }
}

function emptyCreateForm(): CreateAdminThinkingCoinTaskBody {
  return {
    slug: '',
    title: '',
    subtitle: '',
    reward_amount: 10,
    monthly_cap: null,
    handler_key: 'custom_cta',
    action_config: {},
    sort_order: 100,
    is_active: true,
  }
}

function handlerLabel(key: string): string {
  const map: Record<string, string> = {
    auto_login: t('thinkingCoins.admin.handlerAutoLogin'),
    usage_daily: t('thinkingCoins.admin.handlerUsageDaily'),
    client_event: t('thinkingCoins.admin.handlerClientEvent'),
    navigate: t('thinkingCoins.admin.handlerNavigate'),
    custom_cta: t('thinkingCoins.admin.handlerCustomCta'),
    copy_referral_link: t('thinkingCoins.admin.referralLocked'),
  }
  return map[key] ?? key
}

function applyCatalog(raw: string | null | undefined, signupGrant: number): void {
  plans.value = defaultPlans(signupGrant)
  spend.value = ['daily', 'month', 'balance']
  graceDays.value = 3
  lowBalance.value = 100
  refundSelf.value = false
  if (!raw) return
  try {
    const parsed = JSON.parse(raw) as Partial<CatalogDraft>
    const restored = restorePlans(parsed.plans, signupGrant)
    if (restored) plans.value = restored
    if (Array.isArray(parsed.spend) && parsed.spend.every((key) => key in SPEND_META)) {
      spend.value = [...parsed.spend]
    }
    if (typeof parsed.grace_days === 'number') graceDays.value = parsed.grace_days
    if (typeof parsed.low_balance === 'number') lowBalance.value = parsed.low_balance
    if (typeof parsed.refund_self === 'boolean') refundSelf.value = parsed.refund_self
  } catch {
    /* keep defaults */
  }
}

function catalogJson(): string {
  const body: CatalogDraft = {
    plans: plans.value.map((row) => ({
      key: row.key,
      name: row.name.trim(),
      note: row.note.trim(),
      price: row.key === 'trial' ? 0 : row.price,
      coins: Math.max(0, Math.floor(Number(row.coins) || 0)),
      listed: row.key === 'trial' ? true : row.listed,
    })),
    spend: spend.value,
    grace_days: graceDays.value,
    low_balance: lowBalance.value,
    refund_self: refundSelf.value,
  }
  return JSON.stringify(body)
}

function fingerprint(): string {
  return JSON.stringify({
    tasks: tasks.value.map((row) => ({
      id: row.id,
      reward_amount: row.reward_amount,
      monthly_cap: row.monthly_cap,
      is_active: row.is_active,
    })),
    signup_grant: settings.value?.signup_grant,
    daily_earn_cap: settings.value?.daily_earn_cap,
    cost_mindmate_turn: settings.value?.cost_mindmate_turn,
    cost_diagram_gen: settings.value?.cost_diagram_gen,
    cost_canvas_assist: settings.value?.cost_canvas_assist,
    catalog: catalogJson(),
  })
}

function moveSpend(index: number): void {
  if (index <= 0) return
  const next = [...spend.value]
  const current = next[index]
  const previous = next[index - 1]
  if (current === undefined || previous === undefined) return
  next[index - 1] = current
  next[index] = previous
  spend.value = next
}

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [taskRows, settingRows] = await Promise.all([
      fetchAdminThinkingCoinTasks(),
      fetchAdminThinkingCoinSettings(),
    ])
    tasks.value = taskRows
    settings.value = settingRows
    applyCatalog(settingRows.catalog_json, settingRows.signup_grant)
    const trial = plans.value.find((row) => row.key === 'trial')
    if (trial) trial.coins = settingRows.signup_grant
    baseline.value = fingerprint()
  } finally {
    loading.value = false
  }
}

async function publish(): Promise<void> {
  if (!settings.value || publishing.value) return
  if (!plansReady()) {
    notify.errorKey('thinkingCoins.admin.planInvalid')
    return
  }
  publishing.value = true
  try {
    const trial = plans.value.find((row) => row.key === 'trial')
    if (trial) settings.value.signup_grant = Math.max(0, Math.floor(trial.coins))
    settings.value.catalog_json = catalogJson()
    settings.value = await updateAdminThinkingCoinSettings(settings.value)
    await Promise.all(
      tasks.value.map((task) =>
        updateAdminThinkingCoinTask(task.id, {
          reward_amount: task.reward_amount,
          monthly_cap: task.monthly_cap,
          is_active: task.is_active,
        })
      )
    )
    notify.successKey('thinkingCoins.admin.published')
    await loadAll()
  } catch {
    notify.errorKey('common.error')
  } finally {
    publishing.value = false
  }
}

function discard(): void {
  void loadAll()
}

async function confirmDeleteTask(task: AdminThinkingCoinTask): Promise<void> {
  if (task.is_system) return
  try {
    await swissGlassConfirm(t('thinkingCoins.admin.deleteConfirm'), {
      type: 'warning',
      confirmButtonText: t('thinkingCoins.admin.deleteTask'),
    })
  } catch {
    return
  }
  await deleteAdminThinkingCoinTask(task.id)
  await loadAll()
}

async function submitCreateTask(): Promise<void> {
  const body = { ...createForm.value }
  if (body.handler_key === 'usage_daily') {
    body.action_config = { request_type: String(body.action_config?.request_type ?? 'mindmate') }
  } else if (body.handler_key === 'client_event') {
    body.action_config = { event_key: String(body.action_config?.event_key ?? '') }
  } else if (body.handler_key === 'navigate') {
    body.action_config = { route: String(body.action_config?.route ?? '/community') }
  } else {
    body.action_config = null
  }
  await createAdminThinkingCoinTask(body)
  showCreateDialog.value = false
  createForm.value = emptyCreateForm()
  await loadAll()
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="cfg">
    <header class="cfg-head">
      <div>
        <h2><I18nText k="thinkingCoins.admin.navConfig" /></h2>
        <p><I18nText k="thinkingCoins.admin.consoleSubtitle" /></p>
      </div>
      <span class="cfg-live"><I18nText k="thinkingCoins.admin.consoleLive" /></span>
    </header>

    <p
      v-if="loading"
      class="cfg-state"
    >
      <I18nText k="thinkingCoins.orders.loading" />
    </p>

    <div
      v-else-if="settings"
      class="cfg-grid"
    >
      <div class="cfg-col">
        <section class="cfg-card">
          <div class="cfg-card-head">
            <div>
              <h3><I18nText k="thinkingCoins.admin.plansTitle" /></h3>
              <span><I18nText k="thinkingCoins.admin.plansHint" /></span>
            </div>
            <button
              type="button"
              class="cfg-text-btn"
              :disabled="plans.length >= 16"
              @click="addPlan"
            >
              <Plus :size="14" />
              <I18nText k="thinkingCoins.admin.addPlan" />
            </button>
          </div>
          <article
            v-for="plan in plans"
            :key="plan.key"
            class="cfg-plan"
          >
            <div class="cfg-plan-copy">
              <input
                v-model="plan.name"
                type="text"
                maxlength="40"
                :placeholder="t('thinkingCoins.admin.planName')"
              />
              <input
                v-model="plan.note"
                type="text"
                maxlength="80"
                :placeholder="t('thinkingCoins.admin.planNote')"
              />
            </div>
            <label>
              <I18nText k="thinkingCoins.admin.price" />
              <input
                v-model.number="plan.price"
                type="number"
                min="0"
                step="0.1"
                :disabled="plan.key === 'trial'"
              />
            </label>
            <label>
              <I18nText k="thinkingCoins.admin.coinsUnit" />
              <input
                v-model.number="plan.coins"
                type="number"
                min="0"
                @change="onPlanCoins(plan)"
              />
            </label>
            <span
              v-if="plan.key === 'trial'"
              class="cfg-shelf"
            >
              <I18nText k="thinkingCoins.plan.currentPlan" />
            </span>
            <button
              v-else
              type="button"
              class="cfg-shelf"
              :class="{ 'is-off': !plan.listed }"
              @click="plan.listed = !plan.listed"
            >
              <I18nText
                :k="plan.listed ? 'thinkingCoins.admin.listed' : 'thinkingCoins.admin.unlisted'"
              />
            </button>
            <button
              v-if="plan.key !== 'trial'"
              type="button"
              class="cfg-move"
              @click="removePlan(plan.key)"
            >
              <Trash2 :size="14" />
            </button>
          </article>
        </section>

        <section class="cfg-card">
          <div class="cfg-card-head">
            <div>
              <h3><I18nText k="thinkingCoins.admin.tasksTitle" /></h3>
              <span><I18nText k="thinkingCoins.admin.tasksLead" /></span>
            </div>
            <button
              type="button"
              class="cfg-text-btn"
              @click="showCreateDialog = true"
            >
              <Plus :size="14" />
              <I18nText k="thinkingCoins.admin.addTask" />
            </button>
          </div>
          <article
            v-for="task in visibleTasks"
            :key="task.id"
            class="cfg-task"
          >
            <div>
              <strong>{{ task.title }}</strong>
              <small>{{ handlerLabel(task.handler_key) }}</small>
            </div>
            <label>
              <I18nText k="thinkingCoins.admin.reward" />
              <input
                v-model.number="task.reward_amount"
                type="number"
                min="0"
              />
            </label>
            <label>
              <I18nText k="thinkingCoins.admin.monthlyCap" />
              <input
                v-model.number="task.monthly_cap"
                type="number"
                min="0"
              />
            </label>
            <button
              type="button"
              class="cfg-switch"
              :class="{ 'is-on': task.is_active }"
              @click="task.is_active = !task.is_active"
            />
            <button
              v-if="!task.is_system"
              type="button"
              class="cfg-move"
              @click="confirmDeleteTask(task)"
            >
              <Trash2 :size="14" />
            </button>
          </article>
        </section>
      </div>

      <div class="cfg-col">
        <section class="cfg-card">
          <div class="cfg-card-head">
            <h3><I18nText k="thinkingCoins.admin.spendTitle" /></h3>
            <span><I18nText k="thinkingCoins.admin.spendLead" /></span>
          </div>
          <article
            v-for="(key, index) in spend"
            :key="key"
            class="cfg-spend"
          >
            <span class="cfg-index">{{ index + 1 }}</span>
            <div>
              <strong><I18nText :k="SPEND_META[key]?.titleKey ?? key" /></strong>
              <small><I18nText :k="SPEND_META[key]?.noteKey ?? key" /></small>
            </div>
            <button
              type="button"
              class="cfg-move"
              :disabled="index === 0"
              @click="moveSpend(index)"
            >
              <I18nText k="thinkingCoins.admin.moveUp" />
            </button>
          </article>
        </section>

        <section class="cfg-card">
          <div class="cfg-card-head">
            <h3><I18nText k="thinkingCoins.admin.rulesTitle" /></h3>
            <span><I18nText k="thinkingCoins.admin.rulesNote" /></span>
          </div>
          <label class="cfg-rule">
            <span>
              <strong><I18nText k="thinkingCoins.admin.grace" /></strong>
              <small><I18nText k="thinkingCoins.admin.graceHint" /></small>
            </span>
            <span class="cfg-unit">
              <input
                v-model.number="graceDays"
                type="number"
                min="0"
              />
              <I18nText k="thinkingCoins.admin.dayUnit" />
            </span>
          </label>
          <label class="cfg-rule">
            <span>
              <strong><I18nText k="thinkingCoins.admin.lowBalance" /></strong>
              <small><I18nText k="thinkingCoins.admin.lowBalanceHint" /></small>
            </span>
            <span class="cfg-unit">
              <input
                v-model.number="lowBalance"
                type="number"
                min="0"
              />
              <I18nText k="thinkingCoins.admin.coinUnit" />
            </span>
          </label>
          <label class="cfg-rule">
            <span>
              <strong><I18nText k="thinkingCoins.admin.dailyEarnCap" /></strong>
              <small><I18nText k="thinkingCoins.admin.dailyEarnCapHint" /></small>
            </span>
            <span class="cfg-unit">
              <input
                v-model.number="settings.daily_earn_cap"
                type="number"
                min="0"
              />
              <I18nText k="thinkingCoins.admin.coinUnit" />
            </span>
          </label>
          <label class="cfg-rule">
            <span>
              <strong><I18nText k="thinkingCoins.admin.costMindmate" /></strong>
            </span>
            <input
              v-model.number="settings.cost_mindmate_turn"
              type="number"
              min="0"
            />
          </label>
          <label class="cfg-rule">
            <span
              ><strong><I18nText k="thinkingCoins.admin.costDiagram" /></strong
            ></span>
            <input
              v-model.number="settings.cost_diagram_gen"
              type="number"
              min="0"
            />
          </label>
          <label class="cfg-rule">
            <span
              ><strong><I18nText k="thinkingCoins.admin.costCanvas" /></strong
            ></span>
            <input
              v-model.number="settings.cost_canvas_assist"
              type="number"
              min="0"
            />
          </label>
          <label class="cfg-rule">
            <span>
              <strong><I18nText k="thinkingCoins.admin.refund" /></strong>
              <small><I18nText k="thinkingCoins.admin.refundHint" /></small>
            </span>
            <button
              type="button"
              class="cfg-switch"
              disabled
            />
          </label>
        </section>

        <section class="cfg-card">
          <div class="cfg-card-head">
            <h3><I18nText k="thinkingCoins.admin.pendingTitle" /></h3>
            <span v-if="!dirty"><I18nText k="thinkingCoins.admin.matchLive" /></span>
          </div>
          <p
            class="cfg-banner"
            :class="{ 'is-dirty': dirty }"
          >
            <I18nText
              :k="dirty ? 'thinkingCoins.admin.draftDirty' : 'thinkingCoins.admin.draftClean'"
            />
          </p>
          <div class="cfg-actions">
            <button
              type="button"
              class="cfg-publish"
              :disabled="!dirty || publishing"
              @click="publish"
            >
              <I18nText k="thinkingCoins.admin.publish" />
            </button>
            <button
              type="button"
              class="cfg-discard"
              :disabled="!dirty || publishing"
              @click="discard"
            >
              <I18nText k="thinkingCoins.admin.discard" />
            </button>
          </div>
        </section>

        <section class="cfg-card">
          <h3><I18nText k="thinkingCoins.admin.historyTitle" /></h3>
          <p class="cfg-empty"><I18nText k="thinkingCoins.admin.historyEmpty" /></p>
        </section>
      </div>
    </div>

    <SwissGlassDialog
      v-model="showCreateDialog"
      :ribbon="t('swissGlass.hero.adminInline.ribbon')"
      ribbon-key="swissGlass.hero.adminInline.ribbon"
      :title="t('swissGlass.hero.adminInline.title')"
      title-key="swissGlass.hero.adminInline.title"
      :line1="t('swissGlass.hero.adminInline.line1')"
      line1-key="swissGlass.hero.adminInline.line1"
      :line2="t('thinkingCoins.admin.createTaskTitle')"
      line2-key="thinkingCoins.admin.createTaskTitle"
      :icon="Settings2"
      width="480px"
      @close="createForm = emptyCreateForm()"
    >
      <div class="space-y-3 text-sm">
        <label class="block">
          <I18nText k="thinkingCoins.admin.slug" />
          <input
            v-model="createForm.slug"
            type="text"
            class="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 font-mono text-sm"
          />
        </label>
        <label class="block">
          <I18nText k="thinkingCoins.admin.tasksTitle" />
          <input
            v-model="createForm.title"
            type="text"
            class="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2"
          />
        </label>
        <label class="block">
          <I18nText k="thinkingCoins.admin.reward" />
          <input
            v-model.number="createForm.reward_amount"
            type="number"
            min="0"
            class="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2"
          />
        </label>
        <label class="block">
          <I18nText k="thinkingCoins.admin.handler" />
          <select
            v-model="createForm.handler_key"
            class="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 bg-white"
          >
            <option
              v-for="opt in handlerOptions"
              :key="opt.value"
              :value="opt.value"
            >
              {{ opt.label }}
            </option>
          </select>
        </label>
      </div>
      <template #footer>
        <div class="swiss-glass-footer">
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            @click="showCreateDialog = false"
          >
            <I18nText k="common.cancel" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
            @click="submitCreateTask"
          >
            <I18nText k="thinkingCoins.admin.save" />
          </button>
        </div>
      </template>
    </SwissGlassDialog>
  </div>
</template>

<style scoped>
.cfg {
  color: #1c1917;
}

.cfg-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1rem;
}

.cfg-head h2 {
  margin: 0;
  font-size: 1.35rem;
  font-weight: 700;
}

.cfg-head p,
.cfg-card-head span,
.cfg-empty,
.cfg-state {
  margin: 0.2rem 0 0;
  color: #78716c;
  font-size: 0.8125rem;
}

.cfg-live {
  padding: 0.3rem 0.7rem;
  border-radius: 999px;
  background: #ecfdf3;
  color: #047857;
  font-size: 0.75rem;
}

.cfg-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(18rem, 0.8fr);
  gap: 1rem;
  align-items: start;
}

.cfg-col {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.cfg-card {
  padding: 1rem 1.05rem;
  border: 1px solid #ece7f4;
  border-radius: 1.1rem;
  background: #fff;
  box-shadow: 0 8px 24px rgba(88, 80, 120, 0.04);
}

.cfg-card h3 {
  margin: 0;
  font-size: 0.95rem;
}

.cfg-card-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  margin-bottom: 0.75rem;
}

.cfg-plan,
.cfg-task,
.cfg-spend,
.cfg-rule {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.65rem;
  padding: 0.75rem 0.8rem;
  border: 1px solid #efeaf6;
  border-radius: 0.85rem;
}

.cfg-plan {
  flex-wrap: wrap;
}

.cfg-plan > .cfg-plan-copy {
  flex: 1 1 14rem;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  min-width: 0;
}

.cfg-plan input[type='text'] {
  width: 100%;
  height: 2rem;
  padding: 0 0.45rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.55rem;
  background: #fff;
  font-size: 0.8125rem;
}

.cfg-plan > div,
.cfg-task > div,
.cfg-spend > div,
.cfg-rule > span:first-child {
  flex: 1;
  min-width: 0;
}

.cfg-plan strong,
.cfg-task strong,
.cfg-spend strong,
.cfg-rule strong {
  display: block;
  font-size: 0.875rem;
}

.cfg-plan small,
.cfg-task small,
.cfg-spend small,
.cfg-rule small {
  display: block;
  margin-top: 0.15rem;
  color: #a8a29e;
  font-size: 0.75rem;
}

.cfg-plan label,
.cfg-task label {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  color: #78716c;
  font-size: 0.75rem;
}

.cfg input[type='number'] {
  width: 4.5rem;
  height: 2rem;
  padding: 0 0.45rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.55rem;
  background: #fff;
  font-size: 0.875rem;
}

.cfg-shelf {
  border: 0;
  border-radius: 999px;
  background: #ecfdf3;
  color: #047857;
  font-size: 0.75rem;
  padding: 0.25rem 0.55rem;
  white-space: nowrap;
}

.cfg-shelf.is-off {
  background: #f5f5f4;
  color: #78716c;
}

button.cfg-shelf {
  cursor: pointer;
  font: inherit;
}

.cfg-switch {
  width: 2.4rem;
  height: 1.35rem;
  border: 0;
  border-radius: 999px;
  background: #e7e5e4;
  position: relative;
  cursor: pointer;
}

.cfg-switch::after {
  content: '';
  position: absolute;
  top: 0.15rem;
  left: 0.15rem;
  width: 1.05rem;
  height: 1.05rem;
  border-radius: 999px;
  background: #fff;
}

.cfg-switch.is-on {
  background: #7c6cf2;
}

.cfg-switch.is-on::after {
  left: 1.15rem;
}

.cfg-index {
  display: grid;
  place-items: center;
  width: 1.5rem;
  height: 1.5rem;
  border-radius: 999px;
  background: #efeaff;
  color: #6d5efc;
  font-size: 0.75rem;
  font-weight: 700;
}

.cfg-move,
.cfg-text-btn,
.cfg-discard {
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  color: #57534e;
  font-size: 0.75rem;
  padding: 0.3rem 0.65rem;
  cursor: pointer;
}

.cfg-text-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}

.cfg-move:disabled,
.cfg-publish:disabled,
.cfg-discard:disabled {
  opacity: 0.45;
  cursor: default;
}

.cfg-banner {
  margin: 0.75rem 0;
  padding: 0.7rem 0.8rem;
  border-radius: 0.75rem;
  background: #ecfdf3;
  color: #047857;
  font-size: 0.8125rem;
}

.cfg-banner.is-dirty {
  background: #fff7ed;
  color: #c2410c;
}

.cfg-actions {
  display: flex;
  gap: 0.5rem;
}

.cfg-publish {
  border: 0;
  border-radius: 999px;
  background: #6d5efc;
  color: #fff;
  font-size: 0.8125rem;
  padding: 0.45rem 0.9rem;
  cursor: pointer;
}

.cfg-empty {
  margin-top: 0.75rem;
}

@media (max-width: 960px) {
  .cfg-grid {
    grid-template-columns: 1fr;
  }
}
</style>

/**
 * Admin thinking-coin config: published plans, earn tasks, and prices.
 */
import { computed, onMounted, ref } from 'vue'

import { eventBus, useLanguage, useNotifications } from '@/composables'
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

export function useAdminThinkingCoinConfig() {
  const PLAN_KEY_RE = /^[a-z][a-z0-9_]{0,31}$/
  const PLAN_LIMIT = 16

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
    if (!raw) return
    try {
      const parsed = JSON.parse(raw) as { plans?: unknown }
      const restored = restorePlans(parsed.plans, signupGrant)
      if (restored) plans.value = restored
    } catch {
      /* keep defaults */
    }
  }

  function catalogJson(): string {
    return JSON.stringify({
      plans: plans.value.map((row) => ({
        key: row.key,
        name: row.name.trim(),
        note: row.note.trim(),
        price: row.key === 'trial' ? 0 : row.price,
        coins: Math.max(0, Math.floor(Number(row.coins) || 0)),
        listed: row.key === 'trial' ? true : row.listed,
      })),
    })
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
      eventBus.emit('thinking_coins:config_updated', {})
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
  return {
    t,
    loading,
    publishing,
    showCreateDialog,
    settings,
    plans,
    visibleTasks,
    dirty,
    handlerOptions,
    createForm,
    addPlan,
    removePlan,
    onPlanCoins,
    handlerLabel,
    publish,
    discard,
    confirmDeleteTask,
    submitCreateTask,
    emptyCreateForm,
  }
}

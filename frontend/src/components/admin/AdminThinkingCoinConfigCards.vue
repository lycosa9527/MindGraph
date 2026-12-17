<script setup lang="ts">
/**
 * Thinking-coin configuration cards: published plans, earn tasks, and prices.
 */
import { Plus, Settings2, Trash2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useAdminThinkingCoinConfig } from '@/composables/admin/useAdminThinkingCoinConfig'

const {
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
} = useAdminThinkingCoinConfig()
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
                max="100000"
                step="0.01"
                :disabled="plan.key === 'trial'"
              />
            </label>
            <label>
              <I18nText k="thinkingCoins.admin.coinsUnit" />
              <input
                v-model.number="plan.coins"
                type="number"
                min="0"
                max="1000000"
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
            <h3><I18nText k="thinkingCoins.admin.rulesTitle" /></h3>
            <span><I18nText k="thinkingCoins.admin.rulesNote" /></span>
          </div>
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
.cfg-rule > span:first-child {
  flex: 1;
  min-width: 0;
}

.cfg-plan strong,
.cfg-task strong,
.cfg-rule strong {
  display: block;
  font-size: 0.875rem;
}

.cfg-plan small,
.cfg-task small,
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

@media (max-width: 960px) {
  .cfg-grid {
    grid-template-columns: 1fr;
  }
}
</style>

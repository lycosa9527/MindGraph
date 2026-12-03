<script setup lang="ts">
/**
 * Find and replace across every slide (Ctrl+F / Ctrl+H in the builder).
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { Replace, ReplaceAll, Search } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import { builderFindOpen } from '@/composables/training/trainingBuilderPanels'
import {
  type FindHit,
  findInCourse,
  replaceAllInCourse,
  replaceHit,
} from '@/composables/training/trainingFindReplace'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'

const emit = defineEmits<{
  go: [index: number]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const builder = useTrainingBuilderStore()
const query = ref('')
const replacement = ref('')
const matchCase = ref(false)
const active = ref(0)
const findRef = ref<HTMLInputElement | null>(null)

const hits = computed(() =>
  builderFindOpen.value ? findInCourse(builder.steps, query.value, matchCase.value) : []
)
const current = computed<FindHit | null>(() => hits.value[active.value] ?? null)

const FIELD_KEYS = {
  text: 'training.builder.findInText',
  table: 'training.builder.findInTable',
  notes: 'training.builder.findInNotes',
  glasses: 'training.builder.findInGlasses',
} as const

watch([query, matchCase], () => {
  active.value = 0
})

watch(hits, (rows) => {
  if (active.value >= rows.length) active.value = Math.max(0, rows.length - 1)
})

watch(builderFindOpen, async (open) => {
  if (!open) return
  await nextTick()
  findRef.value?.focus()
  findRef.value?.select()
})

function go(index: number): void {
  const hit = hits.value[index]
  if (!hit) return
  active.value = index
  if (hit.step !== builder.selected) emit('go', hit.step)
}

function step(delta: number): void {
  const total = hits.value.length
  if (!total) return
  go((active.value + delta + total) % total)
}

function onFindKey(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.isComposing) return
  event.preventDefault()
  step(event.shiftKey ? -1 : 1)
}

function replaceOne(): void {
  const hit = current.value
  if (!hit || builder.previewing) return
  if (!replaceHit(builder.steps, hit, query.value, replacement.value, matchCase.value)) return
  builder.wake()
  void nextTick().then(() => go(Math.min(active.value, hits.value.length - 1)))
}

function replaceAll(): void {
  if (builder.previewing) return
  const count = replaceAllInCourse(builder.steps, query.value, replacement.value, matchCase.value)
  if (!count) return
  builder.wake()
  notify.successKey('training.builder.replacedCount', { count })
}

function onKey(event: KeyboardEvent): void {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return
  const key = event.key.toLowerCase()
  if ((key !== 'f' && key !== 'h') || builder.previewing || !builder.steps.length) return
  event.preventDefault()
  builderFindOpen.value = true
}

onMounted(() => window.addEventListener('keydown', onKey))
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  builderFindOpen.value = false
})
</script>

<template>
  <SwissGlassDialog
    v-model="builderFindOpen"
    :ribbon="t('training.builder')"
    ribbon-key="training.builder"
    :title="t('training.builder.findReplace')"
    title-key="training.builder.findReplace"
    :line1="t('training.builder.findReplaceHint')"
    line1-key="training.builder.findReplaceHint"
    :icon="Search"
    width="min(520px, 94vw)"
    above-canvas-chrome
  >
    <div class="find">
      <label class="find__field">
        <span><I18nText k="training.builder.findLabel" /></span>
        <input
          ref="findRef"
          v-model="query"
          type="search"
          class="find__input"
          :placeholder="t('training.builder.findLabel')"
          @keydown="onFindKey"
        />
      </label>
      <label class="find__field">
        <span><I18nText k="training.builder.replaceLabel" /></span>
        <input
          v-model="replacement"
          type="text"
          class="find__input"
          :placeholder="t('training.builder.replaceLabel')"
        />
      </label>
      <div class="find__meta">
        <label class="find__case">
          <input
            v-model="matchCase"
            type="checkbox"
          />
          <I18nText k="training.builder.findMatchCase" />
        </label>
        <span v-if="query">
          <I18nText
            v-if="hits.length"
            k="training.builder.findPosition"
            :params="{ at: active + 1, total: hits.length }"
          /><I18nText
            v-else
            k="training.builder.findNone"
          />
        </span>
      </div>
      <ul
        v-if="hits.length"
        class="find__hits"
      >
        <li
          v-for="(hit, index) in hits"
          :key="`${hit.step}-${hit.field}-${hit.overlay}-${hit.row}-${hit.col}-${hit.start}`"
        >
          <button
            type="button"
            class="find__hit"
            :class="{ 'is-active': index === active }"
            @click="go(index)"
          >
            <span class="find__where">
              <I18nText
                k="training.builder.findSlide"
                :params="{ n: hit.step + 1 }"
              />
              ·
              <I18nText :k="FIELD_KEYS[hit.field]" />
            </span>
            <span class="find__snippet"
              >{{ hit.before }}<mark>{{ hit.match }}</mark
              >{{ hit.after }}</span
            >
          </button>
        </li>
      </ul>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn"
          :disabled="!current"
          @click="replaceOne"
        >
          <Replace
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="training.builder.replaceOne" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary"
          :disabled="!hits.length"
          @click="replaceAll"
        >
          <ReplaceAll
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="training.builder.replaceAll" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.find {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}
.find__field {
  display: grid;
  grid-template-columns: 4.5rem 1fr;
  align-items: center;
  gap: 0.5rem;
  font-size: 12.5px;
  color: #44403c;
}
.find__input {
  height: 2rem;
  border: 1px solid #d6d3d1;
  border-radius: 8px;
  background: #fff;
  padding: 0 0.6rem;
  font-size: 13px;
  color: #1c1917;
  outline: none;
}
.find__input:focus {
  border-color: #78716c;
}
.find__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: #78716c;
}
.find__case {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  cursor: pointer;
}
.find__case input {
  accent-color: #44403c;
}
.find__hits {
  max-height: 14rem;
  margin: 0;
  overflow-y: auto;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fafaf9;
  padding: 0.25rem;
  list-style: none;
}
.find__hit {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: 0.1rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  padding: 0.35rem 0.5rem;
  text-align: left;
  cursor: pointer;
}
.find__hit:hover {
  background: #f5f5f4;
}
.find__hit.is-active {
  background: #e7e5e4;
}
.find__where {
  font-size: 11px;
  color: #78716c;
}
.find__snippet {
  overflow: hidden;
  font-size: 12.5px;
  color: #44403c;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.find__snippet mark {
  border-radius: 3px;
  background: #fde68a;
  color: #1c1917;
}
</style>

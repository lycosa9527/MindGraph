<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import {
  ArrowLeft,
  Cable,
  Check,
  ChevronRight,
  Library,
  Paperclip,
  Plus,
  Puzzle,
  Search,
  Store,
  Upload,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import { useSkillBrowser } from './useSkillBrowser'

const props = defineProps<{
  disabled: boolean
  diagram: boolean
  selected: string[]
  connectors: { id: string; name: string }[]
}>()
const emit = defineEmits<{
  diagrams: []
  attach: []
  skill: [id: string]
  manage: [picker: 'market' | 'installed' | 'connectors' | 'connector-market']
}>()
const { t } = useLanguage()
const open = ref(false)
const flyout = ref<'skills' | 'connectors' | ''>('')
const root = ref<HTMLElement>()
const skillQuery = ref('')
const connectorQuery = ref('')
let skillRequest: AbortController | undefined
const { installed, reset, loadPage } = useSkillBrowser()
const skills = computed(() => {
  const term = skillQuery.value.trim().toLocaleLowerCase()
  return installed.value.filter((item) => !term || item.name.toLocaleLowerCase().includes(term))
})
const loadedConnectors = computed(() => {
  const term = connectorQuery.value.trim().toLocaleLowerCase()
  return props.connectors.filter((item) => !term || item.name.toLocaleLowerCase().includes(term))
})

function close() {
  skillRequest?.abort()
  open.value = false
  flyout.value = ''
}

function toggle() {
  if (props.disabled) return
  if (open.value) close()
  else open.value = true
}

function pick(action: 'diagrams' | 'attach') {
  close()
  if (action === 'diagrams') emit('diagrams')
  else emit('attach')
}

function manage(picker: 'market' | 'installed' | 'connectors' | 'connector-market') {
  close()
  emit('manage', picker)
}

async function show(next: 'skills' | 'connectors') {
  if (flyout.value === next) return
  skillRequest?.abort()
  flyout.value = next
  if (next !== 'skills') return
  reset()
  const request = new AbortController()
  skillRequest = request
  try {
    await loadPage(request.signal, '')
  } catch {
    if (!request.signal.aborted) installed.value = []
  }
}

function onPointer(event: MouseEvent) {
  if (!open.value) return
  if (root.value && !root.value.contains(event.target as Node)) close()
}

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') close()
}

onMounted(() => {
  document.addEventListener('mousedown', onPointer)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  skillRequest?.abort()
  document.removeEventListener('mousedown', onPointer)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div
    ref="root"
    class="plus"
  >
    <button
      type="button"
      class="plus-trigger"
      :disabled="disabled"
      :aria-expanded="open"
      :aria-label="t(open ? 'common.close' : 'canvas.web.add')"
      :title="t(open ? 'common.close' : 'canvas.web.add')"
      @click="toggle"
    >
      <X
        v-if="open"
        :size="16"
      />
      <Plus
        v-else
        :size="16"
      />
    </button>
    <div
      v-if="open"
      class="plus-menu"
      role="menu"
    >
      <button
        v-if="flyout"
        type="button"
        role="menuitem"
        class="flyout-back"
        @click="flyout = ''"
      >
        <ArrowLeft :size="16" />
        <I18nText :k="flyout === 'skills' ? 'canvas.web.skill' : 'canvas.web.connectors'" />
      </button>
      <button
        v-if="diagram"
        type="button"
        role="menuitem"
        @click="pick('diagrams')"
      >
        <Library :size="16" />
        <I18nText k="canvas.web.addDiagram" />
        <ChevronRight :size="15" />
      </button>
      <button
        type="button"
        role="menuitem"
        @click="pick('attach')"
      >
        <Paperclip :size="16" />
        <I18nText k="canvas.web.attach" />
        <ChevronRight :size="15" />
      </button>
      <button
        type="button"
        role="menuitem"
        data-item="skills"
        :aria-expanded="flyout === 'skills'"
        @mouseenter="show('skills')"
        @click="show('skills')"
      >
        <Puzzle :size="16" />
        <I18nText k="canvas.web.skill" />
        <Check
          v-if="selected.length"
          class="loaded"
          :size="15"
        />
        <ChevronRight :size="15" />
      </button>
      <button
        type="button"
        role="menuitem"
        data-item="connectors"
        :aria-expanded="flyout === 'connectors'"
        @mouseenter="show('connectors')"
        @click="show('connectors')"
      >
        <Cable :size="16" />
        <I18nText k="canvas.web.connectors" />
        <Check
          v-if="connectors.length"
          class="loaded"
          :size="15"
        />
        <ChevronRight :size="15" />
      </button>
      <div
        v-if="flyout === 'skills'"
        class="plus-flyout"
      >
        <label class="plus-search">
          <Search :size="15" />
          <input
            v-model="skillQuery"
            type="search"
            :placeholder="t('canvas.web.searchSkills')"
          />
        </label>
        <button
          v-for="item in skills"
          :key="item.id"
          type="button"
          class="plus-row"
          :aria-pressed="selected.includes(item.id)"
          @click="emit('skill', item.id)"
        >
          <span class="mark">{{ item.name.slice(0, 1) }}</span>
          <span>{{ item.name }}</span>
          <Check
            v-if="selected.includes(item.id)"
            class="loaded"
            :size="15"
          />
        </button>
        <p
          v-if="!skills.length"
          class="plus-empty"
        >
          <I18nText k="canvas.web.noInstalled" />
        </p>
        <button
          type="button"
          class="plus-row"
          @click="manage('installed')"
        >
          <Upload :size="16" />
          <I18nText k="canvas.web.addLocalSkill" />
        </button>
        <button
          type="button"
          class="plus-row"
          data-manage="skills"
          @click="manage('installed')"
        >
          <Puzzle :size="16" />
          <I18nText k="canvas.web.manageSkills" />
        </button>
        <button
          type="button"
          class="plus-row"
          @click="manage('market')"
        >
          <Store :size="16" />
          <I18nText k="canvas.web.market" />
        </button>
      </div>
      <div
        v-else-if="flyout === 'connectors'"
        class="plus-flyout"
      >
        <label class="plus-search">
          <Search :size="15" />
          <input
            v-model="connectorQuery"
            type="search"
            :placeholder="t('canvas.web.searchConnectors')"
          />
        </label>
        <div
          v-for="item in loadedConnectors"
          :key="item.id"
          class="plus-row"
        >
          <Cable :size="16" />
          <span>{{ item.name }}</span>
          <Check
            class="loaded"
            :size="15"
          />
        </div>
        <p
          v-if="!loadedConnectors.length"
          class="plus-empty"
        >
          <I18nText k="canvas.web.noConnectors" />
        </p>
        <button
          type="button"
          class="plus-row"
          data-manage="connectors"
          @click="manage('connectors')"
        >
          <Cable :size="16" />
          <I18nText k="canvas.web.manageConnectors" />
        </button>
        <button
          type="button"
          class="plus-row"
          @click="manage('connector-market')"
        >
          <Store :size="16" />
          <I18nText k="canvas.web.connectorMarket" />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.plus {
  position: relative;
  flex-shrink: 0;
}
.plus-trigger {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  padding: 0;
  border-radius: 10px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
}
.plus-trigger:hover:not(:disabled),
.plus-trigger[aria-expanded='true'] {
  color: var(--focus);
  background: var(--wash);
}
button:focus-visible,
.plus-search:focus-within {
  outline: 2px solid var(--ring);
  outline-offset: -2px;
}
.plus-menu,
.plus-flyout {
  display: flex;
  flex-direction: column;
  padding: 6px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: white;
  box-shadow: 0 12px 32px #1526481a;
}
.plus-menu {
  position: absolute;
  bottom: calc(100% + 8px);
  inset-inline-start: 0;
  z-index: 8;
  width: 208px;
}
.plus-menu > button,
.plus-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 10px;
  border-radius: 10px;
  color: var(--ink);
  font-size: 14px;
  overflow-wrap: anywhere;
  text-align: start;
}
.plus-menu > .flyout-back {
  display: none;
}
.plus-menu > button > svg:last-child {
  margin-inline-start: auto;
  color: #8a94a6;
}
.plus-menu > button:hover,
.plus-menu > button[aria-expanded='true'],
.plus-row:hover {
  background: var(--wash);
  color: var(--focus);
}
.loaded {
  color: #1f8a4c;
  flex-shrink: 0;
}
.plus-menu > button .loaded {
  margin-inline-start: auto;
  color: #1f8a4c;
}
.plus-flyout {
  position: absolute;
  inset-inline-start: calc(100% + 8px);
  bottom: 0;
  z-index: 9;
  width: 260px;
  max-height: min(320px, 54dvh);
  overflow: auto;
  overscroll-behavior: contain;
}
.plus-search {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  padding: 7px 10px;
  border-radius: 10px;
  background: var(--surface);
  color: var(--muted);
}
.plus-search input {
  width: 100%;
  min-width: 0;
  border: 0;
  background: transparent;
  outline: 0;
  color: var(--ink);
}
.plus-row span:nth-child(2) {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mark {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--wash);
  color: var(--focus);
  font-size: 12px;
  font-weight: 600;
}
.plus-empty {
  margin: 8px 10px;
  color: var(--muted);
  font-size: 13px;
}
@container (width < 520px) {
  .plus-menu {
    width: min(280px, 100cqi - 32px);
    max-height: 62dvh;
    overflow: auto;
  }
  .plus-menu:has(.plus-flyout) > button {
    display: none;
  }
  .plus-menu:has(.plus-flyout) > .flyout-back {
    display: flex;
    font-weight: 600;
  }
  .plus-flyout {
    position: static;
    width: 100%;
    padding: 0;
    border: none;
    box-shadow: none;
  }
}
</style>

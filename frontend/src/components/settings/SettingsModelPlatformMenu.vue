<script setup lang="ts">
/**
 * Platform menu for the custom-model dialog.
 * The first row keeps MindGraph's own models without deleting a saved channel.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { ChevronDown } from '@lucide/vue'

import { useLanguage } from '@/composables'
import {
  PERSONAL_LLM_LOGOS,
  PERSONAL_LLM_PRESETS,
  type PersonalLlmProvider,
  personalLlmPreset,
} from '@/config/personalLlmPresets'

const props = defineProps<{
  usingPlatform: boolean
  provider: PersonalLlmProvider
}>()

const emit = defineEmits<{
  choosePlatform: []
  chooseProvider: [id: PersonalLlmProvider]
}>()

const { t } = useLanguage()
const menuOpen = ref(false)
const search = ref('')
const root = ref<HTMLElement | null>(null)
const selectedPreset = computed(() => personalLlmPreset(props.provider))
const searchQuery = computed(() => search.value.trim().toLowerCase())

function presetMatches(query: string, labelKey: string, id: string, hint: string): boolean {
  if (!query) {
    return true
  }
  const label = String(t(labelKey)).toLowerCase()
  return label.includes(query) || id.includes(query) || hint.toLowerCase().includes(query)
}

const platformVisible = computed(() =>
  presetMatches(searchQuery.value, 'settings.models.usePlatform', 'platform', 'mindgraph')
)
const filteredPlans = computed(() =>
  PERSONAL_LLM_PRESETS.filter(
    (item) =>
      item.group === 'china' &&
      presetMatches(searchQuery.value, item.labelKey, item.id, item.modelHint)
  )
)
const filteredThird = computed(() =>
  PERSONAL_LLM_PRESETS.filter(
    (item) =>
      item.group === 'third' &&
      presetMatches(searchQuery.value, item.labelKey, item.id, item.modelHint)
  )
)

function choosePlatform(): void {
  menuOpen.value = false
  emit('choosePlatform')
}

function chooseProvider(id: PersonalLlmProvider): void {
  menuOpen.value = false
  emit('chooseProvider', id)
}

function onDocumentClick(event: MouseEvent): void {
  if (!menuOpen.value || !root.value) {
    return
  }
  const target = event.target
  if (target instanceof Node && root.value.contains(target)) {
    return
  }
  menuOpen.value = false
}

watch(menuOpen, (open) => {
  if (open) {
    search.value = ''
  }
})

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
})
</script>

<template>
  <div
    ref="root"
    class="models-field"
  >
    <div class="language-settings-swiss__kicker">
      <I18nText k="settings.models.provider" />
    </div>
    <button
      type="button"
      class="models-select"
      :aria-expanded="menuOpen"
      @click.stop="menuOpen = !menuOpen"
    >
      <img
        v-if="!usingPlatform && PERSONAL_LLM_LOGOS[provider]"
        class="models-card__logo"
        :src="PERSONAL_LLM_LOGOS[provider]"
        alt=""
      />
      <span
        v-else
        class="models-card__mark"
        >{{ usingPlatform ? 'MG' : selectedPreset.mark }}</span
      >
      <span class="min-w-0 flex-1 truncate text-left">
        <I18nText :k="usingPlatform ? 'settings.models.usePlatform' : selectedPreset.labelKey" />
      </span>
      <ChevronDown
        class="h-4 w-4 shrink-0 text-stone-400"
        :class="{ 'rotate-180': menuOpen }"
      />
    </button>
    <div
      v-if="menuOpen"
      class="models-menu"
      @click.stop
    >
      <input
        v-model="search"
        type="search"
        class="models-search"
        :placeholder="t('settings.models.search')"
      />
      <div class="models-menu__scroll">
        <button
          v-if="platformVisible"
          type="button"
          class="models-option"
          :class="{ 'is-active': usingPlatform }"
          @click="choosePlatform"
        >
          <span class="models-card__mark">MG</span>
          <span class="min-w-0 truncate">
            <I18nText k="settings.models.usePlatform" />
          </span>
        </button>
        <p
          v-if="filteredPlans.length"
          class="models-menu__group"
        >
          <I18nText k="settings.models.plansGroup" />
        </p>
        <button
          v-for="item in filteredPlans"
          :key="item.id"
          type="button"
          class="models-option"
          :class="{ 'is-active': !usingPlatform && provider === item.id }"
          @click="chooseProvider(item.id)"
        >
          <img
            v-if="PERSONAL_LLM_LOGOS[item.id]"
            class="models-card__logo"
            :src="PERSONAL_LLM_LOGOS[item.id]"
            alt=""
          />
          <span
            v-else
            class="models-card__mark"
            >{{ item.mark }}</span
          >
          <span class="min-w-0 truncate">
            <I18nText :k="item.labelKey" />
          </span>
        </button>
        <p
          v-if="filteredThird.length"
          class="models-menu__group"
        >
          <I18nText k="settings.models.thirdGroup" />
        </p>
        <button
          v-for="item in filteredThird"
          :key="item.id"
          type="button"
          class="models-option"
          :class="{ 'is-active': !usingPlatform && provider === item.id }"
          @click="chooseProvider(item.id)"
        >
          <span class="models-card__mark">{{ item.mark }}</span>
          <span class="min-w-0 truncate">
            <I18nText :k="item.labelKey" />
          </span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.models-select,
.models-option {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.models-card__logo {
  width: 1.5rem;
  height: 1.5rem;
  flex: none;
  object-fit: contain;
}

.models-select,
.models-menu {
  border: 1px solid var(--swiss-border-strong, #d6d3d1);
  border-radius: 0.75rem;
  background: #fff;
}

.models-select {
  width: 100%;
  padding: 0.7rem 0.85rem;
  cursor: pointer;
  color: inherit;
  font: inherit;
}

.models-card__mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.45rem;
  background: #f5f5f4;
  color: #1c1917;
  font-size: 0.75rem;
  font-weight: 700;
  flex-shrink: 0;
}

.models-field {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.models-menu {
  padding: 0.5rem;
  box-shadow: 0 12px 32px rgba(28, 25, 23, 0.12);
}

.models-search {
  width: 100%;
  margin-bottom: 0.35rem;
  padding: 0.45rem 0.7rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.6rem;
  background: #fafaf9;
  font: inherit;
}

.models-menu__scroll {
  max-height: 16rem;
  overflow: auto;
}

.models-menu__group {
  margin: 0.45rem 0.35rem 0.2rem;
  color: #78716c;
  font-size: 0.75rem;
}

.models-option {
  width: 100%;
  padding: 0.45rem 0.4rem;
  border: 0;
  border-radius: 0.55rem;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.models-option.is-active,
.models-option:hover {
  background: #f5f5f4;
}
</style>

<script setup lang="ts">
import { ref } from 'vue'

import { Search, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

defineProps<{ searchKey: string; active: boolean; matches: number; total: number }>()
const query = defineModel<string>({ required: true })
const emit = defineEmits<{ clear: [] }>()
const { t } = useLanguage()
const input = ref<HTMLInputElement>()

function clear() {
  query.value = ''
  emit('clear')
  input.value?.focus()
}
</script>

<template>
  <div
    class="filters"
    role="search"
    :aria-label="t(searchKey)"
  >
    <label class="search">
      <Search
        :size="17"
        aria-hidden="true"
      />
      <input
        ref="input"
        v-model="query"
        type="search"
        :aria-label="t(searchKey)"
        :placeholder="t(searchKey)"
      />
    </label>
    <slot />
    <div
      v-if="active || query.trim()"
      class="result"
    >
      <span
        role="status"
        dir="ltr"
        >{{ matches }} / {{ total }}</span
      >
      <button
        type="button"
        @click="clear"
      >
        <X
          :size="15"
          aria-hidden="true"
        />
        <I18nText
          k="common.clear"
          dense
        />
      </button>
    </div>
  </div>
</template>

<style scoped>
.filters,
.search,
.result,
button {
  display: flex;
  align-items: center;
  gap: 10px;
}
.filters {
  flex-wrap: wrap;
  color: var(--muted);
  padding: 16px var(--media-inset, 0px);
}
.search {
  flex: 1 1 240px;
  min-width: 0;
  padding-inline: 13px;
  border: 1px solid #c8d3e2;
  border-radius: 10px;
  background: white;
}
.search input {
  min-width: 0;
  width: 100%;
  height: 42px;
  border: none;
  background: none;
  color: #152440;
  font: inherit;
}
.search input::placeholder {
  color: #62738d;
}
.search:hover,
.filters :slotted(select:hover) {
  border-color: #91a6c3;
}
.search:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px #2055cf21;
}
.filters .search input:focus-visible {
  outline: none;
}
.filters :slotted(select) {
  width: auto;
  max-width: min(100%, 280px);
  min-height: 44px;
}
.result {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
button {
  min-height: 40px;
  color: var(--accent);
  gap: 4px;
  font-weight: 600;
}
button:hover {
  text-decoration: underline;
}
@container (max-width: 670px) {
  .search {
    flex-basis: 100%;
  }
  .filters :slotted(select) {
    flex: 1;
    max-width: 100%;
  }
}
@container (max-width: 450px) {
  .result {
    flex-basis: 100%;
    justify-content: space-between;
  }
}
@media (forced-colors: active) {
  .search:focus-within {
    outline: 2px solid Highlight;
  }
}
</style>

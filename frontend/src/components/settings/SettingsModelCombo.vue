<script setup lang="ts">
/**
 * Model name field with the provider's model ids in a menu.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { ChevronDown } from '@lucide/vue'

const modelName = defineModel<string>({ required: true })

const props = defineProps<{
  options: string[]
  placeholder: string
  invalid?: boolean
}>()

const emit = defineEmits<{
  blur: []
}>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

const MENU_LIMIT = 80

const choices = computed(() => {
  const current = modelName.value.trim()
  const query = current.toLowerCase()
  const exact = props.options.some((id) => id.toLowerCase() === query)
  const pool =
    !query || exact ? props.options : props.options.filter((id) => id.toLowerCase().includes(query))
  const rest = pool.filter((id) => id !== current)
  const head = current ? [current] : []
  return [...head, ...rest].slice(0, MENU_LIMIT)
})

function choose(id: string): void {
  modelName.value = id
  open.value = false
}

function onDocumentClick(event: MouseEvent): void {
  if (!open.value || !root.value) {
    return
  }
  const target = event.target
  if (target instanceof Node && root.value.contains(target)) {
    return
  }
  open.value = false
}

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
    class="model-combo"
  >
    <div class="model-combo__control">
      <input
        v-model="modelName"
        type="text"
        class="model-combo__input"
        :class="{ 'is-invalid': invalid }"
        autocomplete="off"
        :placeholder="placeholder"
        @blur="emit('blur')"
        @focus="open = choices.length > 0"
      />
      <button
        type="button"
        class="model-combo__chevron"
        :disabled="choices.length === 0"
        :aria-expanded="open"
        @click.stop="open = !open"
      >
        <ChevronDown
          class="h-4 w-4"
          :class="{ 'rotate-180': open }"
        />
      </button>
    </div>
    <div
      v-if="open && choices.length"
      class="model-combo__menu"
      @click.stop
    >
      <button
        v-for="id in choices"
        :key="id"
        type="button"
        class="model-combo__option"
        :class="{ 'is-active': modelName.trim() === id }"
        @click="choose(id)"
      >
        {{ id }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.model-combo {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
}

.model-combo__control {
  position: relative;
}

.model-combo__input {
  width: 100%;
  padding: 0.7rem 2.2rem 0.7rem 0.85rem;
  border: 1px solid var(--swiss-border-strong, #d6d3d1);
  border-radius: 0.75rem;
  background: #fff;
  font: inherit;
  color: inherit;
}

.model-combo__input.is-invalid {
  border-color: #dc2626;
}

.model-combo__chevron {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  display: inline-flex;
  align-items: center;
  padding: 0 0.7rem;
  border: 0;
  background: transparent;
  color: #a8a29e;
  cursor: pointer;
}

.model-combo__chevron:disabled {
  cursor: default;
  opacity: 0.4;
}

.model-combo__menu {
  margin-top: 0.35rem;
  max-height: 14rem;
  overflow: auto;
  padding: 0.35rem;
  border: 1px solid var(--swiss-border-strong, #d6d3d1);
  border-radius: 0.75rem;
  background: #fff;
  box-shadow: 0 12px 32px rgba(28, 25, 23, 0.12);
}

.model-combo__option {
  display: block;
  width: 100%;
  padding: 0.45rem 0.55rem;
  border: 0;
  border-radius: 0.55rem;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.model-combo__option.is-active,
.model-combo__option:hover {
  background: #f5f5f4;
}
</style>

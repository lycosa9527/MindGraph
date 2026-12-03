<script setup lang="ts">
import { computed } from 'vue'

import { ElOption, ElSelect } from 'element-plus'

export interface StoneSelectOption {
  value: string
  label: string
}

const props = defineProps<{
  modelValue: string
  options: readonly StoneSelectOption[]
  disabled?: boolean
  ariaLabel?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  change: [value: string]
}>()

/** Element Plus reads '' as "nothing picked", so a real empty choice needs a stand-in. */
const EMPTY = '\u0000empty'

const shown = computed(() => (props.modelValue === '' ? EMPTY : props.modelValue))
const choices = computed(() =>
  props.options.map((item) => ({ ...item, value: item.value === '' ? EMPTY : item.value }))
)

function onChange(value: unknown): void {
  const raw = String(value ?? '')
  const next = raw === EMPTY ? '' : raw
  emit('update:modelValue', next)
  emit('change', next)
}
</script>

<template>
  <ElSelect
    class="stone-select"
    size="small"
    fit-input-width
    popper-class="training-stone-popper"
    :model-value="shown"
    :disabled="disabled"
    :aria-label="ariaLabel"
    :show-arrow="false"
    @change="onChange"
  >
    <ElOption
      v-for="item in choices"
      :key="item.value"
      :value="item.value"
      :label="item.label"
    />
  </ElSelect>
</template>

<style scoped>
.stone-select {
  width: 100%;
}
.stone-select :deep(.el-select__wrapper) {
  min-height: 1.85rem;
  padding: 0 0.5rem;
  border-radius: 6px;
  background: #fff;
  box-shadow: 0 0 0 1px #e7e5e4 inset;
  font-size: 12px;
  transition: box-shadow 0.12s ease;
}
.stone-select :deep(.el-select__wrapper:hover) {
  box-shadow: 0 0 0 1px #d6d3d1 inset;
}
.stone-select :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px #78716c inset;
}
.stone-select :deep(.el-select__wrapper.is-disabled) {
  background: #fafaf9;
  box-shadow: 0 0 0 1px #e7e5e4 inset;
}
.stone-select :deep(.el-select__selected-item) {
  color: #1c1917;
}
.stone-select :deep(.el-select__wrapper.is-disabled .el-select__selected-item) {
  color: #a8a29e;
}
.stone-select :deep(.el-select__caret) {
  color: #78716c;
}
</style>

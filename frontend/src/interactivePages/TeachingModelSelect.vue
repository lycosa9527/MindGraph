<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { Check, ChevronDown } from '@lucide/vue'

import CanvasLlmLogo from '@/canvas-ribbon/CanvasLlmLogo.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useCanvasLlmMenuRows } from '@/composables/llm/useCanvasLlmMenu'

import { teachingPlanModel } from './teachingModel'
import type { Selection } from './workspaceState'

const props = defineProps<{ selection: Selection; disabled: boolean }>()
const emit = defineEmits<{ change: [model: string] }>()
const { t } = useLanguage()
const options = useCanvasLlmMenuRows()
const selected = computed(() => {
  const id = teachingPlanModel(props.selection.model)
  return options.value.find((row) => row.id === id) ?? options.value[0]
})
const picker = ref<HTMLDivElement>()
const popupHost = shallowRef<HTMLDialogElement>()
const open = ref(false)

onMounted(() => {
  // A body-level popup is inert behind the canvas studio's modal dialog.
  popupHost.value = picker.value?.closest('dialog') ?? undefined
})

function onChange(next: unknown) {
  if (!props.disabled && typeof next === 'string' && options.value.some((row) => row.id === next)) {
    emit('change', next)
  }
}
</script>

<template>
  <div
    ref="picker"
    class="model"
  >
    <span
      v-if="options.length === 1"
      class="model-trigger"
      :title="selected.label"
    >
      <CanvasLlmLogo :name="selected.logo" />
      <span>{{ selected.label }}</span>
    </span>
    <ElDropdown
      v-else
      trigger="click"
      placement="top-end"
      popper-class="studio-model-menu"
      :append-to="popupHost"
      :show-arrow="false"
      :persistent="false"
      :disabled="disabled"
      @visible-change="open = $event"
      @command="onChange"
    >
      <button
        class="model-trigger"
        type="button"
        :data-llm="selected.id"
        :disabled="disabled"
        :aria-label="`${t('aiModel.label')}: ${selected.label}`"
        :title="selected.model || selected.label"
      >
        <CanvasLlmLogo :name="selected.logo" />
        <span>{{ selected.label }}</span>
        <ChevronDown
          :size="14"
          :class="{ open }"
        />
      </button>
      <template #dropdown>
        <ElDropdownMenu>
          <ElDropdownItem
            v-for="row in options"
            :key="row.id"
            :command="row.id"
            :data-llm="row.id"
            :aria-current="row.id === selected.id"
          >
            <CanvasLlmLogo
              :name="row.logo"
              :size="20"
            />
            <span class="model-copy">
              <span>{{ row.label }}</span>
              <small
                v-if="row.model && row.model !== row.label"
                dir="ltr"
                >{{ row.model }}</small
              >
            </span>
            <Check
              v-if="row.id === selected.id"
              :size="16"
              :stroke-width="2.5"
            />
          </ElDropdownItem>
        </ElDropdownMenu>
      </template>
    </ElDropdown>
  </div>
</template>

<style scoped>
.model {
  min-width: 0;
  max-width: min(176px, 38cqi);
  display: flex;
}
.model :deep(.el-dropdown) {
  min-width: 0;
}
.model-trigger {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  min-height: 40px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: white;
  color: var(--ink);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  transition:
    background 0.15s,
    border-color 0.15s;
}
.model-trigger span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
button.model-trigger {
  cursor: pointer;
}
button.model-trigger:hover:not(:disabled),
.model-trigger[aria-expanded='true'] {
  color: var(--focus);
  background: var(--wash);
  border-color: #d4e2fc;
}
.model-trigger:focus-visible {
  outline: 3px solid var(--ring);
  outline-offset: 2px;
}
.model-trigger:disabled {
  cursor: default;
  opacity: 0.5;
}
.model-trigger svg {
  flex: none;
  color: var(--muted);
  transition: transform 0.15s;
}
.model-trigger .open {
  transform: rotate(180deg);
}
@container (width < 420px) {
  .model-trigger {
    padding-inline: 6px;
    gap: 4px;
  }
}
</style>

<style>
.studio-model-menu.el-popper {
  width: min(272px, calc(100vw - 32px));
  padding: 0;
  border: 1px solid #dfe6f0;
  border-radius: 14px;
  background: #fff;
  box-shadow:
    0 12px 36px #142c5c1a,
    0 2px 6px #142c5c0a;
  overflow: hidden;
}
.studio-model-menu .el-dropdown-menu {
  padding: 5px;
  background: transparent;
  max-height: 50dvh;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.studio-model-menu .el-dropdown-menu__item {
  display: flex;
  gap: 12px;
  padding: 9px 11px;
  border-radius: 9px;
  line-height: 1.35;
  color: #152440;
  font-size: 14px;
  font-weight: 600;
}
.studio-model-menu .el-dropdown-menu__item:not(.is-disabled):is(:hover, :focus) {
  background: #f5f7fb;
  color: #152440;
}
.studio-model-menu .el-dropdown-menu__item[aria-current='true']:not(.is-disabled) {
  background: #eaf1ff;
  color: #2055cf;
}
.studio-model-menu .model-copy {
  display: grid;
  flex: 1;
  min-width: 0;
  gap: 2px;
  white-space: normal;
  overflow-wrap: anywhere;
}
.studio-model-menu small {
  font-size: 12px;
  font-weight: 400;
  color: #556783;
}
</style>

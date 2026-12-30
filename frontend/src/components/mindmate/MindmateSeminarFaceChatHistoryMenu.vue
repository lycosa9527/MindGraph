<script setup lang="ts">
/**
 * Face-chat history dropdown shared by the ready screen and the live recorder header.
 */
import { ElButton, ElDropdown, ElDropdownMenu, ElIcon } from 'element-plus'

import { DocumentCopy, Menu } from '@element-plus/icons-vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { SeminarFaceChatSessionItem } from '@/utils/mindmateSeminarFolder'

defineProps<{
  loading: boolean
  items: SeminarFaceChatSessionItem[]
  activeId: string
  ready?: boolean
  labelFor: (item: SeminarFaceChatSessionItem) => string
  dateFor: (item: SeminarFaceChatSessionItem) => string
}>()

const emit = defineEmits<{
  visible: [open: boolean]
  open: [item: SeminarFaceChatSessionItem]
}>()

const { t } = useLanguage()
</script>

<template>
  <ElDropdown
    trigger="click"
    placement="bottom-end"
    :hide-on-click="false"
    teleported
    popper-class="mindmate-history-dropdown-popper"
    @visible-change="emit('visible', $event)"
  >
    <ElButton
      text
      circle
      size="small"
      class="history-dropdown-trigger"
      :class="{ 'history-dropdown-trigger--ready': ready }"
      :aria-label="t('mindmate.faceChat.history')"
      :title="t('mindmate.faceChat.history')"
    >
      <ElIcon><Menu /></ElIcon>
    </ElButton>
    <template #dropdown>
      <ElDropdownMenu class="history-dropdown-menu">
        <div class="history-dropdown-content">
          <div
            v-if="loading"
            class="history-dropdown-loading"
          >
            <div
              class="animate-spin w-5 h-5 border-2 border-primary-500 border-t-transparent rounded-full"
            />
            <span class="text-xs text-gray-500"><I18nText k="common.loading" /></span>
          </div>
          <div
            v-else-if="!items.length"
            class="history-dropdown-empty"
          >
            <ElIcon class="text-2xl text-gray-300"><DocumentCopy /></ElIcon>
            <p class="text-xs text-gray-500">
              <I18nText k="mindmate.faceChat.historyEmpty" />
            </p>
          </div>
          <div
            v-else
            class="history-dropdown-list"
          >
            <div
              v-for="item in items"
              :key="item.id"
              class="history-dropdown-item"
              :class="{ 'is-active': activeId === item.id }"
              @click="emit('open', item)"
            >
              <div class="history-item-content">
                <p class="history-item-title">
                  <span class="history-item-title-text">{{ labelFor(item) }}</span>
                </p>
                <p
                  v-if="dateFor(item)"
                  class="history-item-date"
                >
                  {{ dateFor(item) }}
                </p>
              </div>
            </div>
          </div>
        </div>
      </ElDropdownMenu>
    </template>
  </ElDropdown>
</template>

<style scoped>
.history-dropdown-trigger {
  display: inline-flex;
  cursor: pointer;
  --el-button-text-color: rgb(255 255 255 / 0.92);
  --el-button-hover-text-color: #fff;
  --el-button-hover-bg-color: rgb(255 255 255 / 0.18);
}

.history-dropdown-trigger--ready {
  --el-button-text-color: #4b5563;
  --el-button-hover-text-color: #111827;
  --el-button-hover-bg-color: #f3f4f6;
}

.history-dropdown-menu {
  padding: 0;
  width: max-content;
  min-width: 9rem;
  max-width: 100%;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  border: 1px solid #e5e7eb;
}

.history-dropdown-content {
  padding: 8px;
  max-width: 100%;
}

.history-dropdown-loading,
.history-dropdown-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px 16px;
}

.history-dropdown-list {
  max-width: 100%;
  max-height: min(280px, 50vh);
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.history-dropdown-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  max-width: 100%;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.15s;
}

.history-dropdown-item:hover {
  background-color: #f3f4f6;
}

.history-dropdown-item.is-active {
  background-color: #dbeafe;
}

.history-item-content {
  flex: 1 1 auto;
  min-width: 0;
}

.history-item-title {
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
  margin: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.history-item-title-text {
  flex: 1 1 auto;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-item-date {
  font-size: 11px;
  color: #6b7280;
  margin: 2px 0 0;
}
</style>

<script setup lang="ts">
/**
 * Pair-select chrome for deleting MindMate private-chat turns.
 */
import I18nText from '@/components/common/I18nText.vue'

defineProps<{
  disabled?: boolean
}>()

const emit = defineEmits<{
  (e: 'cancel'): void
  (e: 'confirm'): void
}>()
</script>

<template>
  <div class="mm-delete-select__bar">
    <strong><I18nText k="mindmate.deleteSelect.title" /></strong>
    <div class="mm-delete-select__actions">
      <button
        type="button"
        class="mm-delete-select__delete"
        :disabled="disabled"
        @click="emit('confirm')"
      >
        <I18nText k="common.delete" />
      </button>
      <button
        type="button"
        class="mm-delete-select__cancel"
        @click="emit('cancel')"
      >
        <I18nText k="mindmate.bubble.cancelSelect" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.mm-delete-select__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid #f0eeeb;
  color: #1c1917;
  font-size: 15px;
}

.mm-delete-select__actions {
  display: inline-flex;
  align-items: center;
  gap: 12px;
}

.mm-delete-select__cancel,
.mm-delete-select__delete {
  border: 0;
  background: transparent;
  font-size: 14px;
  cursor: pointer;
}

.mm-delete-select__cancel {
  color: #57534e;
}

.mm-delete-select__delete {
  color: #dc2626;
  font-weight: 600;
}

.mm-delete-select__delete:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>

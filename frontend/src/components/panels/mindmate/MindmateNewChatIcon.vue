<script setup lang="ts">
/**
 * Start-chat mark: Kubai message-circle-plus, the same paths as the toolbar SVG.
 */
import MessageCirclePlus from 'kubai-icons-vue/line/icons/message-circle-plus'

withDefaults(
  defineProps<{
    size?: number
  }>(),
  { size: 22 }
)
</script>

<template>
  <MessageCirclePlus
    class="mindmate-new-chat-icon"
    :size="size"
    trigger="parent"
  />
</template>

<style scoped>
.mindmate-new-chat-icon {
  display: block;
  flex-shrink: 0;
  overflow: visible;
  color: inherit;
}
</style>

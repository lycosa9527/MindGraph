<script setup lang="ts">
/**
 * Outline curved share arrow. Color follows the surrounding action button.
 */
withDefaults(
  defineProps<{
    size?: number
  }>(),
  { size: 18 }
)
</script>

<template>
  <svg
    class="mindmate-share-arrow"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    aria-hidden="true"
  >
    <path
      d="M12.15 3.55L22.35 12L12.15 20.45V15.4H9.4C6.15 15.4 3.45 17.05 1.55 19.85C2.35 14.85 6.15 10.95 12.15 9.6Z"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
  </svg>
</template>

<style scoped>
.mindmate-share-arrow {
  display: block;
  flex-shrink: 0;
}
</style>

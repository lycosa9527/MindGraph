<script setup lang="ts">
/**
 * Compact Word document mark for teaching-design library cards.
 */
withDefaults(
  defineProps<{
    size?: number
  }>(),
  { size: 26 }
)
</script>

<template>
  <span
    class="library-word-file-icon"
    :style="{ width: `${size}px`, height: `${size}px` }"
    aria-hidden="true"
  >
    <svg
      viewBox="0 0 36 42"
      width="100%"
      height="100%"
      focusable="false"
    >
      <path
        class="library-word-file-icon__sheet"
        d="M6 1.5h16.2L34.5 13.8V36a4.5 4.5 0 0 1-4.5 4.5H6A4.5 4.5 0 0 1 1.5 36V6A4.5 4.5 0 0 1 6 1.5z"
      />
      <path
        class="library-word-file-icon__fold"
        d="M22.2 1.5v7.3c0 2.7 2.2 4.9 4.9 4.9h7.4L22.2 1.5z"
      />
    </svg>
    <span
      class="library-word-file-icon__label"
      :style="{ fontSize: `${Math.max(6, Math.round(size * 0.28))}px` }"
      >DOCX</span
    >
  </span>
</template>

<style scoped>
.library-word-file-icon {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.library-word-file-icon__sheet {
  fill: #d6e6ff;
  stroke: #b7cff8;
  stroke-width: 1.2;
}

.library-word-file-icon__fold {
  fill: #b7cff8;
}

.library-word-file-icon__label {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 18%;
  color: #3b82f6;
  font-weight: 800;
  letter-spacing: 0.01em;
  line-height: 1;
  text-align: center;
  pointer-events: none;
}
</style>

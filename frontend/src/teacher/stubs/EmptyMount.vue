<script setup lang="ts">
/**
 * Stand-in for signed-in panels the teacher handout does not mount.
 * The real components stay in the signed-in app.
 */
const modelValue = defineModel<boolean>({ default: false })
const visible = defineModel<boolean>('visible', { default: false })
</script>

<template>
  <span
    v-show="modelValue || visible"
    hidden
  />
</template>

<script setup lang="ts">
/**
 * Full-screen shell for Playwright `/export-render`. No markdown preload, PWA, or canvas chrome.
 */
</script>

<template>
  <div class="export-layout">
    <slot />
  </div>
</template>

<style>
html:has(.export-layout),
html:has(.export-layout) body,
html:has(.export-layout) #app {
  height: 100vh;
  max-height: 100vh;
  overflow: hidden;
}
</style>

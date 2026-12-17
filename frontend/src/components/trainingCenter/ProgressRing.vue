<script setup lang="ts">
defineProps<{
  percent: number
}>()
</script>

<template>
  <div
    class="tc-ring"
    aria-hidden="true"
  >
    <svg
      viewBox="0 0 36 36"
      aria-hidden="true"
    >
      <circle
        class="tc-ring-track"
        cx="18"
        cy="18"
        r="15.5"
        pathLength="100"
      />
      <circle
        v-if="percent > 0"
        class="tc-ring-value"
        cx="18"
        cy="18"
        r="15.5"
        pathLength="100"
        :stroke-dasharray="`${percent} 100`"
      />
    </svg>
    <strong>{{ percent }}%</strong>
  </div>
</template>

<style scoped>
.tc-ring {
  display: grid;
  place-items: center;
  width: 68px;
  font-variant-numeric: tabular-nums;
}
.tc-ring > * {
  grid-area: 1 / 1;
}
svg {
  width: 100%;
  fill: none;
  stroke-width: 2.5;
  transform: rotate(-90deg);
}
.tc-ring-track {
  stroke: #e7edf5;
}
.tc-ring-value {
  stroke: #139565;
  stroke-linecap: round;
}
</style>

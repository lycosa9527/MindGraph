<script setup lang="ts">
/**
 * Conversation card icon in Kubai two-tone style:
 * a round bubble with a smile cut, and a sparkle at the top right.
 */
import { useId } from 'vue'

withDefaults(
  defineProps<{
    size?: number
  }>(),
  { size: 26 }
)

const holeId = `conversation-sparkle-${useId().replace(/:/g, '')}`
</script>

<template>
  <svg
    class="kubai-duotone conversation-sparkle-icon"
    xmlns="http://www.w3.org/2000/svg"
    :width="size"
    :height="size"
    viewBox="0 0 16 16"
    fill="none"
    aria-hidden="true"
  >
    <defs>
      <mask
        :id="holeId"
        maskUnits="userSpaceOnUse"
        x="-1"
        y="-1"
        width="18"
        height="18"
      >
        <rect
          x="-1"
          y="-1"
          width="18"
          height="18"
          fill="#fff"
        />
        <circle
          cx="12.35"
          cy="3.55"
          r="3.55"
          fill="#000"
        />
      </mask>
    </defs>
    <g :mask="`url(#${holeId})`">
      <path
        d="M1.15 8.35A6.35 6.35 0 1 1 13.55 11.55L13.55 11.62C12.42 13.55 10.05 14.85 7.35 14.85C6.42 14.85 5.54 14.68 4.74 14.38L0.55 15.45L1.72 11.72A6.32 6.32 0 0 1 1.15 8.35Z"
        style="fill: var(--kd-b, color-mix(in srgb, currentColor 40%, #fff))"
      />
      <path
        d="M4.15 8.05A3.05 3.05 0 0 0 10.25 8.05H8.85A1.65 1.65 0 0 1 5.55 8.05Z"
        fill="currentColor"
      />
    </g>
    <path
      d="M11.853 1.309A0.5 0.5 0 0 1 12.847 1.309A1.75 1.75 0 0 0 14.791 3.253A0.5 0.5 0 0 1 14.791 4.247A1.75 1.75 0 0 0 12.847 6.191A0.5 0.5 0 0 1 11.853 6.191A1.75 1.75 0 0 0 9.909 4.247A0.5 0.5 0 0 1 9.909 3.253A1.75 1.75 0 0 0 11.853 1.309Z"
      fill="currentColor"
    />
  </svg>
</template>

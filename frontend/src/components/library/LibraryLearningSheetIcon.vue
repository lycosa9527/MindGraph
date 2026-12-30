<script setup lang="ts">
/**
 * Static notebook-and-pencil mark for learning-sheet library cards.
 */
import { useId } from 'vue'

withDefaults(
  defineProps<{
    size?: number
  }>(),
  { size: 26 }
)

const uid = useId()
const maskRings = `library-learning-sheet-rings-${uid}`
const maskPencil = `library-learning-sheet-pencil-${uid}`
</script>

<template>
  <svg
    class="library-learning-sheet-icon"
    xmlns="http://www.w3.org/2000/svg"
    viewBox="-1.2903225806451613 -1.2903225806451613 18.580645161290324 18.580645161290324"
    :width="size"
    :height="size"
    fill="none"
    aria-hidden="true"
  >
    <defs>
      <mask
        :id="maskRings"
        maskUnits="userSpaceOnUse"
        x="-2"
        y="-2"
        width="20"
        height="20"
      >
        <rect
          x="-2"
          y="-2"
          width="20"
          height="20"
          fill="#fff"
        />
        <path
          d="M2 4C2 3.655 2.28 3.375 2.625 3.375L4.375 3.375C4.72 3.375 5 3.655 5 4L5 4C5 4.345 4.72 4.625 4.375 4.625L2.625 4.625C2.28 4.625 2 4.345 2 4ZM2 8C2 7.655 2.28 7.375 2.625 7.375L4.375 7.375C4.72 7.375 5 7.655 5 8L5 8C5 8.345 4.72 8.625 4.375 8.625L2.625 8.625C2.28 8.625 2 8.345 2 8ZM2 12C2 11.655 2.28 11.375 2.625 11.375L4.375 11.375C4.72 11.375 5 11.655 5 12L5 12C5 12.345 4.72 12.625 4.375 12.625L2.625 12.625C2.28 12.625 2 12.345 2 12Z"
          fill="#000"
          stroke="#000"
          stroke-width="2"
          stroke-linejoin="round"
        />
      </mask>
      <mask
        :id="maskPencil"
        maskUnits="userSpaceOnUse"
        x="-2"
        y="-2"
        width="20"
        height="20"
      >
        <rect
          x="-2"
          y="-2"
          width="20"
          height="20"
          fill="#fff"
        />
        <path
          d="M7.34 11.66C7.34 11.66 7.34 11.66 7.34 11.66C7.34 11.66 7.34 11.66 7.34 11.66L8.4 12.721L13.35 7.772C13.663 7.458 13.997 7.125 13.997 6.711C13.997 6.297 13.664 5.964 13.35 5.65L13.35 5.65C13.036 5.336 12.703 5.003 12.289 5.003C11.875 5.003 11.542 5.337 11.228 5.65L6.279 10.6Z"
          fill="#000"
          stroke="#000"
          stroke-width="2"
          stroke-linejoin="round"
        />
      </mask>
    </defs>
    <g :mask="`url(#${maskPencil})`">
      <g :mask="`url(#${maskRings})`">
        <path
          d="M3.5 4.6C3.5 3.114 3.5 2.172 4.086 1.586C4.672 1 5.614 1 7.1 1L10.4 1C11.886 1 12.828 1 13.414 1.586C14 2.172 14 3.114 14 4.6L14 11.4C14 12.886 14 13.828 13.414 14.414C12.828 15 11.886 15 10.4 15L7.1 15C5.614 15 4.672 15 4.086 14.414C3.5 13.828 3.5 12.886 3.5 11.4Z"
          fill="#A7E8BF"
        />
      </g>
    </g>
    <g :mask="`url(#${maskPencil})`">
      <path
        d="M2 4C2 3.655 2.28 3.375 2.625 3.375L4.375 3.375C4.72 3.375 5 3.655 5 4L5 4C5 4.345 4.72 4.625 4.375 4.625L2.625 4.625C2.28 4.625 2 4.345 2 4ZM2 8C2 7.655 2.28 7.375 2.625 7.375L4.375 7.375C4.72 7.375 5 7.655 5 8L5 8C5 8.345 4.72 8.625 4.375 8.625L2.625 8.625C2.28 8.625 2 8.345 2 8ZM2 12C2 11.655 2.28 11.375 2.625 11.375L4.375 11.375C4.72 11.375 5 11.655 5 12L5 12C5 12.345 4.72 12.625 4.375 12.625L2.625 12.625C2.28 12.625 2 12.345 2 12Z"
        fill="currentColor"
      />
    </g>
    <path
      d="M7.34 11.66C7.34 11.66 7.34 11.66 7.34 11.66C7.34 11.66 7.34 11.66 7.34 11.66L8.4 12.721L13.35 7.772C13.663 7.458 13.997 7.125 13.997 6.711C13.997 6.297 13.664 5.964 13.35 5.65L13.35 5.65C13.036 5.336 12.703 5.003 12.289 5.003C11.875 5.003 11.542 5.337 11.228 5.65L6.279 10.6Z"
      fill="currentColor"
    />
  </svg>
</template>

<style scoped>
.library-learning-sheet-icon {
  display: block;
  flex-shrink: 0;
  color: #22c55e;
}
</style>

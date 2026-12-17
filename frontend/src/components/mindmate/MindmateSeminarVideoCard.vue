<script setup lang="ts">
/**
 * Shared lesson film inside a seminar: poster, title, and the watch link.
 */
import { computed } from 'vue'

import type { SeminarVideoCardModel } from '@/utils/mindmateSeminarCards'

const props = defineProps<{
  model: SeminarVideoCardModel
}>()

const host = computed(() => {
  try {
    return new URL(props.model.url).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
})
</script>

<template>
  <a
    class="seminar-video-card"
    :href="model.url"
    target="_blank"
    rel="noopener noreferrer"
  >
    <span
      v-if="model.thumbnail"
      class="seminar-video-card__frame"
    >
      <img
        class="seminar-video-card__poster"
        :src="model.thumbnail"
        alt=""
      >
      <span
        class="seminar-video-card__play"
        aria-hidden="true"
      />
    </span>
    <span class="seminar-video-card__body">
      <span class="seminar-video-card__title">{{ model.title }}</span>
      <span class="seminar-video-card__host">{{ host }}</span>
    </span>
  </a>
</template>

<style scoped>
.seminar-video-card {
  display: flex;
  flex-direction: column;
  width: 16rem;
  max-width: 100%;
  overflow: hidden;
  border: 1px solid rgba(28, 25, 23, 0.12);
  border-radius: 12px;
  background: #fff;
  color: inherit;
  text-decoration: none;
}

.seminar-video-card__frame {
  position: relative;
  display: block;
  aspect-ratio: 16 / 9;
  background: #1c1917;
}

.seminar-video-card__poster {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.seminar-video-card__play {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 2.5rem;
  height: 2.5rem;
  margin: -1.25rem 0 0 -1.25rem;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.92);
}

.seminar-video-card__play::after {
  content: '';
  position: absolute;
  top: 0.8rem;
  left: 1rem;
  border-style: solid;
  border-width: 0.45rem 0 0.45rem 0.7rem;
  border-color: transparent transparent transparent #1c1917;
}

.seminar-video-card__body {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
  padding: 0.65rem 0.75rem 0.75rem;
}

.seminar-video-card__title {
  font-size: 0.9rem;
  font-weight: 650;
  line-height: 1.35;
}

.seminar-video-card__host {
  font-size: 0.75rem;
  line-height: 1.3;
  color: rgba(28, 25, 23, 0.55);
}
</style>

<script setup lang="ts">
/**
 * Folder tile drawn from the design artwork.
 * Label and brand stay on the flap; the folder name sits below.
 */
import { computed } from 'vue'

import {
  type LibraryFolderArtwork,
  type LibraryFolderStyle,
  folderArtSrc,
  normalizeFolderStyle,
} from '@/utils/libraryFolderStyle'

const props = withDefaults(
  defineProps<{
    folderStyle?: LibraryFolderStyle | string
    artwork?: LibraryFolderArtwork
    size?: number
    interactive?: boolean
    label?: string
    brand?: string
  }>(),
  {
    artwork: 'diagram',
    size: 120,
    interactive: true,
    label: 'Document',
    brand: 'MindGraph',
  }
)

const emit = defineEmits<{
  open: []
}>()

const artSrc = computed(() => folderArtSrc(normalizeFolderStyle(props.folderStyle), props.artwork))
const tileStyle = computed(() => ({
  width: `${props.size}px`,
  height: `${props.size}px`,
  '--folder-size': `${props.size}px`,
}))

function onOpen(): void {
  if (props.interactive) {
    emit('open')
  }
}
</script>

<template>
  <div
    class="library-folder-tile"
    :style="tileStyle"
  >
    <button
      v-if="interactive"
      type="button"
      class="library-folder-open"
      @click="onOpen"
    >
      <img
        class="library-folder-art"
        :src="artSrc"
        alt=""
      />
      <span class="library-folder-copy">
        <span class="library-folder-label">{{ label }}</span>
        <span
          v-if="brand"
          class="library-folder-brand"
        >
          {{ brand }}
        </span>
      </span>
    </button>
    <div
      v-else
      class="library-folder-open"
    >
      <img
        class="library-folder-art"
        :src="artSrc"
        alt=""
      />
      <span class="library-folder-copy">
        <span class="library-folder-label">{{ label }}</span>
        <span
          v-if="brand"
          class="library-folder-brand"
        >
          {{ brand }}
        </span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.library-folder-tile {
  position: relative;
}

.library-folder-open {
  position: relative;
  display: block;
  width: 100%;
  height: 100%;
  padding: 0;
  border: 0;
  background: transparent;
}

button.library-folder-open {
  cursor: pointer;
}

.library-folder-art {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  pointer-events: none;
}

.library-folder-copy {
  position: absolute;
  right: 20%;
  bottom: 16%;
  left: 8%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  pointer-events: none;
  text-align: left;
}

.library-folder-label {
  max-width: 100%;
  overflow: hidden;
  color: #fff;
  font-size: calc(var(--folder-size) * 0.118);
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -0.04em;
  white-space: nowrap;
}

.library-folder-brand {
  max-width: 100%;
  overflow: hidden;
  color: rgba(255, 255, 255, 0.88);
  font-size: calc(var(--folder-size) * 0.096);
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

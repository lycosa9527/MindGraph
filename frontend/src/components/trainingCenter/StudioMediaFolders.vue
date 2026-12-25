<script setup lang="ts">
import { ref } from 'vue'

import { ChevronRight, Clock3, Folder, FolderOpen } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import type { MediaFolder } from '@/utils/studioDesk'
import { videoTime } from '@/utils/trainingCenterProgress'
import type { LessonAssets } from '@/utils/trainingCenterStudio'

const props = defineProps<{
  folders: MediaFolder[]
  assets: Map<string, Map<string, LessonAssets> | null>
}>()
const emit = defineEmits<{ open: [id: string] }>()
const failedImages = ref(new Set<string>())
const fields = ['captions', 'quiz'] as const

function coverage(folder: MediaFolder, field: (typeof fields)[number]) {
  const files = props.assets.get(folder.course.id)
  if (!files || !folder.files.every((id) => files.has(id))) return '—'
  return `${folder.files.filter((id) => files.get(id)?.[field]).length} / ${folder.files.length}`
}
</script>

<template>
  <div class="folder-grid">
    <button
      v-for="folder in folders"
      :key="folder.course.id"
      type="button"
      class="media-folder"
      :data-folder="folder.course.id"
      @click="emit('open', folder.course.id)"
    >
      <span class="cover">
        <img
          v-if="folder.course.cover_url && !failedImages.has(folder.course.cover_url)"
          :src="folder.course.cover_url"
          loading="lazy"
          alt=""
          @error="failedImages.add(folder.course.cover_url)"
        />
        <FolderOpen
          v-else
          :size="32"
          aria-hidden="true"
        />
      </span>
      <span class="summary">
        <span class="name">
          <Folder
            :size="18"
            aria-hidden="true"
          />
          <strong>{{ folder.course.title }}</strong>
        </span>
        <span class="meta">
          <span :class="{ live: folder.course.status === 'published' }"
            ><I18nText
              :k="
                folder.course.status === 'published'
                  ? 'trainingCenter.published'
                  : 'trainingCenter.draftMark'
              "
              dense
          /></span>
          <I18nText
            k="trainingCenter.library.videoCount"
            :params="{ n: folder.count }"
            dense
          />
          <span
            v-if="folder.duration"
            dir="ltr"
            ><Clock3
              :size="14"
              aria-hidden="true"
            />{{ videoTime(folder.duration) }}</span
          >
        </span>
        <span
          v-if="folder.files.length"
          class="meta"
        >
          <template v-if="assets.has(folder.course.id)">
            <span
              v-for="field in fields"
              :key="field"
              ><I18nText
                :k="`trainingCenter.library.${field}`"
                dense
              /><span dir="ltr">{{ coverage(folder, field) }}</span></span
            >
          </template>
          <I18nText
            v-else
            k="trainingCenter.library.checking"
            dense
          />
        </span>
      </span>
      <ChevronRight
        class="arrow"
        :size="18"
        aria-hidden="true"
      />
    </button>
  </div>
</template>

<style scoped>
.folder-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 440px), 1fr));
  padding: 0 var(--media-inset) var(--media-inset);
  gap: 16px;
}
.media-folder {
  display: grid;
  grid-template-columns: minmax(100px, 144px) minmax(0, 1fr) auto;
  gap: 16px;
  align-items: center;
  text-align: start;
  border: 1px solid var(--line);
  padding: 16px;
  border-radius: 14px;
  background: white;
  color: inherit;
}
.media-folder:is(:hover, :focus-visible) {
  border-color: #92b0ea;
  background: #f7faff;
}
.cover {
  display: grid;
  place-items: center;
  aspect-ratio: 16/9;
  overflow: hidden;
  border-radius: 9px;
  background: #e9f0ff;
  color: var(--accent);
}
.cover img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: cover;
}
.summary {
  display: grid;
  gap: 7px;
  min-width: 0;
}
.name,
.meta,
.meta > span {
  display: flex;
  align-items: center;
}
.name {
  gap: 7px;
  font-size: 16px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.name svg,
.arrow {
  color: var(--accent);
}
.arrow:dir(rtl) {
  transform: rotate(180deg);
}
.meta {
  gap: 4px 14px;
  flex-wrap: wrap;
  font-size: 13px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.meta > span {
  gap: 5px;
}
.live {
  color: #087555;
}
@container (max-width:560px) {
  .media-folder {
    grid-template-columns: 88px minmax(0, 1fr) auto;
    gap: 10px;
    padding: 12px;
  }
  .meta {
    gap: 4px 9px;
  }
}
@container (max-width:390px) {
  .media-folder {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .cover {
    display: none;
  }
}
</style>

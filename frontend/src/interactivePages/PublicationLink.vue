<script setup lang="ts">
import { ref } from 'vue'

import { Check, Copy } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import {
  copyLibraryCourseResourceLink,
  courseResourceShareUrl,
} from '@/utils/libraryCourseResources'

import type { Publication } from './librarySave'

const props = defineProps<{ receipt: Publication }>()
const copied = ref<boolean>()

async function copy() {
  copied.value = await copyLibraryCourseResourceLink(props.receipt.path)
}
</script>

<template>
  <div class="publication">
    <a
      :href="courseResourceShareUrl(receipt.path)"
      target="_blank"
      rel="noopener noreferrer"
      >{{ courseResourceShareUrl(receipt.path) }}</a
    >
    <div class="link-actions">
      <button
        type="button"
        @click="copy"
      >
        <Check
          v-if="copied"
          :size="15"
        />
        <Copy
          v-else
          :size="15"
        />
        <I18nText :k="copied ? 'canvas.share.copied' : 'canvas.share.copyLink'" />
      </button>
      <time
        v-if="receipt.expiresAt"
        :datetime="receipt.expiresAt"
      >
        <I18nText k="sidebar.resource.courseResourceShareExpires" />
        {{ new Date(receipt.expiresAt).toLocaleString() }}
      </time>
    </div>
    <span
      v-if="copied === false"
      role="alert"
    >
      <I18nText k="canvas.share.copyFailed" />
    </span>
  </div>
</template>

<style scoped>
.publication {
  min-width: 0;
  font-size: 14px;
  line-height: 1.6;
}
a {
  color: var(--focus);
  text-decoration: underline;
  text-underline-offset: 3px;
  overflow-wrap: anywhere;
}
.link-actions,
button {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
button {
  border: none;
  padding: 6px 0;
  font: inherit;
  color: var(--focus);
  background: transparent;
  cursor: pointer;
}
button:hover {
  text-decoration: underline;
}
time {
  font-size: 13px;
  color: var(--muted);
}
[role='alert'] {
  color: #a73523;
}
</style>

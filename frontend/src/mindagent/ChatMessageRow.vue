<script setup lang="ts">
import { computed, ref } from 'vue'

import { useThrottle, useTimeoutFn } from '@vueuse/core'

import { Bot, Check, Copy } from '@lucide/vue'

import { useAuthStore } from '@/stores/auth'
import { resolveUserAvatarDisplay } from '@/utils/userAvatarEmoji'

import type { ChatMessage } from './chatApi'
import { useChatLabels } from './chatLabels'
import { vMarkdown } from './markdown'

const props = defineProps<{ message: ChatMessage; pending: boolean }>()
const auth = useAuthStore()
const labels = useChatLabels()
const avatar = computed(() => resolveUserAvatarDisplay(auth.user?.avatar))
const own = computed(() => props.message.role === 'user')
const partial = useThrottle(
  computed(() => props.message.content),
  80,
  true
)
const copied = ref<'ok' | 'error' | null>(null)
const { start } = useTimeoutFn(
  () => {
    copied.value = null
  },
  2200,
  { immediate: false }
)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.message.content)
    copied.value = 'ok'
  } catch {
    copied.value = 'error'
  }
  start()
}
</script>

<template>
  <article :class="{ own }">
    <div
      v-if="own"
      class="portrait"
    >
      <img
        v-if="avatar.kind === 'image'"
        :src="avatar.src"
        alt=""
      />
      <span
        v-else
        aria-hidden="true"
        >{{ avatar.text }}</span
      >
    </div>
    <div
      v-else
      class="agent-icon"
      aria-hidden="true"
    >
      <Bot :size="22" />
    </div>
    <div class="body">
      <div
        v-if="own"
        class="bubble"
        dir="auto"
      >
        {{ message.content }}
      </div>
      <template v-else>
        <strong>MindAgent</strong>
        <div
          v-if="pending && !message.content"
          role="status"
        >
          {{ labels.thinking }}
        </div>
        <div
          v-else
          v-markdown="pending ? partial : message.content"
          class="markdown"
          dir="auto"
        />
      </template>
      <button
        v-if="message.content && !pending"
        class="ma-button ma-quiet"
        type="button"
        :title="labels.copy"
        :aria-label="labels.copy"
        @click="copy"
      >
        <Check
          v-if="copied === 'ok'"
          :size="14"
        />
        <Copy
          v-else
          :size="14"
        />
        <span role="status">{{
          copied === 'error' ? labels.copyError : copied ? labels.copied : ''
        }}</span>
      </button>
    </div>
  </article>
</template>

<style scoped>
article {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  font-size: 15px;
  line-height: 1.65;
}
.own {
  flex-direction: row-reverse;
}
.portrait {
  display: grid;
  place-items: center;
  border-radius: 50%;
  overflow: hidden;
  width: 36px;
  height: 36px;
  flex: none;
  background: var(--tint);
  font-size: 21px;
}
img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.body {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  gap: 4px;
  padding-inline: 4px;
  overflow-wrap: anywhere;
}
.own .body {
  align-items: flex-end;
  padding: 0;
}
.bubble {
  background: var(--tint);
  border-radius: 16px;
  padding: 10px 14px;
  white-space: pre-wrap;
  max-width: 100%;
}
strong,
[role='status'] {
  color: var(--muted);
}
strong {
  font-size: 12px;
  font-weight: 600;
}
.body .ma-button {
  font-size: 13px;
  padding-inline: 9px;
}
.ma-button [role='status']:empty {
  display: none;
}
.markdown {
  max-width: 100%;
}
.markdown :deep(:is(p, ul, ol, blockquote, pre, table) + *) {
  margin-top: 0.65em;
}
.markdown :deep(:is(h1, h2, h3, h4, h5, h6)) {
  font-weight: 650;
  font-size: 1.1em;
  margin-bottom: 0.35em;
}
.markdown :deep(ul) {
  list-style: disc;
  padding-inline-start: 1.5em;
}
.markdown :deep(ol) {
  list-style: decimal;
  padding-inline-start: 1.5em;
}
.markdown :deep(a) {
  color: var(--accent);
  text-decoration: underline;
}
.markdown :deep(blockquote) {
  border-inline-start: 3px solid var(--line);
  padding-inline-start: 12px;
}
.markdown :deep(code) {
  background: var(--panel);
  border-radius: 4px;
  padding: 2px 4px;
}
.markdown :deep(pre) {
  padding: 12px;
  background: var(--panel);
  border-radius: 10px;
}
.markdown :deep(:is(pre, table, .katex-display)) {
  display: block;
  overflow-x: auto;
  max-width: 100%;
}
.markdown :deep(:is(td, th)) {
  border: 1px solid var(--line);
  padding: 5px 10px;
}
</style>

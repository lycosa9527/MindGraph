<script setup lang="ts">
/**
 * Read-only viewer for a saved MindMate conversation excerpt.
 */
import { computed, onMounted } from 'vue'

import { ElDialog } from 'element-plus'

import { X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  ensureMarkdownRenderer,
  markdownRendererReady,
  renderRichMarkdownHtml,
} from '@/composables/core/lazyMarkdown'
import type { LibraryConversationClipDetail } from '@/utils/libraryConversationClips'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'

const props = defineProps<{
  clip: LibraryConversationClipDetail
}>()

const emit = defineEmits<{
  close: []
}>()

const { t } = useLanguage()

onMounted(() => {
  void ensureMarkdownRenderer()
})

const rendered = computed(() => {
  void markdownRendererReady.value
  return props.clip.messages.map((message, index) => ({
    key: `${message.role}-${index}`,
    role: message.role,
    html: renderRichMarkdownHtml(stripTeachingDesignFlags(message.content)),
  }))
})
</script>

<template>
  <ElDialog
    :model-value="true"
    width="min(720px, 94vw)"
    append-to-body
    :show-close="false"
    class="library-clip-viewer"
    @update:model-value="(value: boolean) => !value && emit('close')"
  >
    <template #header>
      <div class="library-clip-viewer__head">
        <div>
          <p class="library-clip-viewer__kind">
            <I18nText k="sidebar.resource.conversationClip" />
          </p>
          <h2>{{ clip.title }}</h2>
        </div>
        <button
          type="button"
          class="library-clip-viewer__close"
          :aria-label="t('common.close')"
          @click="emit('close')"
        >
          <X
            :size="16"
            aria-hidden="true"
          />
        </button>
      </div>
    </template>
    <ol class="library-clip-viewer__list">
      <li
        v-for="line in rendered"
        :key="line.key"
        class="library-clip-viewer__line"
        :class="line.role === 'user' ? 'is-user' : 'is-assistant'"
      >
        <!-- eslint-disable vue/no-v-html -- DOMPurify in renderRichMarkdownHtml -->
        <div
          class="library-clip-viewer__copy markdown-content"
          v-html="line.html"
        />
        <!-- eslint-enable vue/no-v-html -->
      </li>
    </ol>
  </ElDialog>
</template>

<style scoped>
.library-clip-viewer__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.library-clip-viewer__kind {
  margin: 0 0 4px;
  color: #78716c;
  font-size: 12px;
}

.library-clip-viewer__head h2 {
  margin: 0;
  font-size: 18px;
  line-height: 1.35;
}

.library-clip-viewer__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
}

.library-clip-viewer__list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.library-clip-viewer__line {
  max-width: 92%;
  padding: 10px 12px;
  border-radius: 14px;
}

.library-clip-viewer__line.is-user {
  align-self: flex-end;
  background: #ede9fe;
}

.library-clip-viewer__line.is-assistant {
  align-self: flex-start;
  background: #f5f5f4;
}

.library-clip-viewer__copy {
  color: #1c1917;
  font-size: 14px;
  line-height: 1.6;
}
</style>

<script setup lang="ts">
/**
 * Shared face-to-face notes for teachers who are not holding the microphone.
 */
import { computed, nextTick, ref, watch } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { seminarFaceChatLive } from '@/composables/mindmate/seminarFaceChatLive'
import { useAuthStore } from '@/stores/auth'
import { faceChatVisibleText } from '@/utils/seminarFaceChatDocument'

const props = defineProps<{
  suppress: boolean
}>()

const authStore = useAuthStore()
const bodyEl = ref<HTMLElement | null>(null)

const row = computed(() => seminarFaceChatLive.value)
const visible = computed(() => {
  const live = row.value
  if (!live) return false
  const selfId = Number(authStore.user?.id || 0)
  if (props.suppress && live.userId === selfId) return false
  return true
})
const text = computed(() => faceChatVisibleText(row.value?.content || ''))
const speakerName = computed(() => row.value?.name || '')

watch(text, async () => {
  await nextTick()
  const el = bodyEl.value
  if (!el) return
  el.scrollTop = el.scrollHeight
})
</script>

<template>
  <section
    v-if="visible"
    class="mm-face-live"
    :aria-label="speakerName"
  >
    <p class="mm-face-live__title">
      <span
        class="mm-face-live__dot"
        aria-hidden="true"
      />
      <I18nText
        k="mindmate.faceChat.liveBy"
        :params="{ name: speakerName }"
      />
    </p>
    <div
      v-if="text"
      ref="bodyEl"
      class="mm-face-live__body"
    >
      {{ text }}
    </div>
  </section>
</template>

<style scoped>
.mm-face-live {
  flex: 0 0 auto;
  margin: 0 16px 8px;
  border: 1px solid #e7e5e4;
  border-radius: 12px;
  background: #fff;
  overflow: hidden;
}

.mm-face-live__title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  padding: 8px 12px;
  font-size: 12px;
  line-height: 1.4;
  color: #44403c;
  border-bottom: 1px solid #f5f5f4;
}

.mm-face-live__dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #16a34a;
  flex: 0 0 auto;
}

.mm-face-live__body {
  max-height: 220px;
  overflow: auto;
  padding: 10px 12px 12px;
  white-space: pre-wrap;
  font-size: 13px;
  line-height: 1.55;
  color: #1c1917;
}
</style>

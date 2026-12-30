<script setup lang="ts">
/**
 * Idle face-chat recorder: centered ready prompt, start, and microphone permission.
 */
import { computed } from 'vue'

import { Mic, ShieldCheck } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useFaceChatMicPermission } from '@/composables/voiceNotes/useFaceChatMicPermission'
import {
  faceChatMicNeedsRequest,
  faceChatMicPermissionCopyKey,
} from '@/utils/faceChatMicPermission'

const props = defineProps<{
  startDisabled: boolean
}>()

const emit = defineEmits<{
  start: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const { state, requesting, request } = useFaceChatMicPermission()

const permissionKey = computed(() => faceChatMicPermissionCopyKey(state.value))
const permissionClickable = computed(() => faceChatMicNeedsRequest(state.value))

async function onPermissionClick(): Promise<void> {
  if (!permissionClickable.value || requesting.value) return
  const granted = await request()
  if (!granted) {
    notify.warningKey(
      state.value === 'unsupported' ? 'auth.voiceNotes.micUnavailable' : 'auth.voiceNotes.micFailed'
    )
  }
}

async function onStart(): Promise<void> {
  if (props.startDisabled) return
  if (state.value !== 'granted' && state.value !== 'unsupported') {
    const granted = await request()
    if (!granted) {
      notify.warningKey('auth.voiceNotes.micFailed')
      return
    }
  }
  emit('start')
}
</script>

<template>
  <div class="mm-face-ready">
    <button
      type="button"
      class="mm-face-ready__orb"
      :disabled="startDisabled"
      :aria-label="t('auth.voiceNotes.start')"
      @click="onStart"
    >
      <span class="mm-face-ready__halo">
        <span class="mm-face-ready__disc">
          <Mic
            :size="36"
            :stroke-width="2"
          />
        </span>
      </span>
    </button>
    <h2 class="mm-face-ready__title">
      <I18nText
        k="mindmate.faceChat.readyTitle"
        align="center"
      />
    </h2>
    <p class="mm-face-ready__hint">
      <I18nText
        k="mindmate.faceChat.readyHint"
        align="center"
      />
    </p>
    <button
      type="button"
      class="mm-face-ready__start"
      :disabled="startDisabled || requesting"
      @click="onStart"
    >
      <Mic
        :size="16"
        :stroke-width="2.2"
      />
      <I18nText k="auth.voiceNotes.start" />
    </button>
    <button
      v-if="permissionClickable"
      type="button"
      class="mm-face-ready__perm mm-face-ready__perm--action"
      :disabled="requesting"
      @click="onPermissionClick"
    >
      <ShieldCheck
        :size="14"
        :stroke-width="2"
      />
      <I18nText :k="permissionKey" />
    </button>
    <p
      v-else
      class="mm-face-ready__perm"
    >
      <ShieldCheck
        :size="14"
        :stroke-width="2"
      />
      <I18nText :k="permissionKey" />
    </p>
  </div>
</template>

<style scoped>
.mm-face-ready {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: min(560px, 72vh);
  padding: 1.5rem 1.5rem 2.25rem;
  text-align: center;
}

.mm-face-ready__orb {
  border: 0;
  padding: 0;
  background: transparent;
  cursor: pointer;
}

.mm-face-ready__orb:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.mm-face-ready__halo {
  display: grid;
  place-items: center;
  width: 9.5rem;
  height: 9.5rem;
  border-radius: 9999px;
  background: #e8f1ff;
}

.mm-face-ready__disc {
  display: grid;
  place-items: center;
  width: 6.35rem;
  height: 6.35rem;
  border-radius: 9999px;
  background: #2f6bff;
  color: #fff;
  box-shadow: 0 10px 24px rgb(47 107 255 / 0.28);
}

.mm-face-ready__title {
  margin: 1.35rem 0 0;
  font-size: 1.5rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  color: #111827;
}

.mm-face-ready__hint {
  max-width: 22rem;
  margin: 0.55rem 0 0;
  color: #6b7280;
  font-size: 0.875rem;
  line-height: 1.5;
}

.mm-face-ready__start {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  min-width: 9.5rem;
  height: 2.75rem;
  margin-top: 1.5rem;
  padding: 0 1.45rem;
  border: 0;
  border-radius: 9999px;
  background: #2f6bff;
  color: #fff;
  font-size: 0.95rem;
  font-weight: 650;
  cursor: pointer;
  box-shadow: 0 8px 18px rgb(47 107 255 / 0.22);
}

.mm-face-ready__start:hover:not(:disabled) {
  background: #2563eb;
}

.mm-face-ready__start:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.mm-face-ready__perm {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  margin: 0.95rem 0 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: #9ca3af;
  font-size: 0.75rem;
  line-height: 1.4;
}

.mm-face-ready__perm--action {
  cursor: pointer;
  color: #2563eb;
}

.mm-face-ready__perm--action:disabled {
  cursor: wait;
  opacity: 0.7;
}
</style>

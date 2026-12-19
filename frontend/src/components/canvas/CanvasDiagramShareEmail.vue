<script setup lang="ts">
/**
 * Share-panel email invite: recipient address and send.
 */
import { ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage, useNotifications } from '@/composables'
import { authFetch } from '@/utils/api'

const props = defineProps<{
  diagramId: string
}>()

const emit = defineEmits<{
  sent: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const email = ref('')
const sending = ref(false)

function looksLikeEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)
}

async function sendInvite(): Promise<void> {
  const to = email.value.trim()
  if (!looksLikeEmail(to)) {
    notify.errorKey('canvas.share.emailInvalid')
    return
  }
  sending.value = true
  try {
    const response = await authFetch(`/api/diagrams/${props.diagramId}/share-link/email`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: to }),
    })
    if (response.status === 503) {
      notify.errorKey('canvas.share.emailNotConfigured')
      return
    }
    if (response.status === 429) {
      notify.errorKey('canvas.share.emailRateLimited')
      return
    }
    if (response.status === 400) {
      const payload = (await response.json().catch(() => null)) as { detail?: string } | null
      if (payload?.detail === 'self') {
        notify.errorKey('canvas.share.emailSelf')
        return
      }
      notify.errorKey('canvas.share.emailInvalid')
      return
    }
    if (!response.ok) {
      notify.errorKey('canvas.share.emailFailed')
      return
    }
    notify.successKey('canvas.share.emailSent')
    email.value = ''
    emit('sent')
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <form
    class="share-email"
    @submit.prevent="sendInvite"
  >
    <label class="share-email__label">
      <I18nText k="canvas.share.emailTo" />
      <input
        v-model="email"
        class="share-email__input"
        type="email"
        autocomplete="email"
        :placeholder="t('canvas.share.emailPlaceholder')"
        :disabled="sending"
      />
    </label>
    <button
      type="submit"
      class="share-email__send"
      :disabled="sending"
    >
      <I18nText k="canvas.share.emailSend" />
    </button>
  </form>
</template>

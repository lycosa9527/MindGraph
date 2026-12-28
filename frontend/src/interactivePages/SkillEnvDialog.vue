<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'

import { X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { authFetch } from '@/utils/api'

const props = defineProps<{ missing: string[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { t } = useLanguage()
const dialog = ref<HTMLDialogElement>()
const busy = ref(false)
const error = ref('')
const values = reactive<Record<string, string>>({})

watch(
  () => props.missing,
  (names) => {
    for (const name of names) values[name] ??= ''
  },
  { immediate: true }
)
onMounted(() => dialog.value?.showModal())

async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const response = await authFetch('/api/teaching-workspace/skill-env', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ values: { ...values } }),
    })
    if (!response.ok) throw new Error('save')
    emit('saved')
  } catch {
    error.value = t('canvas.web.loadFailed')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog
    ref="dialog"
    class="picker"
    :aria-label="t('canvas.web.skillEnvTitle')"
    @cancel.prevent="emit('close')"
    @keydown.stop
  >
    <header>
      <strong><I18nText k="canvas.web.skillEnvTitle" /></strong>
      <button
        class="close"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X :size="18" />
      </button>
    </header>
    <p><I18nText k="canvas.web.skillEnvHint" /></p>
    <form @submit.prevent="save">
      <label
        v-for="name in missing"
        :key="name"
      >
        <span>{{ name }}</span>
        <input
          v-model="values[name]"
          type="password"
          autocomplete="off"
          :disabled="busy"
          maxlength="4096"
        />
      </label>
      <p
        v-if="error"
        role="alert"
      >
        {{ error }}
      </p>
      <button
        class="primary"
        :disabled="busy || missing.some((name) => !values[name]?.trim())"
      >
        <I18nText k="canvas.web.skillEnvSave" />
      </button>
    </form>
  </dialog>
</template>

<style scoped src="./workspaceDialog.css"></style>

<style scoped>
.picker {
  width: min(440px, calc(100vw - 32px));
}
form,
label {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
label {
  gap: 6px;
  font-weight: 600;
}
</style>

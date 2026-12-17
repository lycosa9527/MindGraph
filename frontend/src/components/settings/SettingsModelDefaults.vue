<script setup lang="ts">
/**
 * System chat, speech to text, and text to speech for this account.
 * Embedding and rerank are not listed.
 */
import { computed } from 'vue'

import SettingsModelCombo from '@/components/settings/SettingsModelCombo.vue'
import { useLanguage } from '@/composables'
import { personalModelKind } from '@/config/personalLlmChatModels'

const modelName = defineModel<string>({ required: true })
const speechIn = defineModel<string>('speechIn', { required: true })
const speechOut = defineModel<string>('speechOut', { required: true })

const props = defineProps<{
  models: string[]
  invalid: boolean
  errorKey: string
  placeholder: string
  systemLabelKey: string
  listing: boolean
  busy: boolean
}>()

const emit = defineEmits<{
  blur: []
  fetch: []
}>()

const { t } = useLanguage()

const chatModels = computed(() => props.models.filter((id) => personalModelKind(id) === 'chat'))
const asrModels = computed(() => props.models.filter((id) => personalModelKind(id) === 'asr'))
const ttsModels = computed(() => props.models.filter((id) => personalModelKind(id) === 'tts'))
const speechPlaceholder = computed(() => t('settings.models.speechPlaceholder'))
</script>

<template>
  <div class="model-defaults">
    <div class="model-defaults__row">
      <span class="language-settings-swiss__kicker">
        <I18nText :k="systemLabelKey" />
      </span>
      <div class="model-defaults__line">
        <SettingsModelCombo
          v-model="modelName"
          :options="chatModels"
          :invalid="invalid"
          :placeholder="placeholder"
          @blur="emit('blur')"
        />
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary shrink-0"
          :disabled="listing || busy"
          @click="emit('fetch')"
        >
          <I18nText k="settings.models.fetchModels" />
        </button>
      </div>
      <p
        v-if="errorKey"
        class="model-defaults__error"
      >
        <I18nText :k="errorKey" />
      </p>
    </div>

    <div class="model-defaults__row">
      <span class="language-settings-swiss__kicker">
        <I18nText k="settings.models.speechIn" />
      </span>
      <SettingsModelCombo
        v-model="speechIn"
        :options="asrModels"
        :placeholder="speechPlaceholder"
      />
    </div>

    <div class="model-defaults__row">
      <span class="language-settings-swiss__kicker">
        <I18nText k="settings.models.speechOut" />
      </span>
      <SettingsModelCombo
        v-model="speechOut"
        :options="ttsModels"
        :placeholder="speechPlaceholder"
      />
    </div>
  </div>
</template>

<style scoped>
.model-defaults {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.model-defaults__row {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.model-defaults__line {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
}

.model-defaults__error {
  margin: 0;
  color: #dc2626;
  font-size: 0.75rem;
}
</style>

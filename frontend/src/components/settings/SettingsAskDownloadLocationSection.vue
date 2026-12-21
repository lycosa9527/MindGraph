<script setup lang="ts">
/**
 * Account-tab toggle: ask where to save each canvas export on this device.
 */
import { computed } from 'vue'

import { ElSwitch } from 'element-plus'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import '@/styles/settings-language-swiss.css'
import { askDownloadLocation, writeAskDownloadLocation } from '@/utils/askDownloadLocationPref'
import { clientShellLock } from '@/utils/clientShellLock'
import { canAskDownloadLocation } from '@/utils/exportSavePicker'

const { t } = useLanguage()
const pickerAvailable = computed(() => {
  void clientShellLock.value
  return canAskDownloadLocation()
})

function onToggle(value: string | number | boolean): void {
  writeAskDownloadLocation(value === true)
}
</script>

<template>
  <section>
    <div class="language-settings-swiss__kicker">
      <I18nText k="auth.askDownloadLocation" />
    </div>
    <div class="ask-download-location-row">
      <I18nText k="auth.askDownloadLocationToggle" />
      <ElSwitch
        :model-value="askDownloadLocation"
        :disabled="!pickerAvailable"
        :aria-label="t('auth.askDownloadLocationToggle')"
        @change="onToggle"
      />
    </div>
    <p class="language-settings-swiss__hint">
      <I18nText
        :k="
          pickerAvailable ? 'auth.askDownloadLocationHint' : 'auth.askDownloadLocationUnsupported'
        "
      />
    </p>
  </section>
</template>

<style scoped>
.ask-download-location-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  min-height: 2.25rem;
  color: var(--lang-settings-body, #44403c);
  font-size: 0.8125rem;
  line-height: 1.45;
}
</style>

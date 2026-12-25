<script setup lang="ts">
import { computed, onBeforeMount, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import { Save } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import CertificatePreview from '@/components/trainingCenter/CertificatePreview.vue'
import CertificateTemplates from '@/components/trainingCenter/CertificateTemplates.vue'
import IssuedCertificates from '@/components/trainingCenter/IssuedCertificates.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterSettings,
  type CertificateDesign,
  fetchTrainingSettings,
  saveTrainingSettings,
} from '@/utils/trainingCenterApi'

const { t } = useLanguage()
const notify = useNotifications()
const settings = ref<CenterSettings>()
const original = ref<CenterSettings>()
const loading = ref(true)
const saving = ref(false)
const prefix = computed(() => settings.value?.serial_prefix.trim().toUpperCase() ?? '')
const validPrefix = computed(
  () => prefix.value.length <= 8 && /^[A-Z](?:[A-Z0-9]|-[A-Z0-9])+$/.test(prefix.value)
)
const design = computed<CertificateDesign | null>(() => {
  const title = settings.value?.certificate_title.trim()
  const issuer = settings.value?.issuer_name.trim()
  if (!settings.value || !title || !issuer || !validPrefix.value) return null
  return {
    certificate_title: title,
    issuer_name: issuer,
    template_id: settings.value.template_id,
    serial_prefix: prefix.value,
  }
})
const dirty = computed(() => {
  const current = settings.value
  const saved = original.value
  return (
    !!current &&
    !!saved &&
    (current.certificate_title.trim() !== saved.certificate_title ||
      current.issuer_name.trim() !== saved.issuer_name ||
      current.template_id !== saved.template_id ||
      prefix.value !== saved.serial_prefix ||
      current.watch_percent !== saved.watch_percent)
  )
})
const valid = computed(() => {
  const current = settings.value
  return (
    !!current &&
    !!design.value &&
    Number.isInteger(current.watch_percent) &&
    current.watch_percent >= 50 &&
    current.watch_percent <= 100
  )
})

async function load() {
  loading.value = true
  try {
    original.value = await fetchTrainingSettings()
    settings.value = { ...original.value }
  } catch {
    settings.value = undefined
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!settings.value || !design.value || !dirty.value || !valid.value || saving.value) return
  const next = {
    ...design.value,
    watch_percent: settings.value.watch_percent,
  }
  saving.value = true
  try {
    await saveTrainingSettings(next)
    original.value = next
    settings.value = { ...next }
    notify.successKey('trainingCenter.saved')
  } catch {
    notify.errorKey('trainingCenter.certificateSettingsFailed')
  } finally {
    saving.value = false
  }
}

onBeforeRouteLeave(
  () => !saving.value && (!dirty.value || window.confirm(t('trainingCenter.leaveSettings')))
)
useEventListener(window, 'beforeunload', (event) => {
  if (dirty.value || saving.value) event.preventDefault()
})
onBeforeMount(load)
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      data-theme="Udacity"
    >
      <div class="course-shell">
        <header class="course-heading">
          <h1><I18nText k="trainingCenter.certificateManage" /></h1>
          <p><I18nText k="trainingCenter.certificateManageIntro" /></p>
        </header>
        <div
          v-if="loading"
          class="course-panel course-notice"
          role="status"
        >
          <I18nText k="certification.loading" />
        </div>
        <div
          v-else-if="!settings"
          class="course-panel course-notice"
          role="alert"
        >
          <I18nText k="trainingCenter.loadFailed" />
          <button
            type="button"
            class="course-action"
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <template v-else>
          <section class="course-panel settings">
            <form @submit.prevent="save">
              <h2><I18nText k="trainingCenter.settingsTitle" /></h2>
              <fieldset :disabled="saving">
                <CertificateTemplates v-model="settings.template_id" />
                <label>
                  <I18nText k="trainingCenter.certificateName" />
                  <input
                    v-model="settings.certificate_title"
                    class="course-input"
                    required
                    maxlength="80"
                  />
                </label>
                <label>
                  <I18nText k="trainingCenter.issuer" />
                  <input
                    v-model="settings.issuer_name"
                    class="course-input"
                    required
                    maxlength="80"
                  />
                </label>
                <label>
                  <I18nText k="trainingCenter.serialPrefix" />
                  <span
                    class="serial"
                    dir="ltr"
                  >
                    <input
                      v-model="settings.serial_prefix"
                      class="course-input"
                      name="serial-prefix"
                      required
                      maxlength="8"
                      autocapitalize="characters"
                      autocomplete="off"
                      spellcheck="false"
                      :aria-invalid="!validPrefix"
                      aria-describedby="serial-hint"
                    />
                    <span aria-hidden="true">-XXXX-XXXX-XXXXX</span>
                  </span>
                </label>
                <p
                  id="serial-hint"
                  :class="{ invalid: !validPrefix }"
                >
                  <I18nText k="trainingCenter.serialHint" />
                </p>
                <label>
                  <I18nText k="trainingCenter.watchPercent" />
                  <span class="threshold">
                    <input
                      v-model.number="settings.watch_percent"
                      type="number"
                      class="course-input"
                      required
                      min="50"
                      max="100"
                      step="1"
                      aria-describedby="percent-hint"
                    />
                    %
                  </span>
                </label>
                <p id="percent-hint"><I18nText k="trainingCenter.desk.threshold" /></p>
              </fieldset>
              <button
                type="submit"
                class="course-action"
                :disabled="!dirty || !valid || saving"
              >
                <Save :size="16" /><I18nText
                  :k="saving ? 'certification.loading' : 'trainingCenter.save'"
                />
              </button>
            </form>
            <CertificatePreview :design="design" />
          </section>
        </template>
        <IssuedCertificates />
      </div>
    </div>
  </div>
</template>

<style scoped>
.settings {
  padding: clamp(18px, 3cqi, 32px);
  display: grid;
  grid-template-columns: minmax(320px, 0.85fr) minmax(0, 1.3fr);
  gap: clamp(20px, 3cqi, 42px);
  align-items: start;
  margin-bottom: 22px;
}
h2 {
  margin: 0;
  font-size: 18px;
}
fieldset {
  display: grid;
  min-width: 0;
  margin: 18px 0;
  padding: 0;
  border: 0;
  gap: 16px;
}
label {
  display: grid;
  gap: 7px;
  font-weight: 600;
}
.threshold {
  display: flex;
  align-items: center;
  gap: 8px;
}
.threshold input {
  width: 95px;
}
p {
  margin: 0;
  color: var(--muted);
}
fieldset p {
  margin-top: -8px;
  font-size: 13px;
}
.serial {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-family: ui-monospace, monospace;
  color: var(--muted);
}
.serial input {
  max-width: 12ch;
  text-transform: uppercase;
}
.invalid {
  color: #aa3818;
}
@container (max-width: 760px) {
  .settings {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>

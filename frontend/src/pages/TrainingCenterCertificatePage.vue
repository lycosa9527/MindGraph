<script setup lang="ts">
import { onMounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CertificateStatus,
  downloadCertificatePdf,
  fetchCertificateStatus,
} from '@/utils/trainingCenterApi'

const notify = useNotifications()
const status = ref<CertificateStatus | null>(null)
const loading = ref(true)
const busy = ref(false)

async function load(): Promise<void> {
  loading.value = true
  try {
    status.value = await fetchCertificateStatus()
  } catch {
    notify.errorKey('trainingCenter.loadFailed')
  } finally {
    loading.value = false
  }
}

async function download(): Promise<void> {
  busy.value = true
  try {
    const blob = await downloadCertificatePdf()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'certificate.pdf'
    link.click()
    URL.revokeObjectURL(url)
  } catch {
    notify.errorKey('trainingCenter.notReady')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="center-page">
    <h1><I18nText k="trainingCenter.certificateTitle" /></h1>
    <p><I18nText k="trainingCenter.certificateIntro" /></p>
    <p v-if="loading"><I18nText k="certification.loading" /></p>
    <template v-else-if="status">
      <p>
        <I18nText k="trainingCenter.hoursLabel" />
        <I18nText
          k="trainingCenter.progress"
          :params="{ done: status.lesson_done, total: status.lesson_total }"
        />
        —
        <I18nText
          :k="status.hours_ready ? 'trainingCenter.hoursDone' : 'trainingCenter.hoursNeeded'"
        />
      </p>
      <p>
        <I18nText k="trainingCenter.examLabel" />
        —
        <I18nText
          :k="status.exam_passed ? 'trainingCenter.examPassed' : 'trainingCenter.examNeeded'"
        />
      </p>
      <p v-if="status.certificate_number">
        <I18nText
          k="certification.certNumber"
          :params="{ n: status.certificate_number }"
        />
      </p>
      <button
        type="button"
        :disabled="busy || !status.ready"
        @click="download"
      >
        <I18nText k="trainingCenter.download" />
      </button>
    </template>
  </div>
</template>

<style scoped>
.center-page {
  height: 100%;
  overflow: auto;
  padding: 24px;
  background: #fafaf9;
}

.center-page h1 {
  margin: 0 0 8px;
  font-size: 22px;
}

.center-page p {
  margin: 0 0 12px;
  max-width: 40rem;
}
</style>

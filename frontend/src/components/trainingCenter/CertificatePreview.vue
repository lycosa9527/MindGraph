<script setup lang="ts">
import { ref, watch } from 'vue'

import { Download, Maximize2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { type CertificateDesign, previewCertificate } from '@/utils/trainingCenterApi'

const props = defineProps<{ design: CertificateDesign | null }>()
const { t } = useLanguage()
const notify = useNotifications()
const dialog = ref<HTMLDialogElement>()
const url = ref('')
const failed = ref(false)
const retry = ref(0)
const downloading = ref(false)
let request: AbortController | undefined

watch(
  [() => props.design, retry],
  ([design], _, cleanup) => {
    url.value = ''
    failed.value = false
    if (!design) return
    const controller = new AbortController()
    request = controller
    const timer = window.setTimeout(async () => {
      try {
        const image = await previewCertificate(design, 'jpeg', controller.signal)
        if (!controller.signal.aborted) url.value = URL.createObjectURL(image)
      } catch {
        if (!controller.signal.aborted) failed.value = true
      }
    }, 450)
    cleanup(() => {
      controller.abort()
      window.clearTimeout(timer)
      if (url.value) URL.revokeObjectURL(url.value)
      downloading.value = false
    })
  },
  { immediate: true }
)

async function download() {
  const design = props.design
  const signal = request?.signal
  if (!design || !signal || !url.value || downloading.value) return
  downloading.value = true
  try {
    const pdf = await previewCertificate(design, 'pdf', signal)
    if (signal.aborted) return
    const link = document.createElement('a')
    link.href = URL.createObjectURL(pdf)
    link.download = `MindSchool-${design.serial_prefix}-${design.template_id}-sample.pdf`
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  } catch {
    if (!signal.aborted) notify.errorKey('trainingCenter.certificateDownloadFailed')
  } finally {
    if (!signal.aborted) downloading.value = false
  }
}
</script>

<template>
  <figure>
    <header>
      <h2><I18nText k="trainingCenter.certificatePreview" /></h2>
      <button
        type="button"
        :disabled="!url || downloading"
        @click="download"
      >
        <Download :size="16" />
        <I18nText :k="downloading ? 'certification.loading' : 'trainingCenter.samplePdf'" />
      </button>
    </header>
    <div class="stage">
      <button
        v-if="url"
        type="button"
        class="enlarge"
        :aria-label="t('trainingCenter.enlargeSample')"
        @click="dialog?.showModal()"
      >
        <img
          :src="url"
          :alt="t('trainingCenter.certificatePreview')"
        />
        <Maximize2 :size="32" />
      </button>
      <div
        v-else-if="failed"
        role="alert"
      >
        <I18nText k="trainingCenter.sampleFailed" />
        <button
          type="button"
          @click="retry++"
        >
          <I18nText k="trainingCenter.retry" />
        </button>
      </div>
      <span
        v-else
        role="status"
      >
        <I18nText
          :k="design ? 'certification.loading' : 'trainingCenter.sampleMissing'"
          align="center"
        />
      </span>
    </div>
    <figcaption>
      <I18nText k="trainingCenter.sampleNotice" />
    </figcaption>
    <dialog
      ref="dialog"
      :aria-label="t('trainingCenter.certificatePreview')"
    >
      <button
        type="button"
        :aria-label="t('common.close')"
        @click="dialog?.close()"
      >
        <X :size="20" />
      </button>
      <img
        v-if="url"
        :src="url"
        :alt="t('trainingCenter.certificatePreview')"
      />
    </dialog>
  </figure>
</template>

<style scoped>
figure {
  min-width: 0;
  display: grid;
  margin: 0;
  gap: 16px;
  color: var(--muted);
}
header,
button {
  display: flex;
  align-items: center;
  gap: 8px;
}
header {
  flex-wrap: wrap;
  justify-content: space-between;
}
h2 {
  font-size: 18px;
  margin: 0;
  color: #152440;
}
button {
  border: 0;
  color: var(--accent);
  background: transparent;
  padding: 0;
  font: inherit;
  font-weight: 600;
}
button:disabled {
  opacity: 0.5;
}
.stage {
  aspect-ratio: 1.414;
  border-radius: 14px;
  background: #edf2fa;
  padding: 4%;
  display: grid;
  place-items: center;
}
.stage [role='alert'] {
  display: grid;
  justify-items: center;
  gap: 16px;
}
.enlarge {
  position: relative;
  width: 100%;
  box-shadow: 0 8px 18px #233d622b;
}
.enlarge svg,
dialog button {
  position: absolute;
  right: 10px;
  top: 10px;
  padding: 7px;
  border-radius: 8px;
  color: white;
  background: #142f4ecc;
}
img {
  display: block;
  width: 100%;
}
figcaption {
  font-size: 13px;
}
dialog {
  padding: 0;
  border: none;
  border-radius: 10px;
  margin: auto;
  width: min(94vw, 126dvh, 1754px);
}
dialog::backdrop {
  background: #0c1b34ae;
}
</style>

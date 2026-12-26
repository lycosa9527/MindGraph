<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Download,
  LockKeyhole,
  ShieldCheck,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import ProgressRing from '@/components/trainingCenter/ProgressRing.vue'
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

const percent = computed(() => {
  const current = status.value
  if (!current || current.lesson_total <= 0) return 0
  return Math.floor((current.lesson_done / current.lesson_total) * 100)
})

async function load(): Promise<void> {
  loading.value = true
  try {
    status.value = await fetchCertificateStatus()
  } catch {
    status.value = null
  } finally {
    loading.value = false
  }
}

async function download(): Promise<void> {
  if (busy.value || !status.value?.ready) return
  busy.value = true
  try {
    const blob = await downloadCertificatePdf()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${status.value.certificate_number || 'certificate'}.pdf`
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (error) {
    if (error instanceof Error && error.message === 'not_ready') {
      notify.errorKey('trainingCenter.notReady')
      await load()
    } else notify.errorKey('trainingCenter.certificateDownloadFailed')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      data-theme="Udacity"
    >
      <div class="course-shell">
        <header class="course-heading">
          <h1><I18nText k="trainingCenter.certificateTitle" /></h1>
        </header>
        <div
          v-if="loading"
          class="course-panel course-notice"
          role="status"
        >
          <I18nText k="certification.loading" />
        </div>
        <div
          v-else-if="!status"
          class="course-panel course-notice"
          role="alert"
        >
          <I18nText k="trainingCenter.loadFailed" />
          <button
            class="course-action"
            type="button"
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <section
          v-else
          class="course-panel certificate"
        >
          <div class="requirements">
            <h2>
              <I18nText
                :k="
                  status.ready
                    ? 'trainingCenter.certificateReady'
                    : 'trainingCenter.certificateSteps'
                "
              />
            </h2>
            <p v-if="!status.ready"><I18nText k="trainingCenter.certificateIntro" /></p>
            <RouterLink
              class="requirement"
              to="/certification/courses"
            >
              <ProgressRing :percent="percent" />
              <div>
                <h3><I18nText k="trainingCenter.coursesTitle" /></h3>
                <span class="count"
                  ><I18nText
                    k="trainingCenter.progress"
                    :params="{ done: status.lesson_done, total: status.lesson_total }"
                /></span>
              </div>
              <CheckCircle2
                v-if="status.hours_ready"
                class="success"
                :size="21"
              />
              <ArrowRight
                v-else
                :size="19"
              />
            </RouterLink>
            <RouterLink
              class="requirement"
              to="/certification"
            >
              <span
                class="exam-icon"
                :class="{ done: status.exam_passed }"
                ><ClipboardCheck :size="28"
              /></span>
              <div>
                <h3><I18nText k="trainingCenter.examLabel" /></h3>
                <span :class="status.exam_passed ? 'success' : 'count'">
                  <I18nText
                    :k="
                      status.exam_passed ? 'trainingCenter.examPassed' : 'trainingCenter.examNeeded'
                    "
                  />
                </span>
              </div>
              <CheckCircle2
                v-if="status.exam_passed"
                class="success"
                :size="21"
              />
              <ArrowRight
                v-else
                :size="19"
              />
            </RouterLink>
          </div>
          <div class="award">
            <Award
              :size="64"
              :stroke-width="1.35"
            />
            <h2>
              {{ status.holder_name || '' }}
              <I18nText
                v-if="!status.holder_name"
                k="certification.myCerts"
              />
            </h2>
            <span
              v-if="status.certificate_number"
              class="number"
            >
              <I18nText
                k="certification.certNumber"
                :params="{ n: status.certificate_number }"
              />
            </span>
            <button
              type="button"
              class="course-action"
              :disabled="busy || !status.ready"
              @click="download"
            >
              <Download
                v-if="status.ready"
                :size="17"
              /><LockKeyhole
                v-else
                :size="17"
              />
              <I18nText :k="busy ? 'certification.loading' : 'trainingCenter.download'" />
            </button>
            <RouterLink
              v-if="status.certificate_number"
              class="verify"
              :to="{ name: 'CertificateVerify', params: { number: status.certificate_number } }"
            >
              <ShieldCheck :size="16" /><I18nText k="certification.verifyTitle" />
            </RouterLink>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.certificate {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr);
  padding: clamp(16px, 3cqi, 36px);
  gap: clamp(22px, 4cqi, 56px);
}
.requirements {
  align-self: center;
}
h2,
h3,
p {
  margin: 0;
}
h2 {
  font-size: clamp(21px, 2.5cqi, 28px);
}
h3 {
  font-size: 17px;
  margin-bottom: 4px;
}
p,
.count {
  color: var(--muted);
}
p {
  margin-top: 8px;
  line-height: 1.7;
}
.requirement {
  display: grid;
  align-items: center;
  grid-template-columns: auto minmax(0, 1fr) auto;
  text-decoration: none;
  gap: 16px;
  margin-top: 16px;
  padding: 16px;
  color: inherit;
  border-radius: 14px;
  border: 1px solid var(--line);
}
.requirement:hover {
  background: #f6f9ff;
  border-color: #9cb8f3;
}
.exam-icon {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  border-radius: 50%;
  background: #eef4ff;
  color: var(--accent);
  margin: 4px;
}
.success,
.done {
  color: #087650;
}
.done {
  background: #e5f7ef;
}
.award {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  padding: 42px 20px;
  background: radial-gradient(circle at 85% 0%, #3770d6, transparent 65%), #12326f;
  outline: 1px solid #ffffff40;
  outline-offset: -10px;
  color: white;
  text-align: center;
}
.award > svg {
  color: #ffda94;
}
.award .course-action {
  margin-top: 16px;
}
.award .course-action:enabled {
  background: white;
  color: #174bb7;
}
.award .course-action:enabled:hover {
  background: #e8f1ff;
}
.number {
  color: #dae8ff;
  font-variant-numeric: tabular-nums;
}
.verify {
  display: flex;
  gap: 6px;
  align-items: center;
  color: white;
}
@container (max-width: 740px) {
  .certificate {
    grid-template-columns: minmax(0, 1fr);
  }
  .requirement {
    gap: 10px;
    padding: 12px 8px;
  }
}
</style>

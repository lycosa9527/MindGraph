<script setup lang="ts">
/**
 * Public certificate check. No login, no score.
 */
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { Search, ShieldCheck, ShieldX } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { type CertVerify, certificateDate, verifyCertificate } from '@/utils/certificationApi'

const route = useRoute()
const { t } = useLanguage()
const query = ref('')
const found = ref<CertVerify | null>(null)
const failure = ref('')
const loading = ref(false)
const sample = ref(false)
let revision = 0

async function lookup(number: string): Promise<void> {
  const trimmed = number.trim()
  const ticket = ++revision
  sample.value = trimmed === 'sample'
  found.value = null
  failure.value = ''
  loading.value = !!trimmed && !sample.value
  if (!loading.value) return
  try {
    const record = await verifyCertificate(trimmed)
    if (ticket === revision) found.value = record
  } catch (error) {
    if (ticket === revision)
      failure.value =
        error instanceof Error && error.message === 'not_found'
          ? 'certification.verifyMissing'
          : 'certification.verifyUnavailable'
  } finally {
    if (ticket === revision) loading.value = false
  }
}

watch(
  () => route.params.number,
  (param) => {
    const number = typeof param === 'string' ? param : ''
    query.value = number === 'sample' ? '' : number
    void lookup(number)
  },
  { immediate: true }
)
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      data-theme="Udacity"
    >
      <div class="course-shell">
        <section class="course-panel lookup">
          <header class="course-heading">
            <h1><I18nText k="certification.verifyTitle" /></h1>
            <p
              v-if="sample"
              class="sample"
              role="status"
            >
              <I18nText k="certification.verifySample" />
            </p>
            <p><I18nText k="certification.verifyPrompt" /></p>
          </header>
          <form @submit.prevent="lookup(query)">
            <input
              v-model="query"
              class="course-input"
              :aria-label="t('certification.verifyPrompt')"
              maxlength="40"
              required
              type="text"
              autocomplete="off"
              spellcheck="false"
            />
            <button
              type="submit"
              class="course-action"
              :disabled="!query.trim() || loading"
            >
              <Search :size="17" />
              <I18nText k="certification.verifyLookup" />
            </button>
          </form>
          <p
            v-if="loading"
            role="status"
          >
            <I18nText k="certification.loading" />
          </p>
          <section
            v-else-if="found"
            class="cert-card"
            :class="{ revoked: found.status !== 'active' }"
            role="status"
          >
            <h2>
              <ShieldCheck
                v-if="found.status === 'active'"
                :size="23"
              />
              <ShieldX
                v-else
                :size="23"
              />
              <I18nText
                :k="
                  found.status === 'active'
                    ? 'certification.verifyActive'
                    : 'certification.verifyRevoked'
                "
              />
            </h2>
            <strong>{{ found.number }}</strong>
            <p v-if="found.certificate_title">{{ found.certificate_title }}</p>
            <p v-if="found.issuer_name">
              <I18nText k="trainingCenter.issuer" /> · {{ found.issuer_name }}
            </p>
            <p>
              <I18nText
                k="certification.verifyName"
                :params="{ n: found.holder_name }"
              />
            </p>
            <p>
              <I18nText
                k="certification.verifyTrack"
                :params="{ n: found.title }"
              />
            </p>
            <p>
              <I18nText
                k="certification.verifyIssued"
                :params="{ n: certificateDate(found.issued_at) }"
              />
            </p>
          </section>
          <p
            v-else-if="failure"
            role="alert"
          >
            <I18nText :k="failure" />
          </p>
        </section>
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.lookup {
  margin: 4cqi auto;
  padding: clamp(18px, 4cqi, 40px);
  max-width: 630px;
}
form {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
input {
  flex: 1 1 180px;
}
.lookup .sample {
  padding: 12px 16px;
  background: #fff5df;
  color: #854509;
  border-radius: 10px;
}
.cert-card {
  margin-top: 24px;
  border-radius: 14px;
  background: #effaf6;
  padding: 24px;
}
h2 {
  display: flex;
  gap: 8px;
  align-items: center;
  color: #087650;
  margin: 0 0 14px;
  font-size: 18px;
}
p {
  margin: 12px 0 0;
}
.revoked {
  background: #fff3f1;
}
.revoked h2,
[role='alert'] {
  color: #ae2534;
}
</style>

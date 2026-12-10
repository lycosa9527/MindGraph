<script setup lang="ts">
/**
 * Public certificate check. No login, no score.
 */
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import { type CertVerify, verifyCertificate } from '@/utils/certificationApi'

const route = useRoute()
const query = ref('')
const found = ref<CertVerify | null>(null)
const missing = ref(false)
const loading = ref(false)

async function lookup(number: string): Promise<void> {
  const trimmed = number.trim()
  found.value = null
  missing.value = false
  if (!trimmed) return
  loading.value = true
  try {
    found.value = await verifyCertificate(trimmed)
  } catch {
    missing.value = true
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  const param = route.params.number
  if (typeof param === 'string' && param) {
    query.value = param
    void lookup(param)
  }
})

watch(
  () => route.params.number,
  (param) => {
    if (typeof param === 'string' && param && param !== query.value) {
      query.value = param
      void lookup(param)
    }
  }
)
</script>

<template>
  <div class="cert-page">
    <h1><I18nText k="certification.verifyTitle" /></h1>
    <p><I18nText k="certification.verifyPrompt" /></p>
    <form @submit.prevent="lookup(query)">
      <input
        v-model="query"
        type="text"
        autocomplete="off"
        spellcheck="false"
      />
      <button type="submit">
        <I18nText k="certification.verifyLookup" />
      </button>
    </form>
    <p v-if="loading"><I18nText k="certification.loading" /></p>
    <section
      v-else-if="found"
      class="cert-card"
    >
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
          :params="{ n: found.issued_at.slice(0, 10) }"
        />
      </p>
      <p>
        <I18nText
          :k="
            found.status === 'active' ? 'certification.verifyActive' : 'certification.verifyRevoked'
          "
        />
      </p>
      <p>{{ found.number }}</p>
    </section>
    <p v-else-if="missing"><I18nText k="certification.verifyMissing" /></p>
  </div>
</template>

<style scoped>
.cert-page {
  height: 100%;
  overflow: auto;
  padding: 24px;
  background: #fafaf9;
}

.cert-page h1 {
  margin: 0 0 8px;
  font-size: 22px;
}

.cert-page form {
  display: flex;
  gap: 8px;
  max-width: 32rem;
  margin-bottom: 16px;
}

.cert-page input {
  flex: 1;
  border: 1px solid #e7e5e4;
  border-radius: 8px;
  padding: 8px;
}

.cert-card {
  background: #fff;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  padding: 12px;
  max-width: 32rem;
}

.cert-page button {
  border: 1px solid #e7e5e4;
  background: #fff;
  border-radius: 8px;
  padding: 8px 12px;
  cursor: pointer;
}
</style>

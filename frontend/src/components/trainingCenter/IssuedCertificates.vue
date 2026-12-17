<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { ChevronLeft, ChevronRight, Search } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CertVerify,
  type CertificateRecords,
  certificateDate,
  fetchCertificateRecords,
  revokeCertificate,
} from '@/utils/certificationApi'

const { t } = useLanguage()
const notify = useNotifications()
const limit = 20
const query = ref('')
const filter = ref('')
const page = ref(1)
const records = ref<CertificateRecords>()
const pages = computed(() => Math.max(1, Math.ceil((records.value?.total ?? 0) / limit)))
const loading = ref(true)
const revoking = ref('')
const busy = computed(() => loading.value || !!revoking.value)

async function load(target: number) {
  loading.value = true
  page.value = target
  try {
    records.value = await fetchCertificateRecords(filter.value, (target - 1) * limit, limit)
  } catch {
    records.value = undefined
  } finally {
    loading.value = false
  }
}

function search() {
  if (busy.value) return
  filter.value = query.value.trim()
  void load(1)
}

async function revoke(item: CertVerify) {
  if (busy.value || item.status !== 'active') return
  if (
    !window.confirm(
      t('trainingCenter.certificateConfirm', { name: item.holder_name, number: item.number })
    )
  )
    return
  revoking.value = item.number
  try {
    await revokeCertificate(item.number)
    item.status = 'revoked'
    notify.successKey('trainingCenter.certificateRevoked')
  } catch {
    notify.errorKey('trainingCenter.certificateRevokeFailed')
    await load(page.value)
  } finally {
    revoking.value = ''
  }
}

onMounted(() => load(1))
</script>

<template>
  <section
    class="course-panel records"
    :aria-busy="busy"
  >
    <header>
      <h2><I18nText k="trainingCenter.certificateRecords" /></h2>
      <form
        role="search"
        @submit.prevent="search"
      >
        <input
          v-model="query"
          class="course-input"
          type="search"
          maxlength="100"
          :aria-label="t('trainingCenter.certificateSearch')"
          :placeholder="t('trainingCenter.certificateSearch')"
        />
        <button
          type="submit"
          class="course-action"
          :disabled="busy"
        >
          <Search :size="16" /><I18nText k="trainingCenter.certificateSearchAction" />
        </button>
      </form>
    </header>
    <div
      v-if="loading"
      class="course-notice"
      role="status"
    >
      <I18nText k="certification.loading" />
    </div>
    <div
      v-else-if="!records"
      role="alert"
      class="course-notice"
    >
      <I18nText k="trainingCenter.certificateListFailed" />
      <button
        type="button"
        class="course-action"
        @click="load(page)"
      >
        <I18nText k="trainingCenter.retry" />
      </button>
    </div>
    <template v-else>
      <ol v-if="records.items.length">
        <li
          v-for="item in records.items"
          :key="item.number"
        >
          <div>
            <strong>{{ item.holder_name }}</strong>
            <p>{{ item.certificate_title || item.title }}</p>
            <p v-if="item.issuer_name">{{ item.issuer_name }}</p>
          </div>
          <div>
            <RouterLink :to="{ name: 'CertificateVerify', params: { number: item.number } }">{{
              item.number
            }}</RouterLink>
            <p>
              <I18nText
                k="certification.verifyIssued"
                :params="{ n: certificateDate(item.issued_at) }"
              />
            </p>
          </div>
          <span
            class="state"
            :class="{ active: item.status === 'active' }"
          >
            <I18nText
              :k="
                item.status === 'active'
                  ? 'certification.verifyActive'
                  : 'certification.verifyRevoked'
              "
            />
          </span>
          <button
            v-if="item.status === 'active'"
            class="revoke"
            type="button"
            :disabled="busy"
            @click="revoke(item)"
          >
            <I18nText
              :k="
                revoking === item.number
                  ? 'certification.loading'
                  : 'trainingCenter.certificateRevoke'
              "
            />
          </button>
        </li>
      </ol>
      <div
        v-else
        class="course-notice"
        role="status"
      >
        <I18nText k="trainingCenter.certificateEmpty" />
      </div>
      <footer v-if="pages > 1 || page > 1">
        <I18nText
          k="trainingCenter.pageCount"
          :params="{ page, pages, total: records.total }"
        />
        <button
          type="button"
          :disabled="busy || page === 1"
          :aria-label="t('trainingCenter.prevPage')"
          @click="load(page - 1)"
        >
          <ChevronLeft :size="18" />
        </button>
        <button
          type="button"
          :disabled="busy || page >= pages"
          :aria-label="t('trainingCenter.nextPage')"
          @click="load(page + 1)"
        >
          <ChevronRight :size="18" />
        </button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.records {
  padding: clamp(16px, 3cqi, 32px);
}
header,
form,
footer {
  display: flex;
  align-items: center;
  gap: 10px;
}
header {
  justify-content: space-between;
  flex-wrap: wrap;
  margin-bottom: 18px;
}
form {
  width: min(100%, 410px);
}
form button {
  flex-shrink: 0;
}
h2 {
  font-size: 18px;
  margin: 0;
}
ol {
  margin: 0;
  padding: 0;
  list-style: none;
}
li {
  border-top: 1px solid var(--line);
  padding: 18px 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(84px, 0.4fr) minmax(92px, 0.45fr);
  gap: 14px;
  align-items: center;
}
p {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: 13px;
}
a {
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
.state {
  justify-self: start;
  border-radius: 20px;
  color: #56637a;
  background: #edf1f6;
  font-size: 13px;
  padding: 4px 10px;
}
.active {
  color: #066043;
  background: #e0f7ee;
}
.revoke {
  justify-self: end;
  padding: 9px 6px;
  background: none;
  color: #b32636;
  border: 0;
  font: inherit;
}
.revoke:hover {
  text-decoration: underline;
}
button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
footer {
  justify-content: flex-end;
  color: var(--muted);
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
footer button {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1px solid var(--line);
  background: white;
  color: inherit;
  border-radius: 9px;
}
@container (max-width: 760px) {
  li {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}
@container (max-width: 460px) {
  li > div {
    grid-column: 1 / -1;
  }
  form {
    flex-wrap: wrap;
  }
}
</style>

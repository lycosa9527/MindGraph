<script setup lang="ts">
/**
 * Author bank. Draw counts save only when the pool is large enough to shuffle.
 */
import { onMounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CertLibrary,
  type CertOverlap,
  addCertQuestion,
  fetchCertLibrary,
  fetchCertOverlap,
  retireCertQuestion,
  saveCertBlueprint,
} from '@/utils/certificationApi'

const notify = useNotifications()

const library = ref<CertLibrary | null>(null)
const overlap = ref<CertOverlap | null>(null)
const busy = ref(false)
const topic = ref('theory')
const familyKey = ref('')
const stemZh = ref('')
const stemEn = ref('')
const choiceZh = ref(['', '', '', ''])
const correctIndex = ref(0)
const passPercent = ref(80)
const minutes = ref(20)
const theoryCount = ref(3)
const platformCount = ref(2)

function explain(error: unknown): void {
  const code = error instanceof Error ? error.message : ''
  if (code === 'pool_too_small') {
    notify.errorKey('certification.poolShort')
    return
  }
  if (code === 'bad_question') {
    notify.errorKey('certification.badQuestion')
    return
  }
  notify.errorKey('certification.loadFailed')
}

async function load(): Promise<void> {
  try {
    library.value = await fetchCertLibrary()
    const exam = library.value.exam
    passPercent.value = exam.pass_percent
    minutes.value = Math.round(exam.time_limit_seconds / 60)
    theoryCount.value = exam.theory_count
    platformCount.value = exam.platform_count
  } catch (error) {
    explain(error)
  }
}

async function saveExam(): Promise<void> {
  busy.value = true
  try {
    await saveCertBlueprint({
      pass_percent: passPercent.value,
      time_limit_seconds: minutes.value * 60,
      theory_count: theoryCount.value,
      platform_count: platformCount.value,
    })
    notify.successKey('certification.saved')
    await load()
  } catch (error) {
    explain(error)
  } finally {
    busy.value = false
  }
}

async function add(): Promise<void> {
  busy.value = true
  try {
    await addCertQuestion({
      topic: topic.value,
      family_key: familyKey.value.trim(),
      stem_zh: stemZh.value.trim(),
      stem_en: stemEn.value.trim() || stemZh.value.trim(),
      choices: choiceZh.value.map((text) => ({ zh: text.trim(), en: text.trim() })),
      correct_index: correctIndex.value,
    })
    familyKey.value = ''
    stemZh.value = ''
    stemEn.value = ''
    choiceZh.value = ['', '', '', '']
    notify.successKey('certification.saved')
    await load()
  } catch (error) {
    explain(error)
  } finally {
    busy.value = false
  }
}

async function retire(questionId: string): Promise<void> {
  busy.value = true
  try {
    await retireCertQuestion(questionId)
    await load()
  } catch (error) {
    explain(error)
  } finally {
    busy.value = false
  }
}

async function sample(): Promise<void> {
  busy.value = true
  try {
    overlap.value = await fetchCertOverlap()
  } catch (error) {
    explain(error)
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="cert-page">
    <header>
      <h1><I18nText k="certification.libraryTitle" /></h1>
      <p><I18nText k="certification.libraryHint" /></p>
    </header>

    <section
      v-if="library"
      class="cert-card"
    >
      <p>{{ library.exam.title }}</p>
      <label>
        <I18nText k="certification.passMark" />
        <input
          v-model.number="passPercent"
          type="number"
          min="1"
          max="100"
        />
      </label>
      <label>
        <I18nText k="certification.minutes" />
        <input
          v-model.number="minutes"
          type="number"
          min="1"
          max="120"
        />
      </label>
      <label>
        <I18nText k="certification.drawTheory" />
        <input
          v-model.number="theoryCount"
          type="number"
          min="1"
          max="20"
        />
      </label>
      <label>
        <I18nText k="certification.drawPlatform" />
        <input
          v-model.number="platformCount"
          type="number"
          min="1"
          max="20"
        />
      </label>
      <button
        type="button"
        :disabled="busy"
        @click="saveExam"
      >
        <I18nText k="certification.saveBlueprint" />
      </button>
      <button
        type="button"
        :disabled="busy"
        @click="sample"
      >
        <I18nText k="certification.overlap" />
      </button>
      <p v-if="overlap">
        <I18nText
          k="certification.overlapResult"
          :params="{ n: overlap.max_shared, size: overlap.paper_size }"
        />
      </p>
    </section>

    <section class="cert-card">
      <h2><I18nText k="certification.addQuestion" /></h2>
      <label>
        <I18nText k="certification.topic" />
        <select v-model="topic">
          <option value="theory"><I18nText k="certification.topicTheory" /></option>
          <option value="platform"><I18nText k="certification.topicPlatform" /></option>
        </select>
      </label>
      <label>
        <I18nText k="certification.family" />
        <input
          v-model="familyKey"
          type="text"
          maxlength="40"
        />
      </label>
      <label>
        <I18nText k="certification.stemZh" />
        <input
          v-model="stemZh"
          type="text"
          maxlength="400"
        />
      </label>
      <label>
        <I18nText k="certification.stemEn" />
        <input
          v-model="stemEn"
          type="text"
          maxlength="400"
        />
      </label>
      <label
        v-for="(_choice, index) in choiceZh"
        :key="index"
      >
        <I18nText
          k="certification.choice"
          :params="{ n: index + 1 }"
        />
        <input
          v-model="choiceZh[index]"
          type="text"
          maxlength="200"
        />
        <input
          v-model="correctIndex"
          type="radio"
          :value="index"
          name="correct"
        />
        <I18nText k="certification.correct" />
      </label>
      <button
        type="button"
        :disabled="busy"
        @click="add"
      >
        <I18nText k="certification.addQuestion" />
      </button>
    </section>

    <ul>
      <li
        v-for="question in library?.questions ?? []"
        :key="question.id"
      >
        <div>
          <strong>{{ question.stem_zh }}</strong>
          <span>{{ question.topic }} · {{ question.family_key }} · {{ question.status }}</span>
        </div>
        <button
          v-if="question.status === 'active'"
          type="button"
          :disabled="busy"
          @click="retire(question.id)"
        >
          <I18nText k="certification.retire" />
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.cert-page {
  height: 100%;
  overflow: auto;
  padding: 24px;
  background: #fafaf9;
}

.cert-page h1,
.cert-page h2 {
  margin: 0 0 8px;
  font-size: 22px;
}

.cert-page h2 {
  font-size: 16px;
}

.cert-page p {
  margin: 0 0 12px;
  max-width: 40rem;
}

.cert-card,
.cert-page li {
  background: #fff;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  padding: 12px;
  max-width: 40rem;
  margin-bottom: 12px;
}

.cert-card label,
.cert-page li {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 8px 0;
}

.cert-page ul {
  list-style: none;
  margin: 0;
  padding: 0;
}

.cert-page li div {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
}

.cert-page button {
  border: 1px solid #e7e5e4;
  background: #fff;
  border-radius: 8px;
  padding: 8px 12px;
  cursor: pointer;
}

.cert-page input[type='text'],
.cert-page input[type='number'],
.cert-page select {
  border: 1px solid #e7e5e4;
  border-radius: 8px;
  padding: 6px 8px;
}
</style>

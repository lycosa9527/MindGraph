<script setup lang="ts">
import { onMounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { addCertQuestion } from '@/utils/certificationApi'

defineProps<{ errorKey: string }>()
const emit = defineEmits<{ save: [item: Parameters<typeof addCertQuestion>[0]]; cancel: [] }>()
const { t } = useLanguage()
const topic = ref('theory')
const family = ref('')
const zh = ref('')
const en = ref('')
const count = ref(4)
const choices = ref(Array.from({ length: 6 }, () => ({ zh: '', en: '' })))
const correct = ref<number | null>(null)
const invalid = ref(false)
const first = ref<HTMLSelectElement>()

onMounted(() => first.value?.focus())

function save(): void {
  const rows = choices.value.slice(0, count.value).map((row) => ({
    zh: row.zh.trim(),
    en: row.en.trim() || row.zh.trim(),
  }))
  const unique = (field: 'zh' | 'en') =>
    new Set(rows.map((row) => row[field].toLowerCase())).size === rows.length
  if (
    !family.value.trim() ||
    !zh.value.trim() ||
    rows.some((row) => !row.zh) ||
    !unique('zh') ||
    !unique('en') ||
    correct.value === null ||
    correct.value >= count.value
  ) {
    invalid.value = true
    return
  }
  invalid.value = false
  emit('save', {
    topic: topic.value,
    family_key: family.value.trim(),
    stem_zh: zh.value.trim(),
    stem_en: en.value.trim() || zh.value.trim(),
    choices: rows,
    correct_index: correct.value,
  })
}
</script>

<template>
  <form
    @submit.prevent="save"
    @input="invalid = false"
  >
    <h3><I18nText k="certification.addQuestion" /></h3>
    <p><I18nText k="certification.editorHint" /></p>
    <div class="pair">
      <label>
        <I18nText k="certification.topic" />
        <select
          ref="first"
          v-model="topic"
        >
          <option
            value="theory"
            v-text="t('certification.topicTheory')"
          />
          <option
            value="platform"
            v-text="t('certification.topicPlatform')"
          />
        </select>
      </label>
      <label>
        <I18nText k="certification.family" />
        <input
          v-model="family"
          type="text"
          required
          maxlength="40"
        />
      </label>
    </div>
    <label>
      <I18nText k="certification.stemZh" />
      <textarea
        v-model="zh"
        rows="2"
        required
        maxlength="400"
      />
    </label>
    <label>
      <I18nText k="certification.stemEn" />
      <textarea
        v-model="en"
        rows="2"
        maxlength="400"
      />
    </label>
    <label class="count">
      <I18nText k="certification.choiceCount" />
      <select v-model.number="count">
        <option
          v-for="n in [2, 3, 4, 5, 6]"
          :key="n"
          :value="n"
        >
          {{ n }}
        </option>
      </select>
    </label>
    <div
      v-for="(choice, index) in choices.slice(0, count)"
      :key="index"
      class="choice"
      :class="{ marked: correct === index }"
    >
      <div class="choice-title">
        <strong
          ><I18nText
            k="certification.choice"
            :params="{ n: index + 1 }"
        /></strong>
        <label>
          <input
            v-model="correct"
            type="radio"
            name="correct"
            required
            :value="index"
            :aria-label="`${t('certification.choice', { n: index + 1 })} · ${t('certification.correct')}`"
          />
          <I18nText k="certification.correct" />
        </label>
      </div>
      <div class="pair">
        <input
          v-model="choice.zh"
          type="text"
          required
          maxlength="200"
          :placeholder="t('certification.choiceZh', { n: index + 1 })"
          :aria-label="t('certification.choiceZh', { n: index + 1 })"
        />
        <input
          v-model="choice.en"
          type="text"
          maxlength="200"
          :placeholder="t('certification.choiceEn', { n: index + 1 })"
          :aria-label="t('certification.choiceEn', { n: index + 1 })"
        />
      </div>
    </div>
    <p
      v-if="invalid || errorKey"
      role="alert"
    >
      <I18nText :k="invalid ? 'certification.invalidQuestion' : errorKey" />
    </p>
    <div class="controls">
      <button
        type="submit"
        class="course-action"
      >
        <I18nText k="certification.addQuestion" />
      </button>
      <button
        type="button"
        class="outline-action"
        @click="emit('cancel')"
      >
        <I18nText k="common.cancel" />
      </button>
    </div>
  </form>
</template>

<style scoped>
form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.choice {
  background: #f6f8fc;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
}
.choice.marked {
  border-color: var(--accent);
  background: #eef4ff;
}
.choice-title,
.choice-title label,
form .count {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.choice-title {
  margin-bottom: 10px;
}
form .count select {
  width: 85px;
}
.choice-title label {
  cursor: pointer;
  padding: 6px;
}
@container (max-width: 460px) {
  .choice .pair {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>

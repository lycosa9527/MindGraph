<script setup lang="ts">
/**
 * Render one LLM-filled 纪要 template: summary, conclusions, and topic cards.
 */
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { FaceChatMinutesModel } from '@/utils/seminarFaceChatReview'

defineProps<{
  minutes: FaceChatMinutesModel
}>()

const { t } = useLanguage()

function sectionTitle(titleKey: string, titleText: string): string {
  return titleText || (titleKey ? t(titleKey) : '')
}
</script>

<template>
  <div class="mm-face-minutes">
    <h3
      v-if="minutes.title"
      class="mm-face-minutes__title"
    >
      {{ minutes.title }}
    </h3>
    <p
      v-if="minutes.speakers"
      class="mm-face-minutes__meta"
    >
      <I18nText k="mindmate.faceChat.speakers" />：{{ minutes.speakers }}
    </p>
    <p
      v-if="minutes.summary"
      class="mm-face-minutes__summary"
    >
      {{ minutes.summary }}
    </p>
    <section
      v-for="(section, index) in minutes.sections"
      :key="`${section.titleKey}-${section.titleText}-${index}`"
      class="mm-face-minutes__card"
      :class="`is-${section.tone}`"
    >
      <h4>{{ sectionTitle(section.titleKey, section.titleText) }}</h4>
      <ul v-if="section.bullets.length">
        <li
          v-for="(bullet, bulletIndex) in section.bullets"
          :key="bulletIndex"
        >
          {{ bullet }}
        </li>
      </ul>
      <article
        v-for="(block, blockIndex) in section.blocks"
        :key="`${block.title}-${blockIndex}`"
        class="mm-face-minutes__sub"
      >
        <strong>{{ block.title }}</strong>
        <ul>
          <li
            v-for="(bullet, bulletIndex) in block.bullets"
            :key="bulletIndex"
          >
            {{ bullet }}
          </li>
        </ul>
      </article>
      <ol
        v-if="section.steps?.length"
        class="mm-face-minutes__steps"
      >
        <li
          v-for="(step, stepIndex) in section.steps"
          :key="`${step.who}-${stepIndex}`"
        >
          <span v-if="step.when">{{ step.when }}</span>
          <strong v-if="step.who">{{ step.who }}</strong>
          <p v-if="step.text">{{ step.text }}</p>
        </li>
      </ol>
      <ul
        v-if="section.todos?.length"
        class="mm-face-minutes__todos"
      >
        <li
          v-for="(todo, todoIndex) in section.todos"
          :key="`${todo.owner}-${todoIndex}`"
        >
          <span>{{ todo.text }}</span>
          <em v-if="todo.owner">@{{ todo.owner }}</em>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.mm-face-minutes {
  min-width: 0;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.mm-face-minutes__title {
  margin: 0.35rem 0 0.25rem;
  font-size: 1rem;
}

.mm-face-minutes__meta,
.mm-face-minutes__summary {
  margin: 0 0 0.7rem;
  line-height: 1.6;
}

.mm-face-minutes__meta {
  color: #6b7280;
  font-size: 0.75rem;
}

.mm-face-minutes__card {
  margin: 0.7rem 0;
  padding: 0.75rem 0.85rem;
  border-radius: 0.8rem;
  background: #f8fafc;
}

.mm-face-minutes__card.is-blue {
  background: #eff6ff;
}

.mm-face-minutes__card h4 {
  margin: 0 0 0.4rem;
  font-size: 0.875rem;
}

.mm-face-minutes__card ul,
.mm-face-minutes__steps,
.mm-face-minutes__todos {
  margin: 0;
  padding-left: 1.1rem;
}

.mm-face-minutes__card li,
.mm-face-minutes__sub,
.mm-face-minutes__steps li {
  margin: 0.25rem 0;
  line-height: 1.55;
}

.mm-face-minutes__sub {
  margin-top: 0.55rem;
}

.mm-face-minutes__sub ul {
  margin-top: 0.25rem;
}

.mm-face-minutes__todos {
  padding-left: 0;
  list-style: none;
}

.mm-face-minutes__todos li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}

.mm-face-minutes__todos em {
  margin-left: auto;
  color: #c2410c;
  font-size: 0.72rem;
  font-style: normal;
}

.mm-face-minutes__steps {
  padding-left: 1.1rem;
}

.mm-face-minutes__steps span {
  margin-right: 0.4rem;
  color: #2563eb;
  font-size: 0.75rem;
  font-weight: 650;
}

.mm-face-minutes__steps p {
  margin: 0.15rem 0 0;
}
</style>

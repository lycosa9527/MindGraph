<script setup lang="ts">
import { RouterLink } from 'vue-router'

import { ArrowRight, ArrowUpRight, Award, Clock3, ListChecks, ScrollText } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { formatInBeijing } from '@/utils/beijingClock'
import type { CertHome } from '@/utils/certificationApi'

defineProps<{ home: CertHome; quizOpen: boolean }>()
const emit = defineEmits<{ begin: [id: string]; retry: [] }>()
const { currentLanguage } = useLanguage()
</script>

<template>
  <p
    v-if="!home.exams.length"
    class="course-panel"
  >
    <I18nText k="certification.empty" />
  </p>
  <article
    v-for="exam in home.exams"
    :key="exam.id"
    class="course-panel feature"
  >
    <div>
      <div class="facts">
        <span>
          <ListChecks :size="18" />
          <I18nText
            k="certification.examMeta"
            :params="{ n: exam.question_count, pass: `${exam.pass_percent}%` }"
          />
        </span>
        <span>
          <Clock3 :size="16" />
          <I18nText
            k="trainingCenter.minutesTotal"
            :params="{ n: exam.time_limit_seconds / 60 }"
          />
        </span>
      </div>
      <h3>{{ exam.title }}</h3>
      <p v-if="exam.lesson_count">
        <I18nText k="trainingCenter.desk.examSource" />
        <I18nText
          v-if="exam.ready"
          k="certification.lessonDraw"
          :params="{ lessons: exam.lesson_count, pool: exam.pool_size, n: exam.question_count }"
        />
      </p>
      <p><I18nText k="certification.intro" /></p>
      <button
        v-if="exam.ready"
        class="course-action"
        type="button"
        :disabled="quizOpen"
        @click="emit('begin', exam.id)"
      >
        <I18nText k="certification.start" /><ArrowRight :size="18" />
      </button>
      <div
        v-else
        class="blocked"
        role="alert"
      >
        <I18nText
          :k="exam.lesson_count ? 'certification.lessonBankUnavailable' : 'certification.poolShort'"
        />
        <button
          class="outline-action"
          type="button"
          :disabled="quizOpen"
          @click="emit('retry')"
        >
          <I18nText k="trainingCenter.retry" />
        </button>
      </div>
    </div>
    <div
      class="art"
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 400 225"
        fill="none"
      >
        <g
          stroke="#a7dfff"
          stroke-width="1.6"
        >
          <circle
            cx="200"
            cy="112"
            r="90"
            opacity=".35"
          />
          <circle
            cx="200"
            cy="112"
            r="124"
            opacity=".2"
          />
          <path
            d="M0 142H66Q81 142 81 127V90Q81 74 97 74H176M220 150H295Q310 150 310 135V75Q310 60 325 60H400"
          />
        </g>
        <g fill="#82ecea">
          <circle
            cx="81"
            cy="110"
            r="7"
          />
          <circle
            cx="310"
            cy="90"
            r="9"
          />
          <circle
            cx="350"
            cy="160"
            r="4"
          />
          <circle
            cx="119"
            cy="182"
            r="5"
          />
        </g>
        <g transform="rotate(-9 200 112)">
          <rect
            x="147"
            y="44"
            width="108"
            height="143"
            rx="13"
            fill="#061e63"
            opacity=".35"
          />
          <rect
            x="143"
            y="39"
            width="108"
            height="143"
            rx="13"
            fill="white"
          />
          <rect
            x="172"
            y="30"
            width="50"
            height="19"
            rx="7"
            fill="#8be8ff"
          />
          <path
            d="M163 69H227M190 96H222M190 120H222M190 144H222"
            stroke="#b8d3fb"
            stroke-width="6"
            stroke-linecap="round"
          />
          <path
            d="M161 95L167 101L178 89M161 119L167 125L178 113M161 143L167 149L178 137"
            stroke="#2055cf"
            stroke-width="4"
            stroke-linejoin="round"
            stroke-linecap="round"
          />
        </g>
        <circle
          cx="251"
          cy="163"
          r="32"
          fill="#82ecea"
        />
        <path
          d="M236 163L246 173L266 153"
          stroke="#113686"
          stroke-linejoin="round"
          stroke-linecap="round"
          stroke-width="6"
        />
      </svg>
    </div>
  </article>
  <RouterLink
    class="course-panel requirements"
    to="/certification/certificate"
  >
    <Award :size="23" />
    <div>
      <I18nText k="trainingCenter.programCertificate" />
      <p><I18nText k="trainingCenter.certificateIntro" /></p>
    </div>
    <ArrowUpRight :size="20" />
  </RouterLink>
  <section
    v-if="home.certificates.length"
    class="course-panel records"
  >
    <h3><ScrollText :size="20" /><I18nText k="certification.myCerts" /></h3>
    <ul>
      <li
        v-for="cert in home.certificates"
        :key="cert.number"
      >
        <div>
          <strong>{{ cert.title }}</strong>
          <p>
            <I18nText
              k="certification.certNumber"
              :params="{ n: cert.number }"
            />
          </p>
        </div>
        <time :datetime="cert.issued_at">
          <I18nText
            k="certification.verifyIssued"
            :params="{
              n: formatInBeijing(cert.issued_at, currentLanguage, { dateStyle: 'medium' }),
            }"
          />
        </time>
        <span :class="{ active: cert.status === 'active' }">
          <I18nText
            :k="
              cert.status === 'active'
                ? 'certification.verifyActive'
                : 'certification.verifyRevoked'
            "
          />
        </span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.feature {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 38%;
  gap: 26px;
  align-items: center;
}
.feature h3 {
  font-size: clamp(24px, 3cqi, 36px);
  letter-spacing: -0.035em;
  line-height: 1.24;
  margin: 16px 0;
}
.facts,
.facts > span,
.records h3,
.records li,
.requirements {
  display: flex;
  align-items: center;
  gap: 10px;
}
.facts,
.records li {
  flex-wrap: wrap;
  gap: 10px 22px;
}
.facts,
.requirements {
  font-weight: 600;
  color: var(--accent);
}
.feature button,
.feature .blocked {
  margin-top: 22px;
}
.feature button {
  min-width: 126px;
}
.feature .blocked {
  color: #a33713;
}
.art {
  border-radius: 14px;
  background:
    radial-gradient(ellipse at 10% 0%, #3779ee, transparent 80%),
    linear-gradient(125deg, #103794, #152354);
}
.art svg {
  width: 100%;
  display: block;
}
.assessment .requirements {
  gap: 16px;
  padding-block: 20px;
}
.requirements:hover {
  border-color: var(--accent);
}
.requirements div,
.records li div {
  flex: 1;
}
.requirements p,
.records p {
  font-weight: 400;
  margin-top: 4px;
}
.records ul {
  list-style: none;
  padding: 0;
}
.records h3 {
  font-size: 18px;
}
.records li {
  padding-top: 18px;
  color: var(--muted);
}
.records li strong {
  color: #152440;
}
.records li + li {
  border-top: 1px solid var(--line);
  margin-top: 18px;
}
.active {
  color: #137156;
  font-weight: 600;
}
@container (max-width: 760px) {
  .feature {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .art {
    order: -1;
    display: grid;
    justify-items: center;
  }
  .art svg {
    max-height: 150px;
  }
  .records li div {
    flex-basis: 100%;
  }
  .records li {
    justify-content: space-between;
  }
}
</style>

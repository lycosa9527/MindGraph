<script setup lang="ts">
import { ArrowUpRight } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

defineProps<{ disabled: boolean }>()
const emit = defineEmits<{ choose: [key: string] }>()
const { t } = useLanguage()
const starters = ['lesson', 'quiz', 'compare'] as const
</script>

<template>
  <div class="welcome">
    <h1><I18nText k="canvas.web.start" /></h1>
    <div class="suggestions">
      <button
        v-for="key in starters"
        :key="key"
        type="button"
        :class="key"
        :disabled="disabled"
        :title="t(`canvas.web.${key}Prompt`)"
        @click="emit('choose', key)"
      >
        <span
          class="art"
          aria-hidden="true"
        >
          <svg
            viewBox="0 0 172 96"
            fill="none"
          >
            <g
              stroke="currentColor"
              opacity=".18"
            >
              <circle
                cx="86"
                cy="48"
                r="57"
              />
              <circle
                cx="86"
                cy="48"
                r="74"
              />
            </g>
            <g v-if="key === 'lesson'">
              <path
                d="M52 81h76L114 24H65Z"
                fill="#b7ccff"
              />
              <path
                d="M86 61v15m-21 4 21-8 21 8"
                stroke="#153e9b"
                stroke-width="4"
                stroke-linecap="round"
              />
              <rect
                x="43"
                y="16"
                width="86"
                height="50"
                rx="5"
                fill="#2055cf"
              />
              <path
                d="M44 17h84"
                stroke="#153e9b"
                stroke-width="6"
                stroke-linecap="round"
              />
              <path
                d="M55 33h25m-25 9h16m-16 9h21"
                stroke="white"
                stroke-width="4"
                stroke-linecap="round"
              />
              <circle
                cx="103"
                cy="42"
                r="13"
                fill="#8cebef"
              />
              <path
                d="M106 39V24a15 15 0 0 1 15 15Z"
                fill="#fff"
              />
              <path
                d="m110 51 28 11-12 4-5 12Z"
                fill="white"
                stroke="#153e9b"
                stroke-width="2"
                stroke-linejoin="round"
              />
            </g>
            <g v-else-if="key === 'quiz'">
              <path
                d="M49 17h43a11 11 0 0 1 11 11v24a11 11 0 0 1-11 11H67L50 76V63h-1a11 11 0 0 1-11-11V28a11 11 0 0 1 11-11Z"
                fill="#106884"
              />
              <path
                d="M63 34c0-10 16-10 16 0 0 6-8 6-8 12"
                stroke="#fff"
                stroke-width="5"
                stroke-linecap="round"
              />
              <circle
                cx="71"
                cy="54"
                r="2.6"
                fill="#fff"
              />
              <path
                d="M95 36h33a10 10 0 0 1 10 10v17a10 10 0 0 1-10 10h-2v10l-14-10H95a10 10 0 0 1-10-10V46a10 10 0 0 1 10-10Z"
                fill="#41d5c9"
                stroke="#dcf7f6"
                stroke-width="3"
              />
              <path
                d="m102 55 7 6 12-14"
                stroke="#0b4d65"
                stroke-width="5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </g>
            <g v-else>
              <circle
                cx="68"
                cy="48"
                r="32"
                fill="#6550ce"
              />
              <circle
                cx="104"
                cy="48"
                r="32"
                fill="#a190fa"
              />
              <path
                d="M86 21.54a32 32 0 0 0 0 52.92 32 32 0 0 0 0-52.92Z"
                fill="#382a88"
              />
              <path
                d="M45 56 55 38l10 18Z"
                fill="white"
              />
              <rect
                x="109"
                y="40"
                width="16"
                height="16"
                rx="2"
                fill="white"
              />
              <path
                d="M81 45h10m-10 7h10"
                stroke="white"
                stroke-width="3"
                stroke-linecap="round"
              />
            </g>
          </svg>
        </span>
        <span class="label">
          <I18nText :k="`canvas.web.${key}`" />
          <ArrowUpRight
            :size="17"
            aria-hidden="true"
          />
        </span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.welcome {
  flex: none;
  margin-block-start: auto;
  padding-block: 8px 20px;
  overflow-wrap: anywhere;
}
h1 {
  margin: 0 0 24px;
  font-size: clamp(24px, 4cqi, 36px);
  font-weight: 700;
  letter-spacing: -0.035em;
  text-wrap: balance;
}
.suggestions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: clamp(8px, 2cqi, 18px);
}
button {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: white;
  color: var(--ink);
  box-shadow: var(--panel-shadow);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 150ms,
    box-shadow 150ms;
}
button:disabled {
  cursor: default;
  opacity: 0.55;
}
button:focus-visible {
  outline: 3px solid var(--ring);
  outline-offset: 2px;
}
button:hover:not(:disabled),
button:focus-visible {
  color: var(--focus);
  border-color: var(--focus);
  box-shadow: 0 6px 16px #162e5d12;
}
.art {
  display: flex;
  justify-content: center;
  width: 100%;
  height: clamp(58px, 12cqi, 108px);
  color: #4670d0;
  background: #e0eaff;
}
.quiz .art {
  color: #158882;
  background: #dcf7f6;
}
.compare .art {
  color: #7b69dc;
  background: #ede9ff;
}
.art svg {
  height: 100%;
  max-width: 100%;
}
.label {
  width: 100%;
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  text-align: start;
  padding: 16px;
  font-size: 15px;
}
.label svg {
  flex: none;
  color: var(--focus);
}
@container (width < 580px) {
  .welcome {
    padding-bottom: 14px;
  }
  h1 {
    margin-bottom: 16px;
  }
  button {
    border-radius: 12px;
  }
  .label {
    padding: 10px 8px;
    font-size: 13px;
  }
  .label svg {
    display: none;
  }
}
</style>

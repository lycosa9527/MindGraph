<script setup lang="ts">
import { computed } from 'vue'

import MindmateHomeModeSwitch from '@/components/mindmate/MindmateHomeModeSwitch.vue'
import { useLanguage } from '@/composables'
import { beijingHour, greetHourLabel } from '@/composables/learningSpace/lsHelpers'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { resolveBilingual } from '@/i18n/resolveBilingual'
import { useAuthStore } from '@/stores/auth'

import MindmateAgentAvatar from './MindmateAgentAvatar.vue'

const props = withDefaults(
  defineProps<{
    mode?: 'panel' | 'fullpage'
    showModeSwitch?: boolean
    homeMode?: 'dialogue' | 'seminar'
  }>(),
  {
    mode: 'panel',
    showModeSwitch: false,
    homeMode: 'dialogue',
  }
)

const emit = defineEmits<{
  (e: 'update:homeMode', mode: 'dialogue' | 'seminar'): void
  (e: 'openSeminarDemo'): void
}>()

const authStore = useAuthStore()
const { t } = useLanguage()
const isFullpageMode = computed(() => props.mode === 'fullpage')
const { displayName } = useMindMateBranding('md')
const username = computed(() => authStore.user?.username || '')
const welcomeParams = computed(() => ({
  username: username.value,
  agentName: displayName.value,
}))
const greetKey = computed(() => {
  const label = greetHourLabel(beijingHour())
  if (label === 'morning') return 'mindmate.greetMorning'
  if (label === 'afternoon') return 'mindmate.greetAfternoon'
  return 'mindmate.greetEvening'
})
const greetText = computed(() => t(greetKey.value, { name: username.value }))

function splitAroundName(
  text: string,
  name: string
): { before: string; name: string; after: string } {
  const index = name ? text.indexOf(name) : -1
  if (index < 0) {
    return { before: text, name: '', after: '' }
  }
  return {
    before: text.slice(0, index),
    name,
    after: text.slice(index + name.length),
  }
}

const welcomeLead = computed(() => resolveBilingual('mindmate.welcomeLead', welcomeParams.value))
const leadPrimary = computed(() => splitAroundName(welcomeLead.value.primary, displayName.value))
const leadSecondary = computed(() =>
  welcomeLead.value.secondary
    ? splitAroundName(welcomeLead.value.secondary, displayName.value)
    : null
)
</script>

<template>
  <div
    v-if="isFullpageMode"
    class="welcome-fullpage"
  >
    <div class="welcome-hero">
      <MindmateAgentAvatar
        :size="96"
        branding-size="lg"
        avatar-class="mm-welcome-avatar"
      />
      <div class="welcome-copy">
        <div class="welcome-title">{{ greetText }}</div>
        <div class="welcome-subtitle">
          <span>{{ leadPrimary.before }}</span><span
            v-if="leadPrimary.name"
            class="welcome-agent"
            >{{ leadPrimary.name }}</span
          ><span>{{ leadPrimary.after }}</span>
        </div>
        <div
          v-if="leadSecondary"
          class="welcome-subtitle-alt"
        >
          <span>{{ leadSecondary.before }}</span><span
            v-if="leadSecondary.name"
            class="welcome-agent"
            >{{ leadSecondary.name }}</span
          ><span>{{ leadSecondary.after }}</span>
        </div>
      </div>
    </div>
    <div
      v-if="showModeSwitch"
      class="welcome-mode-row"
    >
      <MindmateHomeModeSwitch
        :mode="homeMode"
        @update:mode="emit('update:homeMode', $event)"
      />
      <button
        v-if="homeMode === 'seminar'"
        type="button"
        class="mm-seminar-demo-btn"
        :aria-label="t('mindmate.home.seminarDemoLabel')"
        :title="t('mindmate.home.seminarDemoLabel')"
        @click="emit('openSeminarDemo')"
      >
        <I18nText
          k="mindmate.home.seminarDemoShortLabel"
          primary-only
        />
      </button>
    </div>
  </div>

  <div
    v-else
    class="welcome-panel"
  >
    <div class="welcome-panel-hero">
      <MindmateAgentAvatar
        :size="72"
        branding-size="lg"
        avatar-class="welcome-panel-avatar"
      />
      <div class="welcome-panel-copy">
        <div class="welcome-title">{{ greetText }}</div>
        <div class="welcome-subtitle">
          <span>{{ leadPrimary.before }}</span><span
            v-if="leadPrimary.name"
            class="welcome-agent"
            >{{ leadPrimary.name }}</span
          ><span>{{ leadPrimary.after }}</span>
        </div>
        <div
          v-if="leadSecondary"
          class="welcome-subtitle-alt"
        >
          <span>{{ leadSecondary.before }}</span><span
            v-if="leadSecondary.name"
            class="welcome-agent"
            >{{ leadSecondary.name }}</span
          ><span>{{ leadSecondary.after }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@import './mindmate.css';

.welcome-fullpage {
  align-items: flex-start;
}

.welcome-panel {
  gap: 10px;
  flex: 0 0 auto;
  min-height: 0;
  justify-content: flex-start;
  padding: 48px 20px 0;
}

.welcome-panel-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  width: 100%;
  text-align: center;
}

.welcome-panel-hero :deep(.mindmate-agent-avatar-ring),
.welcome-panel-hero :deep(.welcome-panel-avatar) {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
}

.welcome-panel-hero :deep(.welcome-panel-avatar) {
  border-radius: 50%;
  overflow: hidden;
}

.welcome-panel-hero :deep(.welcome-panel-avatar img) {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  object-fit: cover;
}

.welcome-panel-copy {
  min-width: 0;
  width: 100%;
  text-align: center;
}

.welcome-panel-copy .welcome-title,
.welcome-panel-copy .welcome-subtitle {
  font-size: 1.25rem;
  line-height: 1.35;
}

.welcome-panel-copy .welcome-subtitle {
  margin-top: 4px;
}

.welcome-panel-copy .welcome-subtitle-alt {
  font-size: 0.75rem;
}

.welcome-mode-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: 100%;
}

.mm-seminar-demo-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  align-self: center;
  box-sizing: border-box;
  width: 40px;
  height: 40px;
  margin-top: 5px;
  margin-bottom: 5px;
  padding: 0;
  border-radius: 999px;
  border: 1px solid #e7e5e4;
  background: #fff;
  box-shadow: 0 1px 2px rgba(28, 25, 23, 0.04);
  color: #44403c;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}

.mm-seminar-demo-btn:hover {
  background: #f5f5f4;
}

:global(.dark) .mm-seminar-demo-btn {
  border-color: #44403c;
  background: #1c1917;
  color: #e7e5e4;
  box-shadow: none;
}

:global(.dark) .mm-seminar-demo-btn:hover {
  background: #292524;
}

.welcome-hero {
  display: flex;
  align-items: flex-start;
  gap: 20px;
  width: 100%;
  text-align: left;
}

.welcome-copy {
  min-width: 0;
  padding-top: 6px;
}

.welcome-title,
.welcome-subtitle {
  font-size: 1.75rem;
  letter-spacing: -0.02em;
  line-height: 1.4;
  color: #1c1917;
}

.welcome-title {
  font-weight: 400;
}

.welcome-subtitle {
  margin-top: 6px;
  font-weight: 400;
}

.welcome-agent {
  font-weight: 400;
  background-image: linear-gradient(90deg, #9333ea 0%, #6366f1 48%, #2563eb 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent;
}

.welcome-mode-row :deep(.mm-home-mode) {
  margin-top: 0;
  padding: 5px;
  gap: 6px;
}

.welcome-mode-row :deep(.mm-home-mode__btn) {
  gap: 8px;
  padding: 10px 20px;
  font-size: 16px;
}

.welcome-mode-row :deep(.mm-home-mode__icon) {
  width: 18px;
  height: 18px;
}

.welcome-mode-row :deep(.mm-home-mode__icon--seminar) {
  width: 20px;
  height: 20px;
}

.welcome-subtitle-alt {
  margin-top: 2px;
  font-size: 0.875rem;
  line-height: 1.4;
  color: #a8a29e;
}

:global(.dark) .welcome-title,
:global(.dark) .welcome-subtitle {
  color: #f5f5f4;
}
</style>

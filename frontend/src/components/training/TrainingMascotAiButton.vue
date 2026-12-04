<script setup lang="ts">
/**
 * Media tab, superadmin only: pick a mascot, paste a script, drop the keyed clip on the slide.
 */
import { computed, onUnmounted, ref } from 'vue'

import { ElButton } from 'element-plus'

import { Check, Clapperboard, X } from '@lucide/vue'

import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage } from '@/composables'
import { useNotifications } from '@/composables/core/useNotifications'
import { useAuthStore } from '@/stores/auth'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingStepOverlay } from '@/types/training'
import { readMascotClip, startMascotClip } from '@/utils/trainingMascotClipApi'

const MASCOTS = [
  {
    slug: 'black',
    name: 'training.builder.mascotAiBlack',
    line: 'training.builder.mascotAiBlackLine',
  },
  {
    slug: 'white',
    name: 'training.builder.mascotAiWhite',
    line: 'training.builder.mascotAiWhiteLine',
  },
  {
    slug: 'siamese',
    name: 'training.builder.mascotAiSiamese',
    line: 'training.builder.mascotAiSiameseLine',
  },
  {
    slug: 'raven',
    name: 'training.builder.mascotAiRaven',
    line: 'training.builder.mascotAiRavenLine',
  },
  {
    slug: 'schnauzer',
    name: 'training.builder.mascotAiSchnauzer',
    line: 'training.builder.mascotAiSchnauzerLine',
  },
] as const

const { t } = useLanguage()
const notify = useNotifications()
const auth = useAuthStore()
const builder = useTrainingBuilderStore()
const open = ref(false)
const mascot = ref<(typeof MASCOTS)[number]['slug']>('black')
const script = ref('')
const busy = ref(false)
let timer = 0

const shootKey = computed(() =>
  latestCustomRole() ? 'training.builder.mascotAiAgain' : 'training.builder.mascotAiGenerate'
)

function close(): void {
  open.value = false
}

function onScript(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  script.value = target.value
}

function latestCustomRole(): TrainingStepOverlay | null {
  const overlays = builder.current?.overlays || []
  for (let index = overlays.length - 1; index >= 0; index -= 1) {
    const row = overlays[index]
    if (row && row.kind === 'role' && row.asset_id) return row
  }
  return null
}

function place(file: { id: string; url: string }): void {
  const existing = latestCustomRole()
  if (existing) {
    existing.asset_id = file.id
    existing.src = file.url
    builder.wake()
    return
  }
  builder.addCurrentOverlay('role', {
    asset_id: file.id,
    src: file.url,
    x: 88,
    y: 64,
  })
  builder.wake()
}

function stopPoll(): void {
  if (!timer) return
  window.clearInterval(timer)
  timer = 0
}

async function shoot(): Promise<void> {
  const courseId = builder.courseId
  const text = script.value.trim()
  if (!courseId || !text || busy.value) return
  busy.value = true
  try {
    const jobId = await startMascotClip(courseId, mascot.value, text)
    stopPoll()
    timer = window.setInterval(() => {
      void readMascotClip(jobId)
        .then((job) => {
          if (job.status === 'running') return
          stopPoll()
          busy.value = false
          if (job.status === 'ready' && job.id && job.url) {
            place({ id: job.id, url: job.url })
            return
          }
          notify.errorKey('training.builder.mascotAiFailed')
        })
        .catch(() => {
          stopPoll()
          busy.value = false
          notify.errorKey('training.builder.mascotAiFailed')
        })
    }, 2000)
  } catch {
    busy.value = false
    notify.errorKey('training.builder.mascotAiFailed')
  }
}

onUnmounted(stopPoll)
</script>

<template>
  <ElButton
    v-if="auth.isSuperAdmin"
    size="small"
    class="admin-swiss-btn"
    @click="open = true"
  >
    <Clapperboard
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.mascotAi" />
  </ElButton>
  <SwissGlassDialog
    v-model="open"
    :ribbon="t('training.builder.ribbonMedia')"
    ribbon-key="training.builder.ribbonMedia"
    :title="t('training.builder.mascotAi')"
    title-key="training.builder.mascotAi"
    :line1="t('training.builder.mascotAiHint')"
    line1-key="training.builder.mascotAiHint"
    :icon="Clapperboard"
    width="min(40rem, 94vw)"
    :close-on-click-modal="!busy"
    @close="close"
  >
    <div class="mascot-ai swiss-glass-stack">
      <div
        class="mascot-ai__cast"
        role="radiogroup"
        :aria-label="t('training.builder.mascotAi')"
      >
        <button
          v-for="item in MASCOTS"
          :key="item.slug"
          type="button"
          class="mascot-ai__pick"
          role="radio"
          :aria-checked="mascot === item.slug"
          :class="{ 'is-on': mascot === item.slug }"
          :disabled="busy"
          @click="mascot = item.slug"
        >
          <span class="mascot-ai__name"><I18nText :k="item.name" /></span>
          <span class="mascot-ai__line"><I18nText :k="item.line" /></span>
        </button>
      </div>
      <label class="swiss-glass-field">
        <span class="swiss-glass-field__kicker">
          <I18nText k="training.builder.mascotAiScript" />
        </span>
        <textarea
          class="swiss-glass-field__input"
          maxlength="400"
          rows="4"
          :value="script"
          :placeholder="t('training.builder.mascotAiPlaceholder')"
          :disabled="busy"
          @input="onScript"
        />
      </label>
      <p
        v-if="busy"
        class="mascot-ai__wait"
      >
        <I18nText k="training.builder.mascotAiWorking" />
      </p>
      <p
        v-if="!builder.courseId"
        class="swiss-glass-error"
      >
        <I18nText k="training.builder.mascotAiNeedSave" />
      </p>
      <p class="mascot-ai__note">
        <I18nText k="training.builder.mascotAiMove" />
      </p>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          :disabled="busy"
          @click="close"
        >
          <X
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="busy || !script.trim() || !builder.courseId"
          @click="shoot"
        >
          <Check
            :size="15"
            aria-hidden="true"
          />
          <I18nText :k="shootKey" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
<style scoped>
.mascot-ai__cast {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.4rem;
}
.mascot-ai__pick {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.2rem;
  min-height: 4.4rem;
  padding: 0.45rem 0.3rem;
  border: 1px solid #d6d3d1;
  border-radius: 10px;
  background: #e7e5e4;
  color: #1c1917;
  cursor: pointer;
}
.mascot-ai__pick.is-on {
  background: #1c1917;
  border-color: #1c1917;
  color: #fafaf9;
}
.mascot-ai__pick:disabled {
  opacity: 0.55;
  cursor: default;
}
.mascot-ai__name,
.mascot-ai__line {
  width: 100%;
  text-align: center;
  line-height: 1.3;
}
.mascot-ai__name {
  font-size: 0.8125rem;
  font-weight: 600;
}
.mascot-ai__line {
  font-size: 11px;
  font-weight: 400;
}
.mascot-ai__pick.is-on .mascot-ai__line {
  color: #d6d3d1;
}
.mascot-ai__wait,
.mascot-ai__note {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
  color: #57534e;
}
@media (max-width: 720px) {
  .mascot-ai__cast {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

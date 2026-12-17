<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'

import { onClickOutside, useEventListener } from '@vueuse/core'

import {
  Captions,
  Gauge,
  Languages,
  LoaderCircle,
  Maximize,
  Minimize,
  MonitorPlay,
  Pause,
  Play,
  Volume1,
  Volume2,
  VolumeX,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { videoTime } from '@/utils/trainingCenterProgress'
import type { LessonCue } from '@/utils/trainingCenterStudy'

import CoursePlayerMenu from './CoursePlayerMenu.vue'
import { useCourseSubtitles } from './useCourseSubtitles'
import { useCourseTransport } from './useCourseTransport'

const props = defineProps<{
  stage: HTMLElement
  video: HTMLVideoElement
  durationMs: number
  currentMs: number
  ranges?: [number, number][]
  heights: number[]
  cues?: LessonCue[]
  activeId?: number
}>()
const emit = defineEmits<{ quality: [height: number]; speed: [rate: number]; seek: [ms: number] }>()
const { t } = useLanguage()
const media = () => props.video
const speed = ref(props.video.playbackRate)
const height = ref(props.video.videoHeight)
const quality = ref(-1)
const {
  playing,
  waiting,
  volume,
  muted,
  failure,
  idle,
  reveal,
  isFullscreen,
  canExpand,
  togglePlayback,
  toggleFullscreen,
  toggleMute,
  setVolume,
} = useCourseTransport(props.video, props.stage, () => {
  if (ready.value) enabled.value = !enabled.value
})
const preview = ref<number>()
const hovered = ref(false)
const keyboardFocus = ref(false)
type MenuKind = 'language' | 'quality' | 'speed'
const openMenu = ref<MenuKind>()
const pickers = ref<HTMLElement>()
const menuId = useId()
const hidden = computed(
  () =>
    playing.value &&
    idle.value &&
    !hovered.value &&
    !keyboardFocus.value &&
    !openMenu.value &&
    preview.value == null &&
    !failure.value
)
const { ready, enabled, language, targets, state, chooseLanguage } = useCourseSubtitles(
  media,
  () => props.cues,
  () => props.activeId,
  t('trainingCenter.study.captions'),
  () => !hidden.value
)
const menus = computed(() => {
  const name = targets.value.find((target) => target.code === language.value)?.nativeName
  const auto = t('trainingCenter.player.auto')
  const resolution = quality.value === -1 ? height.value : quality.value
  return [
    {
      kind: 'language',
      icon: Languages,
      value: language.value,
      text: language.value.toUpperCase(),
      label: `${t('trainingCenter.player.language')}: ${name ?? t('trainingCenter.player.original')}`,
    },
    {
      kind: 'quality',
      icon: MonitorPlay,
      value: String(quality.value),
      text: resolution ? `${resolution}p` : auto,
      label: `${t('trainingCenter.player.quality')}: ${quality.value === -1 ? auto : `${quality.value}p`}`,
    },
    {
      kind: 'speed',
      icon: Gauge,
      value: String(speed.value),
      text: `${speed.value}×`,
      label: `${t('trainingCenter.player.speed')}: ${speed.value}×`,
    },
  ] as const
})

function closeMenu(restoreFocus = false) {
  if (!openMenu.value) return
  if (restoreFocus) {
    pickers.value
      ?.querySelector<HTMLButtonElement>('[aria-expanded="true"]')
      ?.focus({ preventScroll: true })
  }
  openMenu.value = undefined
  reveal()
}

function selectOption(kind: MenuKind, value: string) {
  if (kind === 'language') {
    if (value === language.value) enabled.value = true
    else void chooseLanguage(value)
  } else if (kind === 'quality') {
    quality.value = Number(value)
    emit('quality', quality.value)
  } else {
    emit('speed', Number(value))
    speed.value = props.video.playbackRate
  }
  closeMenu(true)
}

onClickOutside(pickers, () => closeMenu())
watch(ready, (available) => {
  if (!available && openMenu.value === 'language') closeMenu()
})

function leaveMenu(event: FocusEvent) {
  if (
    event.relatedTarget instanceof Node &&
    event.currentTarget instanceof HTMLElement &&
    !event.currentTarget.contains(event.relatedTarget)
  ) {
    closeMenu()
  }
}

const playLabel = computed(() =>
  t(playing.value ? 'trainingCenter.player.pause' : 'trainingCenter.player.play')
)
const audioLabel = computed(() =>
  t(muted.value ? 'trainingCenter.player.unmute' : 'trainingCenter.player.mute')
)
const fullscreenLabel = computed(() =>
  t(
    isFullscreen.value ? 'trainingCenter.player.exitFullscreen' : 'trainingCenter.player.fullscreen'
  )
)
const position = computed(() => preview.value ?? props.currentMs)
const volumePercent = computed(() => `${Math.round((muted.value ? 0 : volume.value) * 100)}%`)
const watched = computed(() => {
  if (!props.durationMs || !props.ranges?.length) return 'none'
  const pct = (ms: number) => `${(100 * ms) / props.durationMs}%`
  const spans = props.ranges.map(
    ([start, end]) =>
      `transparent ${pct(start)}, #51e0ba ${pct(start)} ${pct(end)}, transparent ${pct(end)}`
  )
  return `linear-gradient(to right, ${spans.join(',')})`
})

useEventListener(media, ['loadedmetadata', 'resize', 'ratechange'], () => {
  speed.value = props.video.playbackRate
  height.value = props.video.videoHeight
})

function valueOf(event: Event) {
  return (event.target as HTMLInputElement).value
}

function focusControl(event: FocusEvent) {
  keyboardFocus.value =
    event.target instanceof HTMLElement && event.target.matches(':focus-visible')
  reveal()
}

function seek(event: Event) {
  const slider = event.target as HTMLInputElement
  emit('seek', slider.valueAsNumber)
  // Restore the actual clock immediately if this was an unwatched gap.
  slider.value = String(props.currentMs)
  preview.value = undefined
}
</script>

<template>
  <LoaderCircle
    v-if="waiting"
    class="buffering"
    :size="34"
    aria-hidden="true"
  />
  <div
    class="controls"
    :class="{ idle: hidden }"
    @pointerenter="hovered = $event.pointerType === 'mouse'"
    @pointerleave="hovered = false"
    @pointerdown="reveal()"
    @pointermove="reveal()"
    @focusin="focusControl"
    @focusout="keyboardFocus = false"
    @change="reveal()"
  >
    <input
      class="scrubber"
      dir="ltr"
      type="range"
      min="0"
      :max="durationMs"
      step="1000"
      :disabled="!durationMs"
      :value="position"
      :style="{ '--track': watched }"
      :aria-label="t('trainingCenter.player.seek')"
      :aria-valuetext="`${videoTime(position)} / ${videoTime(durationMs)}`"
      @input="preview = Number(valueOf($event))"
      @change="seek"
      @pointercancel="preview = undefined"
      @blur="preview = undefined"
    />
    <div class="control-row">
      <button
        class="play"
        type="button"
        :aria-label="playLabel"
        :title="playLabel"
        @click="togglePlayback"
      >
        <component
          :is="playing ? Pause : Play"
          :size="20"
          fill="currentColor"
        />
      </button>
      <button
        class="audio"
        type="button"
        :aria-label="audioLabel"
        :title="audioLabel"
        @click="toggleMute"
      >
        <component
          :is="muted ? VolumeX : volume < 0.5 ? Volume1 : Volume2"
          :size="21"
        />
      </button>
      <input
        class="volume"
        type="range"
        min="0"
        max="1"
        step="0.05"
        :value="muted ? 0 : volume"
        :style="{ '--level': volumePercent }"
        :aria-label="t('trainingCenter.player.volume')"
        :aria-valuetext="volumePercent"
        @input="setVolume(Number(valueOf($event)))"
      />
      <span
        class="time"
        dir="ltr"
        >{{ videoTime(position) }}<span class="duration"> / {{ videoTime(durationMs) }}</span></span
      >
      <button
        type="button"
        :disabled="!ready"
        :aria-pressed="ready && enabled"
        :aria-label="t('trainingCenter.study.captions')"
        :title="t('trainingCenter.study.captions')"
        @click="enabled = !enabled"
      >
        <Captions :size="22" />
      </button>
      <div
        ref="pickers"
        class="pickers"
      >
        <div
          v-for="menu in menus"
          :key="menu.kind"
          :class="`${menu.kind}-picker`"
          @focusout="leaveMenu"
          @keydown.esc.stop.prevent="closeMenu(true)"
        >
          <button
            type="button"
            aria-haspopup="dialog"
            :aria-expanded="openMenu === menu.kind"
            :aria-controls="openMenu === menu.kind ? menuId : undefined"
            :aria-label="menu.label"
            :title="menu.label"
            :disabled="menu.kind === 'language' && !ready"
            @click="openMenu = openMenu === menu.kind ? undefined : menu.kind"
            @keydown.down.prevent="openMenu = menu.kind"
          >
            <LoaderCircle
              v-if="menu.kind === 'language' && state === 'loading'"
              class="preparing"
              :size="19"
            />
            <component
              :is="menu.icon"
              v-else
              :size="19"
            />
            <span
              class="menu-value"
              dir="auto"
              >{{ menu.text }}</span
            >
          </button>
          <CoursePlayerMenu
            v-if="openMenu === menu.kind"
            :id="menuId"
            :stage="stage"
            :kind="menu.kind"
            :selected="menu.value"
            :targets="targets"
            :heights="heights"
            :decoded-height="height"
            @choose="selectOption(menu.kind, $event)"
            @close="closeMenu(true)"
          >
            <component
              :is="menu.icon"
              :size="17"
              aria-hidden="true"
            />
          </CoursePlayerMenu>
        </div>
      </div>
      <button
        class="fullscreen"
        type="button"
        :aria-label="fullscreenLabel"
        :title="fullscreenLabel"
        :disabled="!canExpand"
        @click="toggleFullscreen"
      >
        <component
          :is="isFullscreen ? Minimize : Maximize"
          :size="20"
        />
      </button>
    </div>
    <span
      v-if="failure || state !== 'idle'"
      role="status"
    >
      <I18nText
        v-if="failure"
        :k="failure"
      /><I18nText
        v-else
        :k="
          state === 'loading' ? 'trainingCenter.player.preparing' : 'trainingCenter.player.fallback'
        "
      />
    </span>
  </div>
</template>

<style scoped>
.control-row,
.pickers,
button {
  display: flex;
  align-items: center;
  gap: 5px;
}
.controls {
  position: absolute;
  z-index: 2;
  inset: auto 0 0;
  padding: 0 clamp(8px, 1.6cqi, 20px) max(6px, env(safe-area-inset-bottom));
  background: linear-gradient(transparent, #000a 50%, #000d);
  box-shadow: 0 24px 42px 12px #0005;
  color: white;
  color-scheme: dark;
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  transition: opacity 160ms;
}
.controls::before {
  content: '';
  position: absolute;
  inset: -32px 0 0;
  z-index: -1;
  background: linear-gradient(transparent, #0006);
  pointer-events: none;
}
.control-row,
.pickers {
  gap: clamp(1px, 0.4cqi, 6px);
}
.time {
  margin-inline: 6px auto;
  white-space: nowrap;
  font-weight: 500;
}
.duration {
  color: #fffd;
}
.volume,
.scrubber {
  appearance: none;
  display: block;
  height: 22px;
  margin: 0;
  cursor: pointer;
  background: transparent;
  --thumb: 14px;
}
.volume {
  width: clamp(55px, 8cqi, 96px);
  --thumb: 12px;
  --track: linear-gradient(to right, #51e0ba var(--level), transparent var(--level));
}
.volume:dir(rtl) {
  --track: linear-gradient(to left, #51e0ba var(--level), transparent var(--level));
}
.scrubber {
  width: 100%;
}
input[type='range']::-webkit-slider-runnable-track {
  background: var(--track) #ffffff59;
  height: 4px;
  border-radius: 3px;
}
input[type='range']::-moz-range-track {
  background: var(--track) #ffffff59;
  height: 4px;
  border-radius: 3px;
}
input[type='range']::-webkit-slider-thumb {
  appearance: none;
  background: white;
  box-shadow: 0 1px 5px #0007;
  border-radius: 50%;
  margin-top: calc(2px - var(--thumb) / 2);
  width: var(--thumb);
  height: var(--thumb);
}
input[type='range']::-moz-range-thumb {
  background: white;
  box-shadow: 0 1px 5px #0007;
  border: 0;
  width: var(--thumb);
  height: var(--thumb);
  border-radius: 50%;
}
.preparing,
.buffering {
  animation: spin 1s linear infinite;
}
.buffering {
  position: absolute;
  inset: 0;
  margin: auto;
  color: white;
  pointer-events: none;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.controls.idle {
  opacity: 0;
  pointer-events: none;
}
button {
  font: inherit;
  background: transparent;
  border: none;
  color: inherit;
  cursor: pointer;
  position: relative;
  justify-content: center;
  border-radius: 20px;
  min-width: 40px;
  padding: 0 7px;
  box-sizing: border-box;
  min-height: 40px;
  white-space: nowrap;
}
button[aria-pressed='true']::after {
  content: '';
  position: absolute;
  bottom: 5px;
  width: 18px;
  height: 3px;
  background: #48e2a6;
  border-radius: 2px;
}
button:hover {
  background: #ffffff26;
}
button[aria-expanded='true'] {
  color: #86f2d3;
  background: #4de2b829;
}
.quality-picker .menu-value,
.speed-picker .menu-value {
  min-width: 5ch;
}
button:focus-visible {
  outline: 2px solid white;
}
button:disabled {
  opacity: 0.55;
}
[role='status'] {
  position: absolute;
  inset-inline-end: 10px;
  bottom: calc(100% + 6px);
  width: max-content;
  max-width: min(330px, 88cqi);
  padding: 6px 10px;
  background: #080c14da;
  border-radius: 8px;
  pointer-events: none;
}
@container (max-width: 610px) {
  .volume,
  .menu-value {
    display: none;
  }
  button {
    min-width: 35px;
    padding: 0 4px;
  }
}
@container (max-width: 425px) {
  .duration {
    display: none;
  }
  .time {
    font-size: 11px;
    margin-inline-start: 2px;
  }
  button {
    min-width: min(10.8cqi, 36px);
    padding: 0;
  }
}
@container (max-width: 305px) {
  .time {
    display: none;
  }
  .control-row {
    justify-content: space-between;
  }
}
@media (prefers-reduced-motion: reduce) {
  .controls {
    transition: none;
  }
  .preparing,
  .buffering {
    animation: none;
  }
}
</style>

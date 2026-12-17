<script setup lang="ts">
import { computed, nextTick, onMounted, ref, useId, watch } from 'vue'

import { useElementSize } from '@vueuse/core'

import { Check, Search, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { COURSE_SPEEDS } from '@/utils/trainingCenterPlayback'

const props = defineProps<{
  stage: HTMLElement
  kind: 'language' | 'quality' | 'speed'
  selected: string
  targets: { code: string; nativeName: string }[]
  heights: number[]
  decodedHeight: number
}>()
const emit = defineEmits<{ choose: [value: string]; close: [] }>()
const { currentLanguage, t } = useLanguage()
const { height } = useElementSize(props.stage)
const listId = useId()
const search = ref<HTMLInputElement>()
const list = ref<HTMLElement>()
const query = ref('')
const title = computed(() => t(`trainingCenter.player.${props.kind}`))
const compact = computed(() => height.value > 0 && height.value < 285)
const searchable = computed(() => props.kind === 'language' && props.targets.length > 6)
const hint = computed(() => {
  if (props.kind === 'quality' && !props.heights.length) return t('trainingCenter.player.autoOnly')
  if (props.kind === 'language' && !props.targets.length)
    return t('trainingCenter.player.localOnly')
  return ''
})

interface Choice {
  value: string
  label: string
  labelKey?: string
  detail?: string
  lang?: string
}

const choices = computed<Choice[]>(() => {
  if (props.kind === 'speed') {
    return COURSE_SPEEDS.map((rate) => ({ value: String(rate), label: `${rate}×` }))
  }
  if (props.kind === 'quality') {
    return [
      {
        value: '-1',
        label: t('trainingCenter.player.auto'),
        labelKey: 'trainingCenter.player.auto',
        detail: props.decodedHeight ? `${props.decodedHeight}p` : undefined,
      },
      ...props.heights.map((size) => ({ value: String(size), label: `${size}p` })),
    ]
  }
  const locale = currentLanguage.value
  const names =
    typeof Intl.DisplayNames === 'function'
      ? new Intl.DisplayNames(locale, { type: 'language', fallback: 'none' })
      : undefined
  const targets = props.targets.map(({ code, nativeName }) => ({
    value: code,
    lang: code,
    label: nativeName,
    detail: names?.of(code) ?? nativeName,
  }))
  targets.sort((a, b) => {
    if (a.value === locale) return -1
    if (b.value === locale) return 1
    return a.detail.localeCompare(b.detail, locale)
  })
  return [
    {
      value: 'zh',
      label: t('trainingCenter.player.original'),
      labelKey: 'trainingCenter.player.original',
    },
    ...targets,
  ]
})

function normalize(text: string) {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
}

const filtered = computed(() => {
  const text = normalize(query.value.trim())
  if (!text) return choices.value
  return choices.value.filter(({ value, label, detail }) =>
    normalize(`${value} ${label} ${detail ?? ''}`).includes(text)
  )
})
const tabIndex = computed(() =>
  query.value.trim()
    ? 0
    : Math.max(
        0,
        filtered.value.findIndex((row) => row.value === props.selected)
      )
)
watch(query, () => {
  if (list.value) list.value.scrollTop = 0
})

function focusOption(index: number) {
  const box = list.value
  if (!box) return
  const rows = box.querySelectorAll<HTMLButtonElement>('[role="option"]')
  if (!rows.length) return
  const row = rows[(index + rows.length) % rows.length]
  row.focus({ preventScroll: true })
  const bottom = row.offsetTop + row.offsetHeight
  if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop
  else if (bottom > box.scrollTop + box.clientHeight) box.scrollTop = bottom - box.clientHeight
}

function chooseFirst(event: KeyboardEvent) {
  if (!event.isComposing && filtered.value.length) emit('choose', filtered.value[0].value)
}

onMounted(async () => {
  await nextTick()
  focusOption(tabIndex.value)
  if (search.value && !compact.value) search.value.focus({ preventScroll: true })
})
</script>

<template>
  <div
    class="player-menu"
    :class="[`${kind}-menu`, { compact }]"
    role="dialog"
    :aria-label="title"
    :style="{ maxHeight: `${Math.min(360, Math.max(68, (height || 440) - 84))}px` }"
  >
    <div
      v-if="!compact || !searchable"
      class="heading"
    >
      <slot />
      <span>{{ title }}</span>
      <button
        type="button"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X :size="16" />
      </button>
    </div>
    <label
      v-if="searchable"
      class="search"
    >
      <Search
        :size="15"
        aria-hidden="true"
      />
      <input
        ref="search"
        v-model="query"
        type="search"
        autocomplete="off"
        :aria-controls="listId"
        :aria-label="t('settings.language.promptSelectPlaceholder')"
        :placeholder="t('settings.language.promptSelectPlaceholder')"
        @keydown.down.prevent="focusOption(0)"
        @keydown.up.prevent="focusOption(-1)"
        @keydown.enter="chooseFirst"
      />
    </label>
    <div
      :id="listId"
      ref="list"
      class="choices"
      role="listbox"
      :aria-label="title"
    >
      <button
        v-for="(row, index) in filtered"
        :key="row.value"
        type="button"
        role="option"
        :aria-selected="row.value === selected"
        :value="row.value"
        :tabindex="index === tabIndex ? 0 : -1"
        @click="emit('choose', row.value)"
        @keydown.down.prevent="focusOption(index + 1)"
        @keydown.up.prevent="index === 0 && search ? search.focus() : focusOption(index - 1)"
        @keydown.home.prevent="focusOption(0)"
        @keydown.end.prevent="focusOption(-1)"
      >
        <span class="names">
          <I18nText
            v-if="row.labelKey"
            :k="row.labelKey"
            dense
          />
          <bdi
            v-else
            :lang="row.lang"
            >{{ row.label }}</bdi
          >
          <small v-if="row.detail && row.detail !== row.label">{{ row.detail }}</small>
        </span>
        <Check
          v-if="row.value === selected"
          :size="17"
          aria-hidden="true"
        />
      </button>
      <p
        v-if="!filtered.length"
        role="status"
      >
        <I18nText k="training.builder.findNone" />
      </p>
      <p v-else-if="hint">{{ hint }}</p>
    </div>
  </div>
</template>

<style scoped>
.player-menu {
  position: absolute;
  z-index: 3;
  inset-inline-end: clamp(10px, 7cqi, 88px);
  bottom: calc(100% + 6px);
  width: min(250px, 86cqi);
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  overflow: hidden;
  border-radius: 15px;
  border: 1px solid #ffffff24;
  background: rgb(15 21 32 / 96%);
  backdrop-filter: blur(18px);
  box-shadow: 0 8px 30px #0005;
  color: #f8fafc;
  font-size: 13px;
  line-height: 1.4;
}
.language-menu {
  width: min(294px, 86cqi);
}
.heading,
.search,
button,
.names {
  display: flex;
  align-items: center;
  gap: 9px;
}
.heading {
  padding: 8px 9px 6px 15px;
  font-size: 14px;
}
button,
input {
  font: inherit;
  color: inherit;
  border: 0;
  background: none;
}
.heading button {
  margin-inline-start: auto;
  padding: 7px;
  border-radius: 50%;
}
.search {
  border-radius: 8px;
  background: #ffffff10;
  color: #bdc7d7;
  padding: 7px 10px;
  margin: 0 10px 4px;
}
.search:focus-within {
  box-shadow: inset 0 0 0 1px #6adfc3;
}
input {
  color: white;
  width: 100%;
  min-width: 0;
  padding: 0;
  outline: none;
  font-weight: 400;
}
input::placeholder {
  color: #bcc5d4;
}
.choices {
  position: relative;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #ffffff42 transparent;
  padding: 5px 7px 7px;
}
.choices button {
  width: 100%;
  justify-content: space-between;
  border-radius: 8px;
  min-height: 39px;
  padding: 8px 10px;
  text-align: start;
  font-weight: 500;
}
.names {
  flex-wrap: wrap;
  gap: 1px 9px;
}
small,
p {
  font-size: 12px;
  color: #b8c4d4;
  font-weight: 400;
}
p {
  margin: 7px 10px;
}
button:hover {
  background: #ffffff14;
}
button[aria-selected='true'] {
  background: #4de2b81c;
  color: #86f2d3;
}
.player-menu button:focus-visible {
  outline: 2px solid #a7e9ff;
  outline-offset: -2px;
}
.compact .heading {
  padding-block: 1px;
}
.compact .search {
  margin: 4px 6px 0;
  padding-block: 5px;
}
.compact .choices {
  padding-block: 3px;
}
.compact .choices button {
  min-height: 33px;
  padding-block: 5px;
}
</style>

<script setup lang="ts">
import { FLOATING_TOOLBAR_MORANDI_COLORS } from '@/config/floatingToolbarColors'
import { TRAINING_TEXT_STROKE_NONE } from '@/config/trainingTextBubbles'

defineProps<{
  label: string
  value: string
  open: boolean
  kind: 'ink' | 'stroke'
  /** Offer "no outline"; `none` marks it as the current choice. */
  allowNone?: boolean
  none?: boolean
  noneLabelKey?: string
  /** Open the palette beside the button, for a vertical toolbar. */
  panel?: 'below' | 'side'
}>()

const emit = defineEmits<{
  toggle: []
  pick: [color: string]
}>()

function onCustom(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  emit('pick', target.value)
}
</script>

<template>
  <div
    class="text-color"
    :class="{ 'text-color--side': panel === 'side' }"
  >
    <button
      type="button"
      class="text-color__btn"
      :class="{ 'is-on': open }"
      :title="label"
      :aria-label="label"
      :aria-expanded="open"
      @click="emit('toggle')"
    >
      <span
        v-if="kind === 'ink' && !none"
        class="text-color__letter"
        :style="{ color: value }"
        >A</span
      >
      <span
        v-else
        class="text-color__ring"
        :class="{ 'is-none': none }"
        :style="none ? undefined : { borderColor: value }"
      />
    </button>
    <div
      v-if="open"
      class="text-color__panel"
    >
      <button
        v-if="allowNone"
        type="button"
        class="text-color__none"
        :class="{ 'is-current': none }"
        @click="emit('pick', TRAINING_TEXT_STROKE_NONE)"
      >
        <span
          class="text-color__ring is-none"
          aria-hidden="true"
        />
        <I18nText :k="noneLabelKey || 'training.builder.textNoStroke'" />
      </button>
      <div class="text-color__grid">
        <button
          v-for="color in FLOATING_TOOLBAR_MORANDI_COLORS"
          :key="`${kind}-${color}`"
          type="button"
          class="text-color__swatch"
          :class="{ 'is-current': !none && color === value }"
          :style="{ backgroundColor: color }"
          :aria-label="color"
          @click="emit('pick', color)"
        />
      </div>
      <input
        type="color"
        class="text-color__native"
        :value="value"
        :aria-label="label"
        @input="onCustom"
      />
    </div>
  </div>
</template>

<style scoped>
.text-color {
  position: relative;
}
.text-color__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.35rem;
  height: 1.35rem;
  border: 0;
  border-radius: 0.3rem;
  background: transparent;
  cursor: pointer;
}
.text-color__btn:hover,
.text-color__btn.is-on {
  background: #f5f5f4;
}
.text-color__ring.is-none {
  border-color: #d6d3d1;
  border-style: dashed;
  background: linear-gradient(
    to top right,
    transparent calc(50% - 1px),
    #b91c1c calc(50% - 1px),
    #b91c1c calc(50% + 1px),
    transparent calc(50% + 1px)
  );
}
.text-color__none {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 0.4rem;
  margin-bottom: 0.35rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  padding: 0.25rem 0.3rem;
  color: #44403c;
  font-size: 11.5px;
  cursor: pointer;
}
.text-color__none:hover,
.text-color__none.is-current {
  background: #f5f5f4;
  color: #1c1917;
}
.text-color__letter {
  font-size: 0.78rem;
  font-weight: 800;
  line-height: 1;
}
.text-color__ring {
  width: 0.72rem;
  height: 0.72rem;
  border: 2px solid #1c1917;
  border-radius: 2px;
  background: #fffef8;
}
.text-color__panel {
  position: absolute;
  top: calc(100% + 0.28rem);
  right: 0;
  z-index: 6;
  width: 8.6rem;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
  padding: 0.4rem;
  box-shadow:
    0 4px 6px -1px rgb(0 0 0 / 0.07),
    0 2px 4px -2px rgb(0 0 0 / 0.05);
}
.text-color--side .text-color__panel {
  top: 0;
  right: calc(100% + 0.28rem);
}
.text-color__grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 0.22rem;
}
.text-color__swatch {
  width: 100%;
  aspect-ratio: 1;
  border: 1px solid #e7e5e4;
  border-radius: 2px;
  padding: 0;
  cursor: pointer;
}
.text-color__swatch.is-current {
  outline: 2px solid #1c1917;
  outline-offset: 1px;
}
.text-color__native {
  display: block;
  width: 100%;
  height: 1.35rem;
  margin-top: 0.35rem;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}
</style>

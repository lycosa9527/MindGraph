<script setup lang="ts">
import { X } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'

export type TrainingSideTab = 'props' | 'anim' | 'interact'

withDefaults(
  defineProps<{
    tab: TrainingSideTab
    tabs?: TrainingSideTab[]
    closable?: boolean
  }>(),
  { tabs: () => ['props', 'anim', 'interact'], closable: true }
)

const emit = defineEmits<{
  tab: [tab: TrainingSideTab]
  close: []
}>()

const LABELS: Record<TrainingSideTab, string> = {
  props: 'training.builder.propsPane',
  anim: 'training.builder.sideAnim',
  interact: 'training.builder.groupInteract',
}

const { t } = useLanguage()
</script>

<template>
  <aside class="side-column">
    <header class="side-column__head">
      <div
        class="side-column__tabs"
        role="tablist"
      >
        <button
          v-for="name in tabs"
          :key="name"
          type="button"
          class="side-column__tab"
          role="tab"
          :class="{ 'is-on': tab === name }"
          :aria-selected="tab === name"
          @click="emit('tab', name)"
        >
          <I18nText :k="LABELS[name]" />
        </button>
      </div>
      <button
        v-if="closable"
        type="button"
        class="side-column__close"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X
          :size="15"
          aria-hidden="true"
        />
      </button>
    </header>
    <div class="side-column__body">
      <slot />
    </div>
  </aside>
</template>

<style scoped>
.side-column {
  display: flex;
  width: 18.5rem;
  min-height: 0;
  flex-shrink: 0;
  flex-direction: column;
  align-self: stretch;
  border-left: 1px solid #e7e5e4;
  background: #fff;
  color: #1c1917;
}
.side-column__head {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  height: 2.5rem;
  padding: 0 0.4rem 0 0.55rem;
  border-bottom: 1px solid #e7e5e4;
}
.side-column__tabs {
  display: flex;
  min-width: 0;
  flex: 1;
  gap: 0.15rem;
}
.side-column__tab {
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  padding: 0.45rem 0.35rem 0.4rem;
  color: #78716c;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.side-column__tab.is-on {
  border-bottom-color: #1c1917;
  color: #1c1917;
}
.side-column__close {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 1.6rem;
  height: 1.6rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
}
.side-column__close:hover {
  background: #f5f5f4;
  color: #1c1917;
}
.side-column__body {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
}
.side-column__body > :deep(*) {
  min-height: 0;
}
</style>

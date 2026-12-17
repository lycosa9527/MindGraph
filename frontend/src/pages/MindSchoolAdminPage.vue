<script setup lang="ts">
import { computed } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { managementSections } from '@/router/trainingCenter'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { t } = useLanguage()
const options = managementSections.map(({ name, label }) => ({ value: name, labelKey: label }))
const selected = computed(() => options.find(({ value }) => value === route.name)?.value)

async function switchSection(name: (typeof options)[number]['value']) {
  if (!auth.isSuperAdmin || name === selected.value) return
  // Only the confirmed route selects a segment; an editor may cancel navigation.
  await router.push({ name })
}

function moveFocus(event: KeyboardEvent) {
  if (!(event.currentTarget instanceof HTMLElement)) return
  const buttons = Array.from(event.currentTarget.querySelectorAll('button'))
  const index = buttons.findIndex((button) => button === event.target)
  if (index === -1) return
  const rtl = getComputedStyle(event.currentTarget).direction === 'rtl'
  const step = (event.key === 'ArrowRight') !== rtl ? 1 : -1
  const next = buttons[(index + step + buttons.length) % buttons.length]
  next.focus()
  next.click()
}
</script>

<template>
  <div class="school-admin">
    <div
      v-if="auth.isSuperAdmin && selected"
      class="switcher"
      @keydown.left.prevent="moveFocus"
      @keydown.right.prevent="moveFocus"
    >
      <AdminSwissSegmented
        :model-value="selected"
        :options="options"
        :aria-label="t('sidebar.mindSchoolAdmin')"
        block
        @update:model-value="switchSection"
      />
    </div>
    <RouterView />
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.school-admin {
  display: flex;
  flex-direction: column;
  background: #f5f7fb;
  container-type: inline-size;
}
.switcher {
  --swiss-inset: #e7edf6;
  --swiss-muted: #445775;
  --swiss-ink: #2055cf;
  --swiss-hover: #f4f7fc;
  width: min(100%, 620px);
  box-sizing: border-box;
  margin-inline: auto;
  padding: clamp(16px, 3cqi, 32px) clamp(14px, 3cqi, 36px) 0;
}
.switcher .admin-swiss-segmented {
  padding: 4px;
  border: 0;
  border-radius: 14px;
  box-sizing: border-box;
}
.switcher :deep(.admin-swiss-segment) {
  border: 0;
  border-radius: 10px;
  min-height: 42px;
  padding: 8px 4px;
  font-size: 14px;
  white-space: normal;
  overflow-wrap: anywhere;
}
.switcher :deep(.admin-swiss-segment:focus-visible) {
  outline-color: currentColor;
}
</style>

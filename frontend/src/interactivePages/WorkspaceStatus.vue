<script setup lang="ts">
import { X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import PublicationLink from './PublicationLink.vue'
import type { WorkspaceSession } from './workspaceSessions'

const props = defineProps<{ session: WorkspaceSession }>()
const { t } = useLanguage()
const { problem, error, success, busy, saving, save, savedLink, pageHtml } = props.session
</script>

<template>
  <div
    v-if="problem || error || success"
    class="status"
    :class="{ problem: error || problem }"
    role="status"
  >
    <template v-if="problem">
      <I18nText :k="`canvas.web.${problem}`" />
      <button
        v-if="problem === 'saveProblem'"
        :disabled="!!busy || saving"
        @click="save()"
      >
        <I18nText k="canvas.web.retry" />
      </button>
      <button
        :disabled="!!busy || saving"
        @click="save(true)"
      >
        <I18nText k="canvas.web.saveCopy" />
      </button>
    </template>
    <template v-else>
      {{ error || success }}
      <PublicationLink
        v-if="!error && savedLink && !pageHtml"
        :key="savedLink.path"
        :receipt="savedLink"
      />
      <button
        :aria-label="t('common.close')"
        @click="error = success = ''"
      >
        <X :size="15" />
      </button>
    </template>
  </div>
</template>

<style scoped>
.status {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  color: #146338;
  background: #ebf8f0;
}
.problem {
  background: #fff1ec;
  color: #a73523;
}
button {
  display: inline-flex;
  align-items: center;
  padding: 5px 10px;
  font: inherit;
  font-weight: 600;
  background: transparent;
  border: 0;
  border-radius: 8px;
  cursor: pointer;
  color: inherit;
}
button:hover:not(:disabled),
button:focus-visible {
  background: #ffffffb0;
}
button:disabled {
  opacity: 0.55;
  cursor: default;
}
</style>

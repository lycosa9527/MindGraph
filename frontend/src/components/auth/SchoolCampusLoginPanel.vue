<script setup lang="ts">
/**
 * 校外登录: contact us to connect a school.
 */
import { onMounted, ref } from 'vue'

import { Handshake, Loader2 } from '@lucide/vue'

import SchoolSsoJoinModal from '@/components/auth/SchoolSsoJoinModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import { type SchoolSsoJoin, fetchSchoolSsoPortal } from '@/utils/schoolSsoPortal'

const origin = ref('')
const join = ref<SchoolSsoJoin>({
  name_key: 'auth.schoolSso.joinUs',
  hint_key: 'auth.schoolSso.joinHint',
  jump_url_template: '',
  callback_url_template: '',
})
const loading = ref(true)
const joinModalOpen = ref(false)

onMounted(() => {
  void fetchSchoolSsoPortal()
    .then((portal) => {
      origin.value = portal.origin
      join.value = portal.join
    })
    .finally(() => {
      loading.value = false
    })
})

function pickJoin(): void {
  joinModalOpen.value = true
}
</script>

<template>
  <div class="school-sso-panel">
    <p class="school-sso-panel__hint">
      <I18nText k="auth.landing.schoolHint" />
    </p>
    <div
      v-if="loading"
      class="school-sso-panel__loading"
    >
      <Loader2
        class="school-sso-panel__spin"
        aria-hidden="true"
      />
    </div>
    <button
      v-else
      type="button"
      class="school-sso-panel__join"
      :class="{ 'school-sso-panel__join--active': joinModalOpen }"
      @click="pickJoin"
    >
      <Handshake
        class="school-sso-panel__icon"
        aria-hidden="true"
      />
      <I18nText :k="join.name_key || 'auth.schoolSso.joinUs'" />
    </button>
    <SchoolSsoJoinModal
      v-model="joinModalOpen"
      :join="join"
      :origin="origin"
    />
  </div>
</template>

<style scoped>
.school-sso-panel {
  padding: 0.15rem 0 0.5rem;
}

.school-sso-panel__hint {
  margin: 0 0 0.85rem;
  color: #475569;
  font-size: 0.8125rem;
  line-height: 1.45;
}

.school-sso-panel__loading {
  display: flex;
  justify-content: center;
  padding: 1.25rem 0;
}

.school-sso-panel__spin {
  width: 1.15rem;
  height: 1.15rem;
  color: #64748b;
  animation: school-sso-spin 0.8s linear infinite;
}

.school-sso-panel__join {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  margin: 0 0 0.85rem;
  padding: 0.75rem 0.85rem;
  border: 1px solid #e2e8f0;
  border-radius: 0.85rem;
  background: #f8fafc;
  color: #1e293b;
  font-size: 0.9rem;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}

.school-sso-panel__join--active {
  border-color: #c7d2fe;
  background: #eef2ff;
  color: #4338ca;
}

.school-sso-panel__icon {
  width: 1.05rem;
  height: 1.05rem;
  flex-shrink: 0;
}

@keyframes school-sso-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>

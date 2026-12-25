<script setup lang="ts">
/**
 * 校外登录: pick a connected school, or 加入我们.
 */
import { computed, onMounted, ref, watch } from 'vue'

import { Building2, Handshake, Loader2 } from '@lucide/vue'

import SchoolSsoJoinModal from '@/components/auth/SchoolSsoJoinModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type SchoolSsoJoin,
  type SchoolSsoSchool,
  fetchSchoolSsoPortal,
  schoolSsoCallbackUrl,
  schoolSsoJumpUrl,
  schoolSsoPickHintKey,
  schoolSsoPickToastKey,
  schoolSsoSchoolName,
  schoolSsoStartsOAuth,
} from '@/utils/schoolSsoPortal'

const JOIN_SLUG = 'join'

const notify = useNotifications()
const schools = ref<SchoolSsoSchool[]>([])
const origin = ref('')
const join = ref<SchoolSsoJoin>({
  name_key: 'auth.schoolSso.joinUs',
  hint_key: 'auth.schoolSso.joinHint',
  jump_url_template: '',
  callback_url_template: '',
})
const loading = ref(true)
const selectedSlug = ref<string | null>(null)
const joinModalOpen = ref(false)

const selectedSchool = computed(
  () => schools.value.find((row) => row.slug === selectedSlug.value) || null
)
const joinSelected = computed(() => selectedSlug.value === JOIN_SLUG)
const selectedOauth = computed(() =>
  selectedSchool.value ? schoolSsoStartsOAuth(selectedSchool.value) : false
)
const selectedJumpUrl = computed(() =>
  selectedSchool.value ? schoolSsoJumpUrl(selectedSchool.value, origin.value) : ''
)
const selectedCallbackUrl = computed(() =>
  selectedSchool.value ? schoolSsoCallbackUrl(selectedSchool.value, origin.value) : ''
)
const selectedUrlLabelKey = computed(() =>
  selectedOauth.value ? 'auth.schoolSso.startUrlLabel' : 'auth.schoolSso.jumpUrlLabel'
)

onMounted(() => {
  void fetchSchoolSsoPortal()
    .then((portal) => {
      schools.value = portal.schools
      origin.value = portal.origin
      join.value = portal.join
    })
    .finally(() => {
      loading.value = false
    })
})

function pickSchool(school: SchoolSsoSchool): void {
  joinModalOpen.value = false
  selectedSlug.value = school.slug
  const toastKey = schoolSsoPickToastKey(school)
  if (toastKey) {
    notify.infoKey(toastKey, 6000)
  }
}

function pickJoin(): void {
  selectedSlug.value = JOIN_SLUG
  joinModalOpen.value = true
}

watch(joinModalOpen, (open) => {
  if (!open && selectedSlug.value === JOIN_SLUG) {
    selectedSlug.value = null
  }
})

async function copyUrl(value: string): Promise<void> {
  if (!value) {
    return
  }
  try {
    await navigator.clipboard.writeText(value)
    notify.successKey('auth.schoolSso.copied', 2500)
  } catch {
    notify.errorKey('auth.schoolSso.copyFailed', 2500)
  }
}

function continueOauth(): void {
  const school = selectedSchool.value
  if (!school || !school.ready || !schoolSsoStartsOAuth(school)) {
    return
  }
  const startUrl = schoolSsoJumpUrl(school, origin.value)
  if (startUrl) {
    window.location.assign(startUrl)
  }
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
    <ul
      v-else
      class="school-sso-panel__list"
    >
      <li
        v-for="school in schools"
        :key="school.slug"
      >
        <button
          type="button"
          class="school-sso-panel__school"
          :class="{ 'school-sso-panel__school--active': selectedSlug === school.slug }"
          @click="pickSchool(school)"
        >
          <Building2
            class="school-sso-panel__icon"
            aria-hidden="true"
          />
          <span v-if="schoolSsoSchoolName(school)">{{ schoolSsoSchoolName(school) }}</span>
          <I18nText
            v-else
            :k="school.name_key"
          />
        </button>
      </li>
      <li>
        <button
          type="button"
          class="school-sso-panel__school"
          :class="{ 'school-sso-panel__school--active': joinSelected }"
          @click="pickJoin"
        >
          <Handshake
            class="school-sso-panel__icon"
            aria-hidden="true"
          />
          <I18nText :k="join.name_key || 'auth.schoolSso.joinUs'" />
        </button>
      </li>
    </ul>
    <SchoolSsoJoinModal
      v-model="joinModalOpen"
      :join="join"
      :origin="origin"
    />
    <p
      v-if="selectedSchool && !selectedSchool.ready"
      class="school-sso-panel__status"
    >
      <I18nText k="auth.schoolSso.notReady" />
    </p>
    <p
      v-else-if="selectedSchool"
      class="school-sso-panel__status"
    >
      <I18nText :k="schoolSsoPickHintKey(selectedSchool)" />
    </p>
    <div
      v-if="selectedSchool && selectedJumpUrl"
      class="school-sso-panel__url"
    >
      <p class="school-sso-panel__status">
        <I18nText :k="selectedUrlLabelKey" />
      </p>
      <code class="school-sso-panel__code">{{ selectedJumpUrl }}</code>
      <button
        type="button"
        class="school-sso-panel__copy"
        @click="copyUrl(selectedJumpUrl)"
      >
        <I18nText k="auth.schoolSso.copy" />
      </button>
    </div>
    <div
      v-if="selectedSchool && selectedCallbackUrl"
      class="school-sso-panel__url"
    >
      <p class="school-sso-panel__status">
        <I18nText k="auth.schoolSso.callbackUrlLabel" />
      </p>
      <code class="school-sso-panel__code">{{ selectedCallbackUrl }}</code>
      <button
        type="button"
        class="school-sso-panel__copy"
        @click="copyUrl(selectedCallbackUrl)"
      >
        <I18nText k="auth.schoolSso.copy" />
      </button>
    </div>
    <button
      v-if="selectedSchool && selectedSchool.ready && selectedOauth"
      type="button"
      class="school-sso-panel__continue"
      @click="continueOauth"
    >
      <I18nText k="auth.schoolSso.oauthContinue" />
    </button>
  </div>
</template>

<style scoped>
.school-sso-panel {
  padding: 0.15rem 0 0.5rem;
}

.school-sso-panel__hint,
.school-sso-panel__status {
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

.school-sso-panel__list {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  margin: 0 0 0.85rem;
  padding: 0;
  list-style: none;
}

.school-sso-panel__school {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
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

.school-sso-panel__school--active {
  border-color: #c7d2fe;
  background: #eef2ff;
  color: #4338ca;
}

.school-sso-panel__icon {
  width: 1.05rem;
  height: 1.05rem;
  flex-shrink: 0;
}

.school-sso-panel__url {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  margin-bottom: 0.75rem;
}

.school-sso-panel__code {
  display: block;
  padding: 0.55rem 0.65rem;
  border: 1px solid #e2e8f0;
  border-radius: 0.65rem;
  background: #f8fafc;
  color: #1e293b;
  font-size: 0.75rem;
  line-height: 1.4;
  word-break: break-all;
}

.school-sso-panel__copy,
.school-sso-panel__continue {
  align-self: flex-start;
  padding: 0.4rem 0.75rem;
  border: 1px solid #c7d2fe;
  border-radius: 999px;
  background: #eef2ff;
  color: #4338ca;
  font-size: 0.8125rem;
  font-weight: 600;
  cursor: pointer;
}

.school-sso-panel__continue {
  margin-top: 0.15rem;
  background: #4338ca;
  border-color: #4338ca;
  color: #fff;
}

@keyframes school-sso-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>

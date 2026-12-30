<script setup lang="ts">
/**
 * Role control — assign bound schools to one invited expert.
 */
import { ref } from 'vue'

import { Building2 } from '@lucide/vue'

import AdminUserSchoolBindings from '@/components/admin/AdminUserSchoolBindings.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassCard from '@/components/common/SwissGlassCard.vue'
import { useLanguage, useNotifications } from '@/composables'

const visible = defineModel<boolean>('visible', { required: true })

const props = defineProps<{
  userId: number | null
  memberName: string
}>()

const emit = defineEmits<{
  saved: []
}>()

const { t } = useLanguage()
const notify = useNotifications()

const bindingsRef = ref<InstanceType<typeof AdminUserSchoolBindings> | null>(null)
const saving = ref(false)

function closeDialog(): void {
  visible.value = false
}

async function saveBindings(): Promise<void> {
  if (props.userId == null || saving.value || !bindingsRef.value) {
    return
  }
  saving.value = true
  try {
    const ok = await bindingsRef.value.saveBindings()
    if (!ok) {
      return
    }
    notify.successKey('admin.userSchoolBindingSaveSuccess')
    emit('saved')
    closeDialog()
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <SwissGlassCard
    v-model="visible"
    :ribbon="t('swissGlass.hero.adminRoleSchoolBinding.ribbon')"
    ribbon-key="swissGlass.hero.adminRoleSchoolBinding.ribbon"
    :title="t('swissGlass.hero.adminRoleSchoolBinding.title')"
    title-key="swissGlass.hero.adminRoleSchoolBinding.title"
    :line1="t('swissGlass.hero.adminRoleSchoolBinding.line1')"
    line1-key="swissGlass.hero.adminRoleSchoolBinding.line1"
    :line2="memberName"
    :icon="Building2"
    card-class="swiss-glass-card--wide"
  >
    <AdminUserSchoolBindings
      v-if="userId != null && visible"
      ref="bindingsRef"
      :user-id="userId"
      :active="visible"
      appearance="swiss"
    />
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="closeDialog"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="saving || userId == null"
          @click="saveBindings"
        >
          <I18nText k="common.save" />
        </button>
      </div>
    </template>
  </SwissGlassCard>
</template>

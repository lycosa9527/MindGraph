<script setup lang="ts">
/**
 * School modal — public hostname prefix under mindspringedu.com.
 */
import { computed } from 'vue'

import { useLanguage } from '@/composables'
import { useFeatureFlagsStore } from '@/stores/featureFlags'

const publicSubdomainEdit = defineModel<string>('publicSubdomainEdit', { required: true })

const props = defineProps<{
  readOnly?: boolean
}>()

const { t } = useLanguage()
const flags = useFeatureFlagsStore()

const parentDomain = computed(
  () => flags.flags?.school_public_domain?.trim() || 'mindspringedu.com'
)

const previewHost = computed(() => {
  const slug = publicSubdomainEdit.value.trim().toLowerCase()
  if (!slug) {
    return ''
  }
  return `${slug}.${parentDomain.value}`
})

const labelClass =
  'mindbot-section-label mindbot-swiss-section-label shrink-0 text-[11px] font-semibold tracking-[0.14em] sm:w-[178px]'
</script>

<template>
  <div
    class="mindbot-section-card mindbot-section-card--compact mindbot-swiss-inset rounded-sm border border-[var(--mindbot-swiss-border)] bg-[var(--mindbot-swiss-inset)] p-3 sm:p-4"
  >
    <div class="flex flex-col gap-3 sm:flex-row sm:items-start">
      <span :class="labelClass"><I18nText k="admin.schoolDomainLabel" /></span>
      <div class="flex-1 min-w-0 max-w-2xl space-y-1.5">
        <div class="flex flex-col gap-2 sm:flex-row sm:items-center">
          <el-input
            v-model="publicSubdomainEdit"
            :placeholder="t('admin.schoolDomainPlaceholder')"
            :disabled="props.readOnly"
            maxlength="63"
            clearable
            class="mindbot-swiss-input flex-1 min-w-0"
          />
          <span class="mindbot-swiss-hint text-sm shrink-0">.{{ parentDomain }}</span>
        </div>
        <p
          v-if="previewHost"
          class="mindbot-swiss-hint text-xs m-0 leading-relaxed"
        >
          <I18nText
            k="admin.schoolDomainPreview"
            :params="{ host: previewHost }"
          />
        </p>
        <p
          v-else
          class="mindbot-swiss-hint text-xs m-0 leading-relaxed"
        >
          <I18nText k="admin.schoolDomainEmpty" />
        </p>
        <p class="mindbot-swiss-hint text-xs m-0 leading-relaxed">
          <I18nText k="admin.schoolDomainHint" />
        </p>
      </div>
    </div>
  </div>
</template>

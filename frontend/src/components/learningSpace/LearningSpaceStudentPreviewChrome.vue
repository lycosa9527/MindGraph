<script setup lang="ts">
/**
 * Teacher whole-shell student preview: banner around the real student UI.
 * Layout follows the teacher's current device (desktop vs /m/ route) — no dual preview toggle.
 */
import { storeToRefs } from 'pinia'

import { useLearningSpaceStore } from '@/stores/learningSpace'

const ls = useLearningSpaceStore()
const { previewClass } = storeToRefs(ls)
</script>

<template>
  <div
    class="ls-student-preview"
    data-testid="learning-student-preview"
  >
    <div
      class="ls-student-preview__banner"
      role="status"
    >
      <div class="ls-student-preview__banner-left">
        <strong><I18nText k="learningSpace.previewBannerTitle" /></strong>
        <span
          v-if="previewClass"
          class="ls-student-preview__banner-sub"
        >
          · {{ previewClass.name }}
        </span>
        <span class="ls-student-preview__banner-sub">
          · <I18nText k="learningSpace.previewBannerHint" />
        </span>
      </div>
      <button
        type="button"
        class="ls-btn ls-btn--sm ls-student-preview__exit"
        data-testid="learning-preview-exit"
        @click="ls.exitStudentPreview()"
      >
        <I18nText k="learningSpace.previewExit" />
      </button>
    </div>
    <div
      class="ls-student-preview__frame"
      data-testid="learning-preview-frame"
    >
      <slot />
    </div>
  </div>
</template>

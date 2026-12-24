<script setup lang="ts">
/**
 * Set expiry and a unique-viewer cap, then copy an interactive-page share link.
 */
import { computed, ref, watch } from 'vue'

import { Share2 } from '@lucide/vue'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  type CourseShareExpirePreset,
  type LibraryCourseResource,
  copyLibraryCourseResourceLink,
  courseShareExpirePresetFromSaved,
  courseShareExpiresAtForCopy,
  courseShareHasExpired,
  updateLibraryCourseResourceShare,
} from '@/utils/libraryCourseResources'

const VIEWER_UNLIMITED = 'unlimited'
const VIEWER_PRESETS = ['10', '20', '50', '100']

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  course: LibraryCourseResource | null
}>()

const emit = defineEmits<{
  saved: [row: LibraryCourseResource]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const expirePreset = ref<CourseShareExpirePreset>('1d')
const maxViewers = ref(VIEWER_UNLIMITED)
const seededExpirePreset = ref<CourseShareExpirePreset>('1d')
const seededMaxViewers = ref(VIEWER_UNLIMITED)
const saving = ref(false)

const viewerCount = computed(() => props.course?.share_viewer_count ?? 0)
const expireOptions = computed(() => [
  { value: '1d' as const, labelKey: 'sidebar.resource.courseResourceShareExpire1Day' },
  { value: '7d' as const, labelKey: 'sidebar.resource.courseResourceShareExpire7Day' },
  { value: '30d' as const, labelKey: 'sidebar.resource.courseResourceShareExpire30Day' },
  { value: 'never' as const, labelKey: 'sidebar.resource.courseResourceShareExpireNever' },
])
const viewerOptions = computed(() => {
  const saved = props.course?.share_max_viewers
  const values = [...VIEWER_PRESETS]
  if (typeof saved === 'number' && saved >= 1 && !values.includes(String(saved))) {
    values.push(String(saved))
    values.sort((left, right) => Number(left) - Number(right))
  }
  return [
    {
      value: VIEWER_UNLIMITED,
      label: t('sidebar.resource.courseResourceShareMaxViewersUnlimited'),
      labelKey: 'sidebar.resource.courseResourceShareMaxViewersUnlimited',
    },
    ...values.map((count) => ({
      value: count,
      label: t('sidebar.resource.courseResourceShareMaxViewersN', { n: Number(count) }),
      labelKey: 'sidebar.resource.courseResourceShareMaxViewersN',
      labelParams: { n: Number(count) },
    })),
  ]
})

function seedFromCourse(course: LibraryCourseResource | null): void {
  expirePreset.value = courseShareExpirePresetFromSaved(course?.share_expires_at)
  maxViewers.value =
    typeof course?.share_max_viewers === 'number' && course.share_max_viewers >= 1
      ? String(course.share_max_viewers)
      : VIEWER_UNLIMITED
  seededExpirePreset.value = expirePreset.value
  seededMaxViewers.value = maxViewers.value
}

watch(
  () => [open.value, props.course] as const,
  ([visible, course]) => {
    if (visible) {
      seedFromCourse(course)
    }
  }
)

function viewersCap(): number | null {
  const value = Number(maxViewers.value)
  return Number.isFinite(value) && value >= 1 ? value : null
}

async function copySavedLink(sharePath: string): Promise<void> {
  const ok = await copyLibraryCourseResourceLink(sharePath)
  if (!ok) {
    notify.errorKey('sidebar.resource.courseResourceCopyFailed')
    return
  }
  notify.successKey('sidebar.resource.courseResourceCopied')
  open.value = false
}

async function copyLink(): Promise<void> {
  const course = props.course
  if (!course) {
    return
  }
  const presetUnchanged = expirePreset.value === seededExpirePreset.value
  const viewersUnchanged = maxViewers.value === seededMaxViewers.value
  if (presetUnchanged && viewersUnchanged && !courseShareHasExpired(course.share_expires_at)) {
    await copySavedLink(course.share_path)
    return
  }
  saving.value = true
  const saved = await updateLibraryCourseResourceShare(course.id, {
    share_expires_at: courseShareExpiresAtForCopy(
      expirePreset.value,
      course.share_expires_at,
      presetUnchanged
    ),
    share_max_viewers: viewersCap(),
  })
  saving.value = false
  if (!saved) {
    notify.errorKey('sidebar.resource.courseResourceShareSaveFailed')
    return
  }
  emit('saved', saved)
  await copySavedLink(saved.share_path)
}
</script>

<template>
  <SwissGlassDialog
    v-model="open"
    :ribbon="t('sidebar.resource.courseResourceShareRibbon')"
    :title="t('sidebar.resource.courseResourceShareTitle')"
    :line1="t('sidebar.resource.courseResourceShareLine')"
    :icon="Share2"
    width="min(440px, 92vw)"
  >
    <div class="course-share-form">
      <div class="course-share-label">
        <I18nText k="sidebar.resource.courseResourceShareExpires" />
        <AdminSwissSegmented
          v-model="expirePreset"
          block
          :options="expireOptions"
          :aria-label="t('sidebar.resource.courseResourceShareExpires')"
        />
      </div>
      <label class="course-share-label">
        <I18nText k="sidebar.resource.courseResourceShareMaxViewers" />
        <TrainingStoneSelect
          v-model="maxViewers"
          :options="viewerOptions"
          :aria-label="t('sidebar.resource.courseResourceShareMaxViewers')"
        />
        <span class="course-share-hint">
          <I18nText
            k="sidebar.resource.courseResourceShareViewerCount"
            :params="{ n: viewerCount }"
          />
        </span>
      </label>
    </div>
    <template #footer>
      <div class="course-share-footer">
        <button
          type="button"
          class="course-share-copy"
          :disabled="saving || !course"
          @click="copyLink"
        >
          <I18nText k="sidebar.resource.courseResourceCopyLink" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.course-share-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.course-share-label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: #44403c;
  font-size: 13px;
  font-weight: 500;
}

.course-share-hint {
  color: #a8a29e;
  font-size: 12px;
  font-weight: 400;
}

.course-share-footer {
  display: flex;
  justify-content: flex-end;
}

.course-share-copy {
  border: 0;
  border-radius: 10px;
  background: #1c1917;
  color: #fff;
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.course-share-copy:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>

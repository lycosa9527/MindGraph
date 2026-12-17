<script setup lang="ts">
/**
 * Teacher learning-space create-class dialog (same admin API fields, no /admin redirect).
 */
import { computed, ref, watch } from 'vue'

import AdminLearningSpaceModal from '@/components/admin/AdminLearningSpaceModal.vue'
import { useLanguage, useNotifications } from '@/composables'
import { isCreateClassFormReady } from '@/composables/learningSpace/classAdminForm'
import type { LearningPilot } from '@/utils/learningSpaceApi'
import { createAdminClass, listAdminPilots } from '@/utils/learningSpaceApi'

const visible = defineModel<boolean>({ required: true })

const emit = defineEmits<{
  created: [payload: { id: number; name: string; class_code: string; teacher_user_id: number }]
}>()

const { t } = useLanguage()
const notify = useNotifications()

const className = ref('')
const pilotTeacherId = ref<number | ''>('')
const maxStudents = ref(60)
const pilots = ref<LearningPilot[]>([])
const saving = ref(false)

const enabledPilots = computed(() => pilots.value.filter((p) => p.enabled))

const submitDisabled = computed(
  () =>
    saving.value ||
    !enabledPilots.value.length ||
    !className.value.trim() ||
    pilotTeacherId.value === ''
)

const formReady = computed(() =>
  isCreateClassFormReady({
    name: className.value,
    teacherUserId: Number(pilotTeacherId.value),
    maxStudents: maxStudents.value,
  })
)

function pilotLabel(pilot: LearningPilot): string {
  const name = pilot.teacher_name?.trim() || '—'
  const org = pilot.organization_name?.trim()
  return org ? `${name} · ${org}` : name
}

function resetForm(): void {
  className.value = ''
  pilotTeacherId.value = ''
  maxStudents.value = 60
}

async function loadPilots(): Promise<void> {
  try {
    const res = await listAdminPilots()
    pilots.value = res.items
  } catch {
    notify.errorKey('learningSpace.loadFailed')
    pilots.value = []
  }
}

watch(
  visible,
  (open) => {
    if (open) {
      resetForm()
      void loadPilots()
    }
  },
  { immediate: true }
)

function onClose(): void {
  visible.value = false
}

async function onSubmit(): Promise<void> {
  const teacherId = Number(pilotTeacherId.value)
  if (
    !isCreateClassFormReady({
      name: className.value,
      teacherUserId: teacherId,
      maxStudents: maxStudents.value,
    })
  ) {
    notify.warningKey('learningSpace.fillClassFields')
    return
  }
  if (!enabledPilots.value.length) {
    notify.warningKey('learningSpace.needEnabledPilot')
    return
  }
  saving.value = true
  try {
    const result = await createAdminClass({
      name: className.value.trim(),
      teacher_user_id: teacherId,
      max_students: maxStudents.value || 60,
    })
    notify.successKey('learningSpace.classCreated')
    emit('created', result)
    visible.value = false
    resetForm()
  } catch {
    notify.errorKey('learningSpace.createClassFailed')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AdminLearningSpaceModal
    v-model="visible"
    :title="t('learningSpace.createClassTitle')"
    :hint="t('learningSpace.createClassHint')"
    @close="onClose"
  >
    <div
      data-testid="learning-create-class-modal"
      class="ls-form-grid"
    >
      <label class="ls-field">
        <I18nText k="admin.learningSpace.className" />
        <input
          v-model="className"
          data-testid="learning-create-class-name"
          type="text"
          class="ls-control ls-control--block"
          :placeholder="t('admin.learningSpace.className')"
        />
      </label>

      <div class="ls-form-grid">
        <label class="ls-field">
          <I18nText k="learningSpace.selectPilotTeacher" />
          <select
            v-model="pilotTeacherId"
            data-testid="learning-create-class-pilot"
            class="ls-control ls-control--block ls-control--select"
          >
            <option value="">
              <I18nText k="learningSpace.selectPilotTeacher" />
            </option>
            <option
              v-for="p in enabledPilots"
              :key="p.id"
              :value="p.teacher_user_id"
            >
              {{ pilotLabel(p) }}
            </option>
          </select>
        </label>
        <label class="ls-field">
          <I18nText k="learningSpace.maxStudents" />
          <input
            v-model.number="maxStudents"
            data-testid="learning-create-class-max"
            type="number"
            class="ls-control ls-control--block ls-control--narrow"
            min="1"
            max="200"
          />
        </label>
      </div>

      <p
        v-if="!enabledPilots.length"
        class="ls-muted"
      >
        <I18nText k="learningSpace.needEnabledPilot" />
      </p>

      <footer class="ls-modal__foot">
        <button
          type="button"
          class="ls-btn ls-btn--ghost"
          :disabled="saving"
          @click="onClose"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="ls-btn ls-btn--primary"
          data-testid="learning-create-class-submit"
          :disabled="submitDisabled || !formReady"
          @click="onSubmit"
        >
          <I18nText k="learningSpace.createClass" />
        </button>
      </footer>
    </div>
  </AdminLearningSpaceModal>
</template>
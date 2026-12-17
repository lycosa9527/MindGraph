<script setup lang="ts">
/**
 * Teacher Learning Space: dashboard, assignments, class roster.
 * Data and loads live on the Learning Space store.
 */
import { computed, ref } from 'vue'

import { storeToRefs } from 'pinia'

import { AlertTriangle, ArrowLeft, Clock3, FileText, Users } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import LearningSpaceCreateClassModal from '@/components/learningSpace/LearningSpaceCreateClassModal.vue'
import LearningSpaceCreditLine from '@/components/learningSpace/LearningSpaceCreditLine.vue'
import LearningSpaceGlassesCard from '@/components/learningSpace/LearningSpaceGlassesCard.vue'
import LearningSpaceImportStudentsModal from '@/components/learningSpace/LearningSpaceImportStudentsModal.vue'
import LearningSpaceShowcaseStage from '@/components/learningSpace/LearningSpaceShowcaseStage.vue'
import LearningSpaceThumbCover from '@/components/learningSpace/LearningSpaceThumbCover.vue'
import LearningSpaceWorkGrader from '@/components/learningSpace/LearningSpaceWorkGrader.vue'
import { swissGlassConfirm, useLanguage, useNotifications } from '@/composables'
import {
  assignmentIsClosed,
  assignmentProgress,
  beijingHour,
  formatLsDateTime,
  formatLsStudentLabel,
  greetHourLabel,
  submissionIsReviewed,
} from '@/composables/learningSpace/lsHelpers'
import { useAuthStore } from '@/stores'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import type { LearningAssignment, LearningStudentRow } from '@/utils/learningSpaceApi'
import { teacherResetPassword } from '@/utils/learningSpaceApi'

const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const resettingStudentId = ref<number | null>(null)
const ls = useLearningSpaceStore()
const {
  teacherTab,
  selectedAssignmentId,
  canPublish,
  publishableClasses,
  canOpenClassAdmin,
  showCreateClassModal,
  showImportStudentsModal,
  showcaseStageOpen,
  teacherMetrics,
  assignmentFilter,
  assignmentQuery,
  classes,
  selectedClassId,
  filteredAssignments,
  deletingAssignmentId,
  selectedAssignment,
  wallSubmissions,
  selectedClass,
  classStudents,
} = storeToRefs(ls)

const userName = computed(
  () => authStore.user?.username || authStore.user?.phone || t('learningSpace.userFallback')
)
const greetKey = computed(() => {
  const label = greetHourLabel(beijingHour())
  if (label === 'morning') return 'learningSpace.greetMorning'
  if (label === 'afternoon') return 'learningSpace.greetAfternoon'
  return 'learningSpace.greetEvening'
})

function statusLabel(status: string | undefined): string {
  if (status === 'submitted') return t('learningSpace.statusSubmitted')
  if (status === 'returned') return t('learningSpace.statusReturned')
  if (status === 'draft') return t('learningSpace.statusDraft')
  return t('learningSpace.notStarted')
}

function assignmentStatusBadge(assignment: LearningAssignment): { text: string; tone: string } {
  if (assignment.status === 'draft') return { text: t('learningSpace.filterDraft'), tone: 'draft' }
  if (assignmentIsClosed(assignment))
    return { text: t('learningSpace.statusClosed'), tone: 'closed' }
  return { text: t('learningSpace.statusActive'), tone: 'active' }
}

const canResetStudentPassword = computed(
  () => selectedClass.value?.is_owner === true && selectedClass.value?.can_publish === true
)

function rosterUsesOwnAccount(row: LearningStudentRow): boolean {
  return row.member_kind === 'enrolled'
}

async function onResetStudentPassword(row: LearningStudentRow): Promise<void> {
  if (!canResetStudentPassword.value || rosterUsesOwnAccount(row)) return
  try {
    await swissGlassConfirm(
      t('learningSpace.resetStudentPasswordConfirm', { name: row.name }),
      t('learningSpace.resetStudentPassword'),
      {
        confirmButtonText: t('learningSpace.resetStudentPassword'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  resettingStudentId.value = row.id
  try {
    const res = await teacherResetPassword(row.id)
    notify.successKey('learningSpace.passwordResetDone', { name: res.name })
    const classId = selectedClassId.value
    if (classId != null) await ls.selectClass(classId)
  } catch {
    notify.errorKey('learningSpace.saveFailed')
  } finally {
    resettingStudentId.value = null
  }
}

function classNameForAssignment(assignment: LearningAssignment): string {
  return (
    classes.value.find((row) => row.id === assignment.class_id)?.name || t('learningSpace.class')
  )
}

function progressFor(assignment: LearningAssignment) {
  const roster = classes.value.find((row) => row.id === assignment.class_id)?.student_count
  return assignmentProgress(assignment, roster)
}

function unsubmittedTopicLabel(title: string, className: string): string {
  return className ? `${title} · ${className}` : title
}

function canDeleteAssignment(assignment: LearningAssignment): boolean {
  const learningClass = classes.value.find((row) => row.id === assignment.class_id)
  if (!learningClass || learningClass.can_publish !== true) return false
  if (learningClass.is_owner === true) return true
  return Number(assignment.created_by) === Number(authStore.user?.id)
}

async function onDelete(assignment: LearningAssignment): Promise<void> {
  try {
    await swissGlassConfirm(
      t('learningSpace.deleteAssignmentConfirm', { title: assignment.title }),
      t('learningSpace.deleteAssignment'),
      {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  await ls.deleteAssignment(assignment)
}
</script>

<template>
  <!-- Dashboard -->
  <template v-if="teacherTab === 'dashboard' && selectedAssignmentId == null">
    <div class="ls-page-head">
      <div>
        <h1>
          <I18nText
            :k="greetKey"
            :params="{ name: userName }"
          />
        </h1>
        <p>
          <I18nText
            k="learningSpace.dashboardHint"
            :params="{
              pending: teacherMetrics.pending,
              unsubmitted: teacherMetrics.unsubmitted,
            }"
          />
        </p>
      </div>
      <button
        v-if="canPublish && publishableClasses.length"
        type="button"
        class="ls-btn ls-btn--primary"
        @click="ls.openCreateAssignment()"
      >
        <I18nText k="learningSpace.createAssignment" />
      </button>
      <button
        v-else-if="canOpenClassAdmin"
        type="button"
        class="ls-btn ls-btn--primary"
        @click="ls.goCreateClass()"
      >
        <I18nText k="learningSpace.createClass" />
      </button>
    </div>

    <div class="ls-metrics">
      <button
        type="button"
        class="ls-metric"
        @click="ls.goTeacherAssignments('pending')"
      >
        <Clock3
          class="ls-metric__icon"
          :size="20"
        />
        <div class="ls-metric__label"><I18nText k="learningSpace.metricPending" /></div>
        <div class="ls-metric__value">{{ teacherMetrics.pending }}</div>
        <div class="ls-metric__hint"><I18nText k="learningSpace.metricPendingHint" /></div>
      </button>
      <button
        v-if="!teacherMetrics.unsubmittedTopics.length"
        type="button"
        class="ls-metric ls-metric--alert"
        @click="ls.goTeacherAssignments('all')"
      >
        <AlertTriangle
          class="ls-metric__icon"
          :size="20"
        />
        <div class="ls-metric__label">
          <I18nText k="learningSpace.metricUnsubmitted" />
          <span class="ls-tag-focus"><I18nText k="learningSpace.focusTag" /></span>
        </div>
        <div class="ls-metric__value">0</div>
        <div class="ls-metric__hint">
          <I18nText k="learningSpace.metricUnsubmittedHint" />
        </div>
      </button>
      <div
        v-else
        class="ls-metric ls-metric--alert ls-metric--topics"
      >
        <AlertTriangle
          class="ls-metric__icon"
          :size="20"
        />
        <div class="ls-metric__label">
          <I18nText k="learningSpace.metricUnsubmitted" />
          <span class="ls-tag-focus"><I18nText k="learningSpace.focusTag" /></span>
        </div>
        <ul class="ls-unsub-list">
          <li
            v-for="row in teacherMetrics.unsubmittedTopics"
            :key="row.id"
          >
            <button
              type="button"
              class="ls-unsub-row"
              :title="unsubmittedTopicLabel(row.title, row.className)"
              @click="ls.openAssignmentDetail(row.id)"
            >
              <span class="ls-unsub-row__title">{{
                unsubmittedTopicLabel(row.title, row.className)
              }}</span>
              <span class="ls-unsub-row__count">
                <I18nText
                  k="learningSpace.unsubmittedCount"
                  :params="{ n: row.unsubmitted }"
                />
              </span>
            </button>
          </li>
        </ul>
        <div class="ls-metric__hint">
          <I18nText k="learningSpace.metricUnsubmittedHint" />
        </div>
      </div>
      <button
        type="button"
        class="ls-metric"
        @click="ls.goTeacherAssignments('active')"
      >
        <FileText
          class="ls-metric__icon"
          :size="20"
        />
        <div class="ls-metric__label"><I18nText k="learningSpace.metricActive" /></div>
        <div class="ls-metric__value">{{ teacherMetrics.active }}</div>
        <div class="ls-metric__hint"><I18nText k="learningSpace.metricActiveHint" /></div>
      </button>
      <button
        type="button"
        class="ls-metric"
        @click="ls.goTeacherClasses()"
      >
        <Users
          class="ls-metric__icon"
          :size="20"
        />
        <div class="ls-metric__label"><I18nText k="learningSpace.metricClasses" /></div>
        <div class="ls-metric__value">{{ teacherMetrics.classCount }}</div>
        <div class="ls-metric__hint"><I18nText k="learningSpace.metricClassesHint" /></div>
      </button>
    </div>
    <LearningSpaceGlassesCard />
  </template>

  <!-- Assignments list / detail -->
  <template v-else-if="teacherTab === 'assignments' || selectedAssignmentId != null">
    <template v-if="selectedAssignmentId == null">
      <div class="ls-page-head">
        <div>
          <h1><I18nText k="learningSpace.tabAssignments" /></h1>
          <p><I18nText k="learningSpace.assignmentsPageHint" /></p>
        </div>
        <button
          v-if="canPublish && publishableClasses.length"
          type="button"
          class="ls-btn ls-btn--primary"
          @click="ls.openCreateAssignment()"
        >
          <I18nText k="learningSpace.createAssignment" />
        </button>
        <button
          v-else-if="canOpenClassAdmin"
          type="button"
          class="ls-btn ls-btn--primary"
          @click="ls.goCreateClass()"
        >
          <I18nText k="learningSpace.createClass" />
        </button>
      </div>

      <div class="ls-filters">
        <div class="ls-pills">
          <button
            v-for="f in [
              ['all', 'learningSpace.filterAll'],
              ['active', 'learningSpace.filterActive'],
              ['pending', 'learningSpace.filterPending'],
            ] as const"
            :key="f[0]"
            type="button"
            class="ls-pill"
            :class="{ 'ls-pill--active': assignmentFilter === f[0] }"
            @click="assignmentFilter = f[0]"
          >
            <I18nText :k="f[1]" />
          </button>
        </div>
        <input
          v-model="assignmentQuery"
          class="ls-search"
          type="search"
          :placeholder="t('learningSpace.searchAssignments')"
        />
      </div>

      <div class="ls-class-filter">
        <span class="ls-class-filter__label"><I18nText k="learningSpace.class" /></span>
        <div class="ls-pills">
          <button
            v-for="c in classes"
            :key="c.id"
            type="button"
            class="ls-pill"
            :class="{ 'ls-pill--active': selectedClassId === c.id }"
            @click="ls.selectClass(c.id)"
          >
            {{ c.name }}
            <span
              v-if="c.organization_name"
              class="ls-pill__count"
              >{{ c.organization_name }}</span
            >
            <span class="ls-pill__count">{{ c.student_count }}</span>
            <span
              v-if="c.status === 'archived'"
              class="ls-pill__count"
              ><I18nText k="learningSpace.filterClosed"
            /></span>
          </button>
        </div>
      </div>

      <p
        v-if="!filteredAssignments.length"
        class="ls-empty"
      >
        <I18nText k="learningSpace.noAssignments" />
      </p>
      <div
        v-else
        class="ls-card-grid"
      >
        <article
          v-for="a in filteredAssignments"
          :key="a.id"
          class="ls-asg-card"
        >
          <div class="ls-asg-card__top">
            <div>
              <h3 class="ls-asg-card__title">{{ a.title }}</h3>
              <p class="ls-asg-card__meta">
                {{ classNameForAssignment(a) }} · <I18nText k="learningSpace.due" />：{{
                  formatLsDateTime(a.due_at)
                }}
              </p>
              <p class="ls-asg-card__meta">
                <LearningSpaceCreditLine
                  :publisher-name="a.created_by_name"
                  :grader-names="a.reviewer_names"
                  :unnamed-review="a.has_unnamed_review === true"
                />
              </p>
            </div>
            <span
              class="ls-status"
              :class="`ls-status--${assignmentStatusBadge(a).tone}`"
            >
              {{ assignmentStatusBadge(a).text }}
            </span>
          </div>
          <div class="ls-progress">
            <div class="ls-progress__row">
              <span>
                <I18nText
                  k="learningSpace.submittedProgress"
                  :params="{
                    done: progressFor(a).submitted,
                    total: progressFor(a).total,
                  }"
                />
              </span>
              <span>{{ progressFor(a).percent }}%</span>
            </div>
            <div class="ls-progress__bar">
              <div
                class="ls-progress__fill"
                :style="{ width: `${progressFor(a).percent}%` }"
              />
            </div>
          </div>
          <div class="ls-asg-card__stats">
            <span class="ls-stat-warn">
              <I18nText
                k="learningSpace.unsubmittedCount"
                :params="{
                  n: progressFor(a).unsubmitted,
                }"
              />
            </span>
            <span>
              <I18nText
                k="learningSpace.pendingReviewCount"
                :params="{
                  n: progressFor(a).pendingReview,
                }"
              />
            </span>
          </div>
          <div class="ls-asg-card__foot">
            <div class="ls-asg-card__dates">
              <template v-if="a.instructions">{{ a.instructions }}</template><I18nText
                v-else
                k="learningSpace.noInstructions"
              />
            </div>
            <div class="ls-asg-card__actions">
              <button
                type="button"
                class="ls-btn ls-btn--ghost ls-btn--sm"
                @click="ls.openRequirements(a)"
              >
                <I18nText k="learningSpace.viewRequirements" />
              </button>
              <button
                v-if="canDeleteAssignment(a)"
                type="button"
                class="ls-btn ls-btn--danger-soft ls-btn--sm"
                :disabled="deletingAssignmentId === a.id"
                @click="onDelete(a)"
              >
                <I18nText k="learningSpace.deleteAssignment" />
              </button>
              <button
                type="button"
                class="ls-btn ls-btn--primary ls-btn--sm"
                @click="ls.openAssignmentDetail(a.id)"
              >
                <I18nText k="learningSpace.detailAndGrade" />
              </button>
            </div>
          </div>
        </article>
      </div>
    </template>

    <template v-else-if="selectedAssignment">
      <LearningSpaceShowcaseStage
        v-if="showcaseStageOpen"
        :title="selectedAssignment.title"
        :submissions="wallSubmissions"
        @back="ls.closeShowcaseStage()"
      />
      <template v-else>
        <button
          type="button"
          class="ls-back"
          @click="ls.closeAssignmentDetail()"
        >
          <ArrowLeft :size="15" />
          <I18nText k="learningSpace.backToList" />
        </button>
        <div class="ls-page-head">
          <div>
            <h1>{{ selectedAssignment.title }}</h1>
            <p>
              {{ classNameForAssignment(selectedAssignment) }} ·
              <I18nText k="learningSpace.due" />：{{ formatLsDateTime(selectedAssignment.due_at) }}
              ·
              <LearningSpaceCreditLine
                :publisher-name="selectedAssignment.created_by_name"
                :grader-names="selectedAssignment.reviewer_names"
                :unnamed-review="selectedAssignment.has_unnamed_review === true"
              />
            </p>
          </div>
          <div class="ls-page-head__actions">
            <button
              type="button"
              class="ls-btn ls-btn--ghost ls-btn--sm"
              @click="ls.openRequirements(selectedAssignment)"
            >
              <I18nText k="learningSpace.viewRequirements" />
            </button>
            <button
              v-if="canDeleteAssignment(selectedAssignment)"
              type="button"
              class="ls-btn ls-btn--danger-soft ls-btn--sm"
              :disabled="deletingAssignmentId === selectedAssignment.id"
              @click="onDelete(selectedAssignment)"
            >
              <I18nText k="learningSpace.deleteAssignment" />
            </button>
            <button
              type="button"
              class="ls-btn ls-btn--primary ls-btn--sm"
              @click="ls.showSubmissionStatus = true"
            >
              <I18nText k="learningSpace.submissionStatus" />
            </button>
          </div>
        </div>

        <div class="ls-section-title">
          <h2><I18nText k="learningSpace.submissionsBoard" /></h2>
          <button
            v-if="wallSubmissions.length"
            type="button"
            class="ls-btn ls-btn--sm ls-showcase-open"
            data-testid="learning-showcase-open"
            @click="ls.openShowcaseStage()"
          >
            <I18nText k="learningSpace.showcaseOpen" />
          </button>
        </div>
        <p
          v-if="!wallSubmissions.length"
          class="ls-empty"
        >
          <I18nText k="learningSpace.noSubmissions" />
        </p>
        <div
          v-else
          class="ls-thumb-grid"
        >
          <article
            v-for="s in wallSubmissions"
            :key="s.id"
            class="ls-thumb-card"
            role="button"
            tabindex="0"
            @click="ls.openReview(s)"
            @keydown.enter.prevent="ls.openReview(s)"
          >
            <div class="ls-thumb-card__cover">
              <LearningSpaceThumbCover :thumbnail-url="s.diagram_thumbnail" />
            </div>
            <div class="ls-thumb-card__name">
              {{ formatLsStudentLabel(s) }}
            </div>
            <div class="ls-thumb-card__meta">
              {{ statusLabel(s.status) }} ·
              {{ formatLsDateTime(s.submitted_at) }}
              <LearningSpaceWorkGrader :submission="s" />
            </div>
            <button
              type="button"
              class="ls-btn ls-btn--sm"
              :class="submissionIsReviewed(s) ? 'ls-btn--ghost' : 'ls-btn--primary'"
              @click.stop="ls.openReview(s)"
            >
              <I18nText
                v-if="submissionIsReviewed(s)"
                k="learningSpace.reviewed"
              /><I18nText
                v-else
                k="learningSpace.goReview"
              />
            </button>
          </article>
        </div>
      </template>
    </template>
  </template>

  <!-- Classes -->
  <template v-else-if="teacherTab === 'classes'">
    <div class="ls-page-head">
      <div>
        <h1><I18nText k="learningSpace.tabClasses" /></h1>
        <p><I18nText k="learningSpace.classesPageHint" /></p>
      </div>
      <div class="ls-page-head__actions">
        <button
          type="button"
          class="ls-btn ls-btn--primary"
          data-testid="learning-preview-student-shell"
          :disabled="selectedClassId == null"
          @click="ls.enterStudentPreview(selectedClassId)"
        >
          <I18nText k="learningSpace.previewStudentShell" />
        </button>
        <button
          v-if="canOpenClassAdmin"
          type="button"
          class="ls-btn ls-btn--primary"
          @click="ls.goCreateClass()"
        >
          <I18nText k="learningSpace.createClass" />
        </button>
      </div>
    </div>
    <p
      v-if="!classes.length"
      class="ls-empty"
    >
      <I18nText k="learningSpace.noClassesYet" />
    </p>
    <div class="ls-class-row">
      <button
        v-for="c in classes"
        :key="c.id"
        type="button"
        class="ls-class-card"
        :class="{ 'ls-class-card--active': selectedClassId === c.id }"
        @click="ls.selectClass(c.id)"
      >
        <h3>{{ c.name }}</h3>
        <p v-if="c.organization_name || c.teacher_name">
          {{ [c.organization_name, c.teacher_name].filter(Boolean).join(' · ') }}
        </p>
        <p>
          <I18nText
            k="learningSpace.studentCount"
            :params="{ n: c.student_count }"
          />
          ·
          {{ c.class_code }}
          <template v-if="c.status === 'archived'">
            · <I18nText k="learningSpace.filterClosed" />
          </template>
        </p>
        <p>
          <span class="ls-link"><I18nText k="learningSpace.viewRoster" /></span>
        </p>
      </button>
    </div>
    <section
      v-if="selectedClass"
      class="ls-roster"
    >
      <div class="ls-roster__head">
        <div>
          <h2 class="ls-roster__title">
            {{ selectedClass.name }} — <I18nText k="learningSpace.rosterTitle" />
          </h2>
          <p class="ls-muted">
            <I18nText
              k="learningSpace.rosterLoginHint"
              :params="{ n: classStudents.length || selectedClass.student_count }"
            />
          </p>
        </div>
        <button
          v-if="canOpenClassAdmin"
          type="button"
          class="ls-btn ls-btn--sm"
          data-testid="learning-import-students-open"
          @click="ls.openImportStudents()"
        >
          <I18nText k="learningSpace.importStudentsTitle" />
        </button>
      </div>
      <p class="ls-muted ls-roster__login-how">
        <I18nText k="learningSpace.rosterLoginHow" />
      </p>
      <div
        v-if="classStudents.length"
        class="ls-roster-table-wrap"
      >
        <table class="ls-roster-table">
          <thead>
            <tr>
              <th><I18nText k="learningSpace.rosterColName" /></th>
              <th><I18nText k="learningSpace.rosterColClassCode" /></th>
              <th><I18nText k="learningSpace.rosterColPassword" /></th>
              <th v-if="canResetStudentPassword" />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="s in classStudents"
              :key="s.id"
            >
              <td class="ls-roster-table__name">{{ s.name }}</td>
              <td>
                <code class="ls-roster-code">{{ selectedClass.class_code }}</code>
              </td>
              <td>
                <I18nText
                  v-if="rosterUsesOwnAccount(s)"
                  k="learningSpace.passwordOwnAccount"
                />
                <code
                  v-else-if="s.initial_password"
                  class="ls-roster-code"
                  >{{ s.initial_password }}</code
                >
                <I18nText
                  v-else-if="canResetStudentPassword"
                  k="learningSpace.passwordHidden"
                />
                <I18nText
                  v-else
                  k="learningSpace.passwordAlreadySet"
                />
              </td>
              <td
                v-if="canResetStudentPassword"
                class="ls-roster-table__actions"
              >
                <button
                  v-if="!rosterUsesOwnAccount(s)"
                  type="button"
                  class="ls-btn ls-btn--ghost ls-btn--sm"
                  :disabled="resettingStudentId === s.id"
                  @click="onResetStudentPassword(s)"
                >
                  <I18nText k="learningSpace.resetStudentPassword" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p
        v-else
        class="ls-empty"
      >
        <I18nText k="learningSpace.rosterEmpty" />
      </p>
    </section>
  </template>

  <LearningSpaceCreateClassModal
    v-model="showCreateClassModal"
    @created="ls.onClassCreated"
  />
  <LearningSpaceImportStudentsModal
    v-if="selectedClass"
    v-model="showImportStudentsModal"
    :class-id="selectedClass.id"
    :class-name="selectedClass.name"
    @imported="ls.onStudentsImported"
  />
</template>

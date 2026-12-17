<script setup lang="ts">
/**
 * Save and submit sits at the bottom right while a student edits the class diagram.
 */
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSpecForPersist } from '@/composables/editor/useDiagramSpecForSave'
import { trainingCanvasLocation } from '@/composables/training/applyTrainingSnapshot'
import {
  beginInteractEdit,
  finishInteractEdit,
  interactCanvasEditing,
  interactEditStepIndex,
} from '@/composables/training/trainingInteractCanvas'
import {
  interactRehearsal,
  isInteractTryQuery,
  submitInteractRehearsal,
} from '@/composables/training/trainingInteractRehearsal'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { isTrainingBuilderPath, shouldSkipTrainingFollow } from '@/utils/trainingClient'
import { readInteractDiagram, saveInteractDiagram } from '@/utils/trainingInteractDiagramApi'

const route = useRoute()
const router = useRouter()
const notify = useNotifications()
const auth = useAuthStore()
const training = useTrainingStore()
const readSpec = useDiagramSpecForPersist()
const visible = computed(
  () => interactCanvasEditing.value && (route.path === '/canvas' || route.path === '/m/canvas')
)
let openedSeq = -1
let handedSeq = -1
let handing = false

function isHost(): boolean {
  const mine = Number(auth.user?.id)
  const host = Number(training.snapshot.instructor_id)
  return mine > 0 && host === mine
}

/** Builder try-out: the URL stays the signal after the canvas saves itself and reloads. */
function trying(): boolean {
  if (isInteractTryQuery(route.query)) {
    interactRehearsal.value = true
    return true
  }
  return interactRehearsal.value
}

async function handIn(exitAfter: boolean): Promise<boolean> {
  const spec = readSpec()
  if (!spec) {
    if (!exitAfter) notify.errorKey('training.builder.interactDiagramFailed')
    return exitAfter
  }
  try {
    await saveInteractDiagram(spec, interactEditStepIndex())
  } catch {
    notify.errorKey('training.builder.interactDiagramFailed')
    return false
  }
  return true
}

async function leaveCanvas(): Promise<void> {
  const back = finishInteractEdit()
  if (back) await router.push(back)
  else router.back()
}

async function saveAndExit(): Promise<void> {
  if (trying()) {
    const spec = readSpec()
    if (!spec) {
      notify.errorKey('training.builder.interactDiagramFailed')
      return
    }
    try {
      submitInteractRehearsal(spec)
    } catch {
      notify.errorKey('training.builder.interactDiagramFailed')
    }
    return
  }
  const saved = await handIn(false)
  if (!saved) return
  await leaveCanvas()
}

async function followClass(): Promise<void> {
  if (trying()) return
  const snap = training.snapshot
  if (snap.state !== 'live' && snap.state !== 'paused') return
  if (!auth.user?.id || isHost()) return
  if (isTrainingBuilderPath(route.path) || shouldSkipTrainingFollow()) return
  const diagram = snap.step?.interact_diagram || ''
  const pulled = snap.pull_users !== false
  if (!pulled && diagram) {
    if (interactCanvasEditing.value || openedSeq === snap.seq) return
    const target = trainingCanvasLocation(route.path, diagram)
    if (!target) return
    openedSeq = snap.seq
    const orgId = snap.org_id
    const mine = Number(auth.user?.id)
    let spec: Record<string, unknown> | null = null
    if (orgId != null && mine > 0) {
      try {
        spec = (await readInteractDiagram(orgId, mine)).spec
      } catch {
        spec = null
      }
    }
    const latest = training.snapshot
    if (latest.seq !== snap.seq || latest.pull_users !== false) return
    beginInteractEdit(route.fullPath, spec, snap.step_index ?? null)
    await router.push(target)
    return
  }
  if (!pulled || !interactCanvasEditing.value || handedSeq === snap.seq || handing) return
  handing = true
  handedSeq = snap.seq
  try {
    const saved = await handIn(true)
    if (!saved) {
      handedSeq = -1
      return
    }
    await leaveCanvas()
  } finally {
    handing = false
  }
}

watch(
  () =>
    [
      auth.user?.id ?? '',
      training.snapshot.seq,
      training.snapshot.pull_users !== false,
      training.snapshot.step?.interact_diagram || '',
      training.snapshot.state,
    ].join(':'),
  () => {
    void followClass()
  },
  { immediate: true }
)
</script>

<template>
  <button
    v-if="visible"
    type="button"
    class="interact-exit"
    @click="saveAndExit"
  >
    <I18nText k="training.builder.interactDiagramSubmit" />
  </button>
</template>

<style scoped>
.interact-exit {
  position: fixed;
  right: max(1rem, env(safe-area-inset-right, 0px));
  bottom: calc(4.25rem + env(safe-area-inset-bottom, 0px));
  z-index: 50;
  min-height: 36px;
  padding: 0 1rem;
  border: 1px solid #1c1917;
  border-radius: 9999px;
  background: #1c1917;
  color: #fafaf9;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
}
</style>

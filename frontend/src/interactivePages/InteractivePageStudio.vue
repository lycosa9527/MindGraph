<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'

import TeachingWorkspace from './TeachingWorkspace.vue'
import { pageSource } from './deck'
import { useTeachingWorkspaceStore } from './workspaceSessions'

const props = withDefaults(defineProps<{ visible?: boolean; diagramId?: string | null }>(), {
  visible: true,
  diagramId: null,
})
const emit = defineEmits<{ close: []; generating: [value: boolean] }>()
const { t } = useLanguage()
const diagram = useDiagramSession()
const dialog = ref<HTMLDialogElement>()
const workspace = useTeachingWorkspaceStore()
const draftKey = ref(`draft:${crypto.randomUUID()}`)
const scopeKey = computed(() => (props.diagramId ? `diagram:${props.diagramId}` : draftKey.value))
const attached = ref('')
const session = computed(() => (attached.value === scopeKey.value ? workspace.active : undefined))

function snapshot() {
  if (!diagram.type || !diagram.data?.nodes.some((node) => node.text?.trim())) return null
  return pageSource(
    diagram.title || '',
    diagram.type,
    diagram.getSpecForSave() ?? {},
    diagram.data.nodes,
    diagram.data.connections ?? [],
    (key, params) => (params ? t(key, params) : t(key))
  )
}

function close() {
  dialog.value?.close()
  emit('close')
}

// A library switch tears down the document before fetching its replacement.
// Only adopt a new ID if the unsaved document actually survived the transition.
watch(
  () => !!diagram.data,
  (loaded) => {
    if (!loaded) {
      draftKey.value = `draft:${crypto.randomUUID()}`
      attached.value = ''
    }
  },
  { flush: 'sync' }
)
watch(
  () => props.diagramId,
  (id, previous) => {
    if (id && !previous && diagram.data && attached.value === draftKey.value) {
      workspace.adopt(draftKey.value, `diagram:${id}`)
      attached.value = `diagram:${id}`
    } else {
      attached.value = ''
    }
  },
  { flush: 'sync' }
)

watch(
  [scopeKey, () => props.visible, () => workspace.owner, () => !!diagram.data],
  ([key, visible, owner, loaded]) => {
    if (!visible || !owner || !loaded || session.value) return
    workspace.enter(key, snapshot)
    attached.value = key
  },
  { immediate: true }
)

// The task outlives the editor. Keep only its toolbar indicator active while minimized.
watch(
  () => session.value?.busy.value === 'generate',
  (value) => emit('generating', value),
  { immediate: true }
)

watch(
  [dialog, () => props.visible],
  ([element, visible]) => {
    if (!element) return
    if (!visible) {
      if (element.open) element.close()
      return
    }
    if (!element.open) element.showModal()
  },
  { flush: 'post' }
)

onBeforeUnmount(() => dialog.value?.close())
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="studio"
      :aria-label="t('sidebar.resource.courseResource')"
      @cancel.prevent="close"
      @keydown.stop
    >
      <TeachingWorkspace
        v-if="visible && session"
        :key="session.key"
        :session="session"
        :initial-source="snapshot"
        modal
        @close="close"
      />
    </dialog>
  </Teleport>
</template>

<style scoped>
.studio {
  position: fixed;
  inset: 0;
  margin: auto;
  width: min(1460px, 96vw);
  height: min(920px, 94dvh);
  max-width: none;
  max-height: none;
  padding: 0;
  border: 0;
  border-radius: 18px;
  overflow: hidden;
  box-shadow: 0 20px 80px #11204440;
}
.studio[open] {
  display: flex;
}
.studio::backdrop {
  background: #12244459;
  backdrop-filter: blur(5px);
}
@media (max-width: 720px) {
  .studio {
    width: 100vw;
    height: 100dvh;
    border-radius: 0;
  }
}
</style>

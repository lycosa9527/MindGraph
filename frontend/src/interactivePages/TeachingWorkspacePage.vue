<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import TeachingWorkspace from './TeachingWorkspace.vue'
import { isTeachingWorkspacePath, teachingWorkspacePath } from './workspaceRoute'
import { useTeachingWorkspaceStore } from './workspaceSessions'

const workspace = useTeachingWorkspaceStore()
const route = useRoute()
const router = useRouter()
const opening = ref(false)

function routeTaskId() {
  const value = route.params.taskId
  return typeof value === 'string' && isTeachingWorkspacePath(route.path) ? value : ''
}

watch(
  () => workspace.owner,
  (owner) => {
    if (!owner) return
    workspace.requestOpen(routeTaskId())
    workspace.enter(undefined)
  },
  { immediate: true }
)
watch(routeTaskId, (id) => workspace.requestOpen(id))
onScopeDispose(() => {
  workspace.pendingOpen = ''
})

// A route change while busy supersedes the previous request. Don't rewrite the URL
// during the gap between flushing the outgoing draft and restoring the next one.
watch(
  [
    () => workspace.pendingOpen,
    () => workspace.active?.key,
    () => workspace.active?.current.value?.id,
    () => workspace.active?.busy.value,
    opening,
  ],
  async ([id, key, current, busy, switching]) => {
    if (!key || switching || busy === 'open' || !isTeachingWorkspacePath(route.path)) return
    if (id) {
      if (busy) return
      workspace.pendingOpen = ''
      if (id !== current) {
        opening.value = true
        try {
          await workspace.open({ id, version: 0 })
        } finally {
          opening.value = false
        }
        return
      }
    }
    const next = teachingWorkspacePath(current, route.path.startsWith('/m/'))
    if (route.path !== next)
      await router.replace({ path: next, query: route.query, hash: route.hash })
  },
  { immediate: true }
)
</script>

<template>
  <TeachingWorkspace
    v-if="workspace.active"
    :key="workspace.active.key"
    :session="workspace.active"
  />
</template>

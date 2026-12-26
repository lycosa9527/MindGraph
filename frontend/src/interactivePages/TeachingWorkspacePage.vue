<script setup lang="ts">
import { watch } from 'vue'

import TeachingWorkspace from './TeachingWorkspace.vue'
import { useTeachingWorkspaceStore } from './workspaceSessions'

const workspace = useTeachingWorkspaceStore()
watch(
  () => workspace.owner,
  () => workspace.enter(undefined),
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

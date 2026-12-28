<script setup lang="ts">
import { computed } from 'vue'

type Branch = { id: string; parent: string | null; text: string }

const props = defineProps<{
  node: Branch
  nodes: Branch[]
  changed: Set<string>
  selected: string | null
  readonly: boolean
}>()
const emit = defineEmits<{ select: [id: string] }>()
const children = computed(() => props.nodes.filter((item) => item.parent === props.node.id))
</script>

<template>
  <div class="branch">
    <button
      class="ma-button"
      type="button"
      :class="{ root: !node.parent, changed: changed.has(node.id) }"
      :disabled="readonly"
      :aria-pressed="node.id === selected"
      @click="emit('select', node.id)"
    >
      {{ node.text }}
    </button>
    <ul v-if="children.length">
      <li
        v-for="child in children"
        :key="child.id"
      >
        <DiagramBranch
          :node="child"
          :nodes="nodes"
          :changed="changed"
          :selected="selected"
          :readonly="readonly"
          @select="emit('select', $event)"
        />
      </li>
    </ul>
  </div>
</template>

<style scoped>
.branch {
  display: flex;
  align-items: center;
  width: max-content;
}
.branch .ma-button {
  max-width: 14rem;
  text-align: start;
}
.branch .root {
  font-weight: 650;
}
.branch .changed {
  border-color: var(--ma-ring);
  box-shadow: inset 3px 0 var(--ma-ring);
}
.branch button:disabled {
  opacity: 1;
}
.branch button[aria-pressed='true'] {
  outline: 2px solid var(--ma-ring);
  outline-offset: 2px;
}
ul,
li {
  position: relative;
  margin: 0;
  padding: 0 0 0 1rem;
  list-style: none;
}
li {
  padding-block: 0.4rem;
}
ul::before,
li::before,
li::after {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  width: 1rem;
  border-top: 1px solid var(--ma-line);
}
li::after {
  top: 0;
  bottom: 0;
  width: 0;
  border-top: 0;
  border-left: 1px solid var(--ma-line);
}
li:first-child::after {
  top: 50%;
}
li:last-child::after {
  bottom: 50%;
}
</style>

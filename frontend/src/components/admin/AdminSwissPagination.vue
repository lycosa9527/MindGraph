<script setup lang="ts">
/**
 * Stone Swiss pagination bar — previous/next pill buttons for admin tables.
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    pageInfo: string
    page: number
    totalPages: number
    numbered?: boolean
  }>(),
  { numbered: false }
)

const emit = defineEmits<{
  (e: 'previous'): void
  (e: 'next'): void
  (e: 'goto', page: number): void
}>()

const effectiveTotalPages = computed(() => Math.max(props.totalPages, 1))

const pageItems = computed((): Array<number | 'ellipsis'> => {
  const total = effectiveTotalPages.value
  const current = Math.min(Math.max(props.page, 1), total)
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1)
  }
  const items: Array<number | 'ellipsis'> = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  if (start > 2) {
    items.push('ellipsis')
  }
  for (let page = start; page <= end; page += 1) {
    items.push(page)
  }
  if (end < total - 1) {
    items.push('ellipsis')
  }
  items.push(total)
  return items
})

function goTo(page: number): void {
  if (page < 1 || page > effectiveTotalPages.value || page === props.page) {
    return
  }
  emit('goto', page)
}
</script>

<template>
  <div
    class="admin-swiss-pagination"
    :class="{ 'admin-swiss-pagination--numbered': numbered }"
  >
    <span class="admin-swiss-pagination__info">{{ pageInfo }}</span>
    <div
      v-if="numbered"
      class="admin-swiss-pagination__pages"
    >
      <button
        type="button"
        class="admin-swiss-pagination__page-btn"
        :disabled="page <= 1"
        @click="emit('previous')"
      >
        ‹
      </button>
      <template
        v-for="(item, index) in pageItems"
        :key="`${item}-${index}`"
      >
        <span
          v-if="item === 'ellipsis'"
          class="admin-swiss-pagination__ellipsis"
          >…</span
        >
        <button
          v-else
          type="button"
          class="admin-swiss-pagination__page-btn"
          :class="{ 'is-active': item === page }"
          @click="goTo(item)"
        >
          {{ item }}
        </button>
      </template>
      <button
        type="button"
        class="admin-swiss-pagination__page-btn"
        :disabled="page >= effectiveTotalPages"
        @click="emit('next')"
      >
        ›
      </button>
    </div>
    <div
      v-else
      class="admin-swiss-pagination__nav"
    >
      <el-button
        size="small"
        class="admin-swiss-btn admin-swiss-btn--ghost"
        :disabled="page <= 1"
        @click="emit('previous')"
      >
        <I18nText k="admin.previous" />
      </el-button>
      <el-button
        size="small"
        class="admin-swiss-btn"
        :disabled="page >= effectiveTotalPages"
        @click="emit('next')"
      >
        <I18nText k="admin.next" />
      </el-button>
    </div>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

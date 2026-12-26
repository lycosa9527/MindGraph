<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'

import { Award, BookOpen, ChartColumn, ClipboardCheck, Film, LayoutDashboard } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { managementSections, studioView, studioViews } from '@/router/trainingCenter'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const { t } = useLanguage()
const icons = { home: LayoutDashboard, courses: BookOpen, media: Film, reports: ChartColumn }
const active = computed(() =>
  route.name === 'TrainingCenterManage' ? studioView(route.query) : route.name
)
const sections = computed(() => [
  ...studioViews.map((view) => ({
    key: view,
    label: `trainingCenter.desk.${view}`,
    icon: icons[view],
    to: { name: 'TrainingCenterManage', query: view === 'home' ? {} : { view } },
  })),
  ...managementSections
    .filter((item) => auth.isSuperAdmin && item.access === 'admin')
    .map(({ name, label }) => ({
      key: name,
      label,
      icon: name === 'CertificationManage' ? ClipboardCheck : Award,
      to: { name },
    })),
])
</script>

<template>
  <div class="school-admin">
    <nav
      :class="{ 'author-nav': !auth.isSuperAdmin }"
      :aria-label="t('sidebar.mindSchoolAdmin')"
    >
      <RouterLink
        v-for="item in sections"
        :key="item.key"
        v-slot="{ href, navigate }"
        :to="item.to"
        custom
      >
        <a
          :href="href"
          :aria-current="item.key === active ? 'page' : undefined"
          @click="navigate"
        >
          <component
            :is="item.icon"
            :size="17"
            aria-hidden="true"
          />
          <I18nText :k="item.label" />
        </a>
      </RouterLink>
    </nav>
    <RouterView />
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.school-admin {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
  background: #f5f7fb;
  container-type: inline-size;
}
nav {
  display: flex;
  flex: none;
  gap: clamp(12px, 2.5cqi, 36px);
  padding-inline: max(clamp(14px, 3cqi, 36px), (100% - 1128px) / 2);
  background: white;
  border-bottom: 1px solid #dfe6f0;
  overflow-x: auto;
}
nav a {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #556783;
  text-decoration: none;
  min-height: 56px;
  border-bottom: 3px solid transparent;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 600;
}
nav a:hover,
nav a[aria-current] {
  color: #2055cf;
}
nav a[aria-current] {
  border-color: currentColor;
}
nav a svg {
  flex: none;
}
nav a:focus-visible {
  outline: 2px solid #2055cf;
  outline-offset: -3px;
}
@container (max-width: 720px) {
  nav {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0 8px;
  }
  nav.author-nav {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
  nav a {
    justify-content: center;
    min-height: 44px;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  nav svg {
    display: none;
  }
}
@container (max-width: 460px) {
  nav.author-nav {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

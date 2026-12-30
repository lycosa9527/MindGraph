<script setup lang="ts">
/**
 * Data center header action — open the national partner organizations cockpit.
 */
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AdminOrgCooperationMapDialog from '@/components/admin/AdminOrgCooperationMapDialog.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminOrganizations } from '@/composables/queries'
import { useAdminPanelStore } from '@/stores/adminPanel'
import { isPrivatizedPartnerOrg } from '@/utils/orgPrivatization'

const route = useRoute()
const router = useRouter()
const { can } = useAdminAccess()
const adminPanel = useAdminPanelStore()

const canViewCoopMap = computed(() => can('scope.global'))
const mapVisible = ref(false)

const organizationsQuery = useAdminOrganizations({
  enabled: canViewCoopMap,
})

const privatizedSchools = computed(() =>
  ((organizationsQuery.data.value ?? []) as unknown as Record<string, unknown>[]).filter((row) =>
    isPrivatizedPartnerOrg(row)
  )
)

function openCoopMap(): void {
  if (!canViewCoopMap.value) {
    return
  }
  mapVisible.value = true
}

function onOpenOrg(row: Record<string, unknown>): void {
  const orgId = row.id
  if (typeof orgId !== 'number') {
    return
  }
  adminPanel.setSelectedOrgId(orgId)
  mapVisible.value = false
  void router.replace({
    query: { ...route.query, tab: 'data_center', view: 'school_dashboard' },
  })
}
</script>

<template>
  <el-button
    v-if="canViewCoopMap"
    class="admin-swiss-btn admin-swiss-btn--primary admin-org-coop-map-header-btn shrink-0"
    @click="openCoopMap"
  >
    <I18nText k="admin.orgCoopMapOpen" />
  </el-button>
  <AdminOrgCooperationMapDialog
    v-if="canViewCoopMap"
    v-model="mapVisible"
    :schools="privatizedSchools"
    @open-org="onOpenOrg"
  />
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>

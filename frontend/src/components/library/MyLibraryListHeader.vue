<script setup lang="ts">
/**
 * Column titles for the 我的成果库 list view.
 */
</script>

<template>
  <div
    class="my-library-list-head"
    role="row"
  >
    <span
      class="my-library-list-head-title"
      role="columnheader"
    >
      <I18nText k="sidebar.resource.listTitle" />
    </span>
    <span role="columnheader">
      <I18nText k="sidebar.resource.listType" />
    </span>
    <span role="columnheader">
      <I18nText k="sidebar.resource.listOwner" />
    </span>
    <span role="columnheader">
      <I18nText k="sidebar.resource.listTime" />
    </span>
    <span
      class="my-library-list-head-more"
      role="columnheader"
    />
  </div>
</template>

<style scoped>
.my-library-list-head {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns:
    minmax(220px, 1.8fr) minmax(88px, 0.55fr) minmax(120px, 0.7fr) minmax(112px, 0.55fr)
    36px;
  align-items: center;
  gap: 12px;
  padding: 10px 8px 8px;
  color: #9ca3af;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
}

.my-library-list-head-title {
  padding-left: 40px;
}

.my-library-list-head-more {
  width: 36px;
}
</style>

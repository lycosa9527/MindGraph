<script setup lang="ts">
/**
 * What / why / how copy shown when hovering a platform DAU or TPD card.
 */
import I18nText from '@/components/common/I18nText.vue'

defineProps<{
  whatKey: string
  whyKey: string
  howKey: string
}>()
</script>

<template>
  <div class="platform-activity-kpi-hint">
    <p>
      <span class="platform-activity-kpi-hint__label">
        <I18nText
          k="admin.metricHintWhat"
          primary-only
        />
      </span>
      <I18nText
        :k="whatKey"
        primary-only
      />
    </p>
    <p>
      <span class="platform-activity-kpi-hint__label">
        <I18nText
          k="admin.metricHintWhy"
          primary-only
        />
      </span>
      <I18nText
        :k="whyKey"
        primary-only
      />
    </p>
    <p>
      <span class="platform-activity-kpi-hint__label">
        <I18nText
          k="admin.metricHintHow"
          primary-only
        />
      </span>
      <I18nText
        :k="howKey"
        primary-only
      />
    </p>
  </div>
</template>

<style>
.platform-activity-kpi-hint-popper {
  max-width: 22rem;
}

.platform-activity-kpi-hint {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  line-height: 1.45;
  font-size: 12px;
}

.platform-activity-kpi-hint p {
  margin: 0;
}

.platform-activity-kpi-hint__label {
  font-weight: 600;
}
</style>

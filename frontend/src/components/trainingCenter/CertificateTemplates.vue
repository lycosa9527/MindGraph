<script setup lang="ts">
import { Check } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { CertificateDesign } from '@/utils/trainingCenterApi'

const selected = defineModel<CertificateDesign['template_id']>({ required: true })
const { t } = useLanguage()
const templates = [
  { id: 'classic', label: 'trainingCenter.templateClassic' },
  { id: 'blueprint', label: 'trainingCenter.templateBlueprint' },
  { id: 'jade', label: 'trainingCenter.templateJade' },
] as const
</script>

<template>
  <div
    class="templates"
    role="radiogroup"
    :aria-label="t('trainingCenter.settingsTitle')"
  >
    <label
      v-for="template in templates"
      :key="template.id"
      :class="{ chosen: selected === template.id }"
    >
      <input
        v-model="selected"
        type="radio"
        name="certificate-template"
        :value="template.id"
      />
      <span
        class="miniature"
        :class="template.id"
        aria-hidden="true"
      >
        <span>MindSchool</span>
        <i />
      </span>
      <I18nText
        :k="template.label"
        align="center"
      />
      <Check
        v-if="selected === template.id"
        :size="18"
      />
    </label>
  </div>
</template>

<style scoped>
.templates {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}
label {
  display: grid;
  gap: 8px;
  position: relative;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 12px;
  align-content: start;
  justify-items: center;
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
label:hover,
.chosen {
  border-color: var(--accent);
  color: var(--accent);
  background: #f1f6ff;
}
label:focus-within {
  outline: 3px solid #4796fa;
  outline-offset: 2px;
}
input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
  margin: 0;
}
svg {
  position: absolute;
  right: -5px;
  top: -5px;
  background: var(--accent);
  color: white;
  border-radius: 50%;
  padding: 2px;
}
.miniature {
  aspect-ratio: 1.414;
  width: 100%;
  box-sizing: border-box;
  container-type: inline-size;
  pointer-events: none;
  display: grid;
  align-content: center;
  justify-items: center;
  color: #142f4e;
  border: 1px solid currentColor;
  outline: 1px solid #ae8037;
  outline-offset: -4px;
  background: #fffbf2;
}
.miniature span {
  font-size: 9cqi;
}
.miniature i {
  margin-top: 6cqi;
  border-block: 1px solid;
  width: 40%;
  height: 4cqi;
  opacity: 0.45;
}
.blueprint {
  outline: none;
  border: 0;
  background: linear-gradient(
    145deg,
    #215dd7 14%,
    #d8e8ff 14% 19%,
    #f8fbff 19% 81%,
    #d8e8ff 81% 86%,
    #102c64 86%
  );
}
.jade {
  color: #12493f;
  outline: none;
  border-color: #9fcebf;
  background:
    radial-gradient(circle at 86% 18%, #f4dfb7 5%, transparent 6%),
    radial-gradient(ellipse at 0% 115%, #609f92 24%, transparent 25%),
    radial-gradient(ellipse at 86% 115%, #9fcebf 27%, #f8fcf7 28%);
}
</style>

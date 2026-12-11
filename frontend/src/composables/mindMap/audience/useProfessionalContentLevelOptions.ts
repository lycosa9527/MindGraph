/**
 * One option list for the desktop「专业内容」dropdown and the mobile canvas button.
 */
import { type Component, computed } from 'vue'

import { storeToRefs } from 'pinia'

import { Award, BookOpen, Briefcase, GraduationCap, Landmark, School, Sparkles } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  AI_CONTENT_LEVEL_COLORS,
  AI_CONTENT_LEVEL_IDS,
  type AiContentLevelId,
} from '@/config/aiContentLevels'
import { useAiContentLevelStore } from '@/stores'

const LEVEL_ICONS: Record<AiContentLevelId, Component> = {
  general: Sparkles,
  primary: School,
  junior: BookOpen,
  senior: GraduationCap,
  university: Landmark,
  adult: Briefcase,
  expert: Award,
}

export interface ProfessionalContentLevelOption {
  id: AiContentLevelId
  title: string
  description: string
  color: string
  icon: Component
}

export function useProfessionalContentLevelOptions() {
  const { t } = useLanguage()
  const { level } = storeToRefs(useAiContentLevelStore())

  const options = computed((): ProfessionalContentLevelOption[] =>
    AI_CONTENT_LEVEL_IDS.map((id) => ({
      id,
      title: t(`canvas.toolbar.professionalContent.level.${id}.title`),
      description: t(`canvas.toolbar.professionalContent.level.${id}.description`),
      color: AI_CONTENT_LEVEL_COLORS[id],
      icon: LEVEL_ICONS[id],
    }))
  )

  const activeOption = computed(
    () => options.value.find((option) => option.id === level.value) ?? options.value[0]
  )

  return { options, activeOption, level }
}

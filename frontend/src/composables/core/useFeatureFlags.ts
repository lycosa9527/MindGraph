/**
 * Feature Flags Composable
 *
 * Provides reactive access to feature flags using vue-query.
 * Use this in Vue components (setup functions).
 * For router guards, use useFeatureFlagsStore().fetchFlags() directly.
 *
 * Prefer Pinia `store.flags` over vue-query `data`: the store is updated by
 * markStale()+fetchFlags() immediately, while vue-query can keep a failed
 * default payload for staleTime and hide UI gated on hot toggles (e.g. auth
 * teacher/student tabs).
 */
import { computed } from 'vue'

import { useQuery } from '@tanstack/vue-query'

import { useFeatureFlagsStore } from '@/stores/featureFlags'

export function useFeatureFlags() {
  const store = useFeatureFlagsStore()

  // Use vue-query for reactivity in components
  // The query function uses the store's fetchFlags to share cache
  const { data, isLoading, error } = useQuery({
    queryKey: ['featureFlags'],
    queryFn: () => store.fetchFlags(),
    staleTime: 60 * 1000, // 1 minute — align with store cache for hot toggles
    retry: 1,
  })

  const live = computed(() => store.flags ?? data.value ?? null)

  const featureShowcase = computed(() => live.value?.feature_showcase ?? false)
  const featureZhihui = computed(() => live.value?.feature_zhihui ?? false)
  const featureKnowledgeSpace = computed(() => live.value?.feature_knowledge_space ?? false)
  const featureMindClassroomSlideDeck = computed(
    () => live.value?.feature_mind_classroom_slide_deck ?? false
  )
  const featureLibrary = computed(() => live.value?.feature_library ?? false)
  const featureSmartResponse = computed(() => live.value?.feature_smart_response ?? false)
  const featureTeacherUsage = computed(() => live.value?.feature_teacher_usage ?? false)
  const featureWorkshopChat = computed(() => live.value?.feature_workshop_chat ?? false)
  const featureTraining = computed(() => live.value?.feature_training ?? false)
  const featureCertification = computed(() => live.value?.feature_certification ?? false)
  const featureVod = computed(() => live.value?.feature_vod ?? false)
  const featureClipTeaching = computed(() => live.value?.feature_clip_teaching ?? false)
  const featureAiCourseResource = computed(() => live.value?.feature_ai_course_resource ?? false)
  const featureStudentLearningSpace = computed(
    () => live.value?.feature_student_learning_space ?? true
  )
  const featureMarkets = computed(() => live.value?.feature_markets ?? false)
  const featureMindbot = computed(() => live.value?.feature_mindbot ?? false)
  const featureWechatLogin = computed(() => live.value?.feature_wechat_login ?? false)
  const featureDingtalkLogin = computed(() => live.value?.feature_dingtalk_login ?? false)
  const featureWordAddin = computed(() => live.value?.feature_word_addin ?? false)
  const featureMindmateExport = computed(() => live.value?.feature_mindmate_export ?? false)
  const featureKittyAgent = computed(() => true)
  const featureThinkingCoins = computed(() => live.value?.feature_thinking_coins ?? false)
  const featureConceptMap = computed(() => live.value?.feature_concept_map ?? false)
  const featureMindagent = computed(() => live.value?.feature_mindagent ?? false)
  const featureTeachingWorkspace = computed(() => live.value?.feature_teaching_workspace ?? false)
  const workshopChatPreviewOrgIds = computed(() => live.value?.workshop_chat_preview_org_ids ?? [])
  const featureOrgAccess = computed(() => live.value?.feature_org_access ?? {})
  const captchaProvider = computed(() => live.value?.captcha_provider ?? 'legacy')
  const tencentCaptchaAppId = computed(() => live.value?.tencent_captcha_app_id ?? '')

  return {
    featureShowcase,
    featureZhihui,
    featureKnowledgeSpace,
    featureMindClassroomSlideDeck,
    featureLibrary,
    featureSmartResponse,
    featureTeacherUsage,
    featureWorkshopChat,
    featureTraining,
    featureCertification,
    featureVod,
    featureClipTeaching,
    featureAiCourseResource,
    featureStudentLearningSpace,
    featureMarkets,
    featureMindbot,
    featureWechatLogin,
    featureDingtalkLogin,
    featureWordAddin,
    featureMindmateExport,
    featureKittyAgent,
    featureThinkingCoins,
    featureConceptMap,
    featureMindagent,
    featureTeachingWorkspace,
    workshopChatPreviewOrgIds,
    featureOrgAccess,
    captchaProvider,
    tencentCaptchaAppId,
    isLoading,
    error,
  }
}

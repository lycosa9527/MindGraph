export const BUILDER_RIBBON_TABS = [
  { id: 'slide', labelKey: 'training.builder.ribbonSlide' },
  { id: 'marks', labelKey: 'training.builder.ribbonInsert' },
  { id: 'transition', labelKey: 'training.builder.ribbonTransition' },
  { id: 'anim', labelKey: 'training.builder.ribbonAnim' },
  { id: 'media', labelKey: 'training.builder.ribbonMedia' },
  { id: 'interact', labelKey: 'training.builder.groupInteract' },
  { id: 'glass', labelKey: 'training.builder.ribbonGlass' },
] as const

export type BuilderRibbonTab = (typeof BUILDER_RIBBON_TABS)[number]['id']

/**
 * The builder stage's slide animations while it plays.
 * On canvas slides the preview overlay is transparent and steers these instead of its own copy.
 */
import { type ShallowRef, shallowRef } from 'vue'

import type { TrainingElementMotion } from '@/config/trainingElementAnims'

export interface StageAnimDriver {
  motions: ShallowRef<Record<string, TrainingElementMotion>>
  settled: ShallowRef<boolean>
  built: ShallowRef<number>
  advance: () => boolean
  retreat: () => boolean
  showBuilt: (target: number) => Promise<void>
}

export const builderStageAnims = shallowRef<StageAnimDriver | null>(null)

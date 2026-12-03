import type {
  TrainingSlideTransition,
  TrainingTransitionDirection,
  TrainingTransitionEffect,
} from '@/types/training'

export const TRAINING_TRANSITION_EFFECTS = [
  'none',
  'smooth',
  'fade',
  'cut',
  'wipe',
  'shape',
  'dissolve',
  'news',
  'wheel',
  'blinds',
  'comb',
  'uncover',
  'split',
] as const satisfies readonly TrainingTransitionEffect[]

export const TRAINING_TRANSITION_DIRECTIONS = ['left', 'right', 'up', 'down'] as const

const DIRECTED = new Set<TrainingTransitionEffect>(['wipe', 'blinds', 'comb', 'uncover', 'split'])

const EFFECT_LABEL: Record<TrainingTransitionEffect, string> = {
  none: 'training.builder.transitionNone',
  smooth: 'training.builder.transitionSmooth',
  fade: 'training.builder.transitionFade',
  cut: 'training.builder.transitionCut',
  wipe: 'training.builder.transitionWipe',
  shape: 'training.builder.transitionShape',
  dissolve: 'training.builder.transitionDissolve',
  news: 'training.builder.transitionNews',
  wheel: 'training.builder.transitionWheel',
  blinds: 'training.builder.transitionBlinds',
  comb: 'training.builder.transitionComb',
  uncover: 'training.builder.transitionUncover',
  split: 'training.builder.transitionSplit',
}

const DIRECTION_LABEL: Record<TrainingTransitionDirection, string> = {
  left: 'training.builder.transitionLeft',
  right: 'training.builder.transitionRight',
  up: 'training.builder.transitionUp',
  down: 'training.builder.transitionDown',
}

export const TRAINING_TRANSITION_DURATION_DEFAULT = 500

export function transitionLabelKey(effect: TrainingTransitionEffect): string {
  return EFFECT_LABEL[effect]
}

export function transitionDirectionLabelKey(direction: TrainingTransitionDirection): string {
  return DIRECTION_LABEL[direction]
}

export function transitionUsesDirection(effect: TrainingTransitionEffect): boolean {
  return DIRECTED.has(effect)
}

function clampDuration(value: number | null | undefined): number {
  if (typeof value !== 'number' || !Number.isFinite(value))
    return TRAINING_TRANSITION_DURATION_DEFAULT
  return Math.min(2000, Math.max(200, Math.round(value)))
}

function readDirection(value: string | null | undefined): TrainingTransitionDirection {
  if (value === 'right' || value === 'up' || value === 'down') return value
  return 'left'
}

const KNOWN_EFFECTS = new Set<string>(TRAINING_TRANSITION_EFFECTS)

function asEntrance(value: string | null | undefined): TrainingSlideTransition['effect'] | null {
  if (!value || value === 'none' || !KNOWN_EFFECTS.has(value)) return null
  return value as TrainingSlideTransition['effect']
}

export function normalizeTrainingTransition(
  value:
    | {
        effect?: string | null
        direction?: string | null
        duration?: number | null
      }
    | null
    | undefined
): TrainingSlideTransition | null {
  const effect = asEntrance(value?.effect)
  if (!effect) return null
  return {
    effect,
    direction: readDirection(value?.direction),
    duration: clampDuration(value?.duration),
  }
}

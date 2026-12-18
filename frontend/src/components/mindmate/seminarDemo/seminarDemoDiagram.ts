/**
 * Fixed double-bubble for the sample seminar.
 * The card reads this spec in the browser, so opening the sample does not
 * call MindGraph or save a diagram into the signed-in library.
 */

export const SEMINAR_DEMO_DIAGRAM_ID = '00000000-0000-4000-8000-0000000000a1'

export const SEMINAR_DEMO_DIAGRAM_TITLE = '两小儿论证逻辑 · 双气泡图'

export interface SeminarDemoDiagram {
  leftTitle: string
  leftClaim: string
  leftEvidence: string
  leftStandard: string
  rightTitle: string
  rightClaim: string
  rightEvidence: string
  rightStandard: string
  shared: readonly string[]
}

export const SEMINAR_DEMO_DIAGRAM: SeminarDemoDiagram = {
  leftTitle: '小儿甲',
  leftClaim: '日始出近，日中远',
  leftEvidence: '大如车盖 → 如盘盂',
  leftStandard: '视觉大小：近大远小',
  rightTitle: '小儿乙',
  rightClaim: '日始出远，日中近',
  rightEvidence: '沧沧凉凉 → 如探汤',
  rightStandard: '体感冷热：近热远凉',
  shared: ['都在解释太阳远近', '都用生活经验当证据', '都推不出距离本身', '两套标准不能互相否定'],
}

export function seminarDemoDiagramSpec(): Record<string, unknown> {
  return {
    left: SEMINAR_DEMO_DIAGRAM.leftTitle,
    right: SEMINAR_DEMO_DIAGRAM.rightTitle,
    similarities: [...SEMINAR_DEMO_DIAGRAM.shared],
    left_differences: [
      SEMINAR_DEMO_DIAGRAM.leftClaim,
      SEMINAR_DEMO_DIAGRAM.leftEvidence,
      SEMINAR_DEMO_DIAGRAM.leftStandard,
    ],
    right_differences: [
      SEMINAR_DEMO_DIAGRAM.rightClaim,
      SEMINAR_DEMO_DIAGRAM.rightEvidence,
      SEMINAR_DEMO_DIAGRAM.rightStandard,
    ],
  }
}

export function seminarDemoDiagramMarker(): string {
  return `<!-- mg-diagram-id:${SEMINAR_DEMO_DIAGRAM_ID} -->`
}

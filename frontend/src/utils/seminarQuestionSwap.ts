/**
 * Split a MindMate reply into top-level questions and ask to replace one of them.
 * Sub-parts such as （1） stay inside the question they belong to.
 * When the paper uses 题目一 / 第1题, the inner 1. 2. 3. stay inside that question too.
 */

export interface SeminarQuestionBlock {
  number: number | null
  text: string
}

const CN_ORDINAL = '一二三四五六七八九十'
const QUESTION_ORDINAL = `[0-9]{1,2}|[${CN_ORDINAL}]{1,3}`
const MAJOR_QUESTION = new RegExp(
  `^(?:题目\\s*(${QUESTION_ORDINAL})\\s*[:：]|第\\s*(${QUESTION_ORDINAL})\\s*题)`
)
const NUMBERED_QUESTION = /^(\d{1,2})[.、．]\s+\S/

const CN_DIGIT: Record<string, number> = {
  一: 1,
  二: 2,
  三: 3,
  四: 4,
  五: 5,
  六: 6,
  七: 7,
  八: 8,
  九: 9,
}

function parseQuestionOrdinal(raw: string): number | null {
  const text = raw.trim()
  if (/^\d{1,2}$/.test(text)) {
    const value = Number(text)
    return value >= 1 ? value : null
  }
  if (text === '十') {
    return 10
  }
  if (text.length === 1) {
    return CN_DIGIT[text] ?? null
  }
  if (text.length === 2 && text[0] === '十') {
    const ones = CN_DIGIT[text[1]]
    return ones ? 10 + ones : null
  }
  if (text.length === 2 && text[1] === '十') {
    const tens = CN_DIGIT[text[0]]
    return tens ? tens * 10 : null
  }
  if (text.length === 3 && text[1] === '十') {
    const tens = CN_DIGIT[text[0]]
    const ones = CN_DIGIT[text[2]]
    return tens && ones ? tens * 10 + ones : null
  }
  return null
}

function plainHeading(line: string): string {
  return line
    .trim()
    .replace(/^#{1,6}\s*/, '')
    .replace(/^(?:\*\*|__)+/, '')
    .replace(/(?:\*\*|__)+$/, '')
    .trim()
}

function headingNumber(line: string, pattern: RegExp): number | null {
  const match = plainHeading(line).match(pattern)
  if (!match) {
    return null
  }
  return parseQuestionOrdinal(match[1] || match[2] || '')
}

export function splitSeminarQuestions(raw: string): SeminarQuestionBlock[] {
  const lines = (raw || '').replace(/\r\n/g, '\n').split('\n')
  const hasMajor = lines.some((line) => headingNumber(line, MAJOR_QUESTION) != null)
  const pattern = hasMajor ? MAJOR_QUESTION : NUMBERED_QUESTION
  const blocks: { number: number | null; lines: string[] }[] = []
  let current: { number: number | null; lines: string[] } | null = null
  for (const line of lines) {
    const number = headingNumber(line, pattern)
    if (number != null) {
      if (current) {
        blocks.push(current)
      }
      current = { number, lines: [line] }
      continue
    }
    if (!current) {
      current = { number: null, lines: [] }
    }
    current.lines.push(line)
  }
  if (current) {
    blocks.push(current)
  }
  return blocks
    .map((block) => ({ number: block.number, text: block.lines.join('\n').trim() }))
    .filter((block) => block.text)
}

const QUESTION_ASK =
  /(?<![提指说得看表做写列讲显析])(?:出题|出.{0,30}题目|出\s*(?:一些|一组|一套|几组|若干).{0,40}题|出\s*(?:[几一两二三四五六七八九十]|\d+)\s*道)|试题|练习题|编题|命题|换这道|只重出|只换第|只换掉/g

/** A denial sitting immediately before an ask word, as in 没让你出题. */
const QUESTION_DENY_BEFORE =
  /(?:没有让|没让|没有要|没要|不要|别|不用|不是|并未|并没有)[^。！？!?\n]*$/

export function seminarTopLevelQuestions(raw: string): SeminarQuestionBlock[] {
  return splitSeminarQuestions(raw).filter((block) => block.number != null)
}

/**
 * The teacher asked for new questions. A numbered reply is not enough:
 * the button follows this sentence, not the shape of the answer.
 * 没让你出题 contains 出题 and must not count.
 */
export function teacherAskedForQuestions(prompt: string): boolean {
  const text = (prompt || '').replace(/[@＠]\S+/g, ' ')
  QUESTION_ASK.lastIndex = 0
  for (const match of text.matchAll(QUESTION_ASK)) {
    const start = match.index ?? 0
    const before = text.slice(Math.max(0, start - 16), start)
    if (!QUESTION_DENY_BEFORE.test(before)) {
      return true
    }
  }
  return false
}

/** True only when this reply answers an explicit request to write questions. */
export function isSeminarQuestionPaper(reply: string, prompt?: string): boolean {
  if (seminarTopLevelQuestions(reply).length < 2) {
    return false
  }
  return teacherAskedForQuestions(prompt || '')
}

export function replaceOneSeminarQuestionPrompt(fullText: string, number: number): string {
  const numbered = seminarTopLevelQuestions(fullText)
  const keep = numbered
    .map((block) => block.number)
    .filter((item): item is number => item != null && item !== number)
  const keepLabel = keep.join('、')
  const keepLine = keepLabel
    ? `第${keepLabel}题保持原文不变，不要改写、不要重编号。`
    : '其余题目保持原文不变。'
  return [
    `请只重出第${number}题。${keepLine}`,
    '新题不要和下面已有题目考同一个知识点。',
    '',
    '当前全部题目：',
    fullText.trim(),
  ].join('\n')
}

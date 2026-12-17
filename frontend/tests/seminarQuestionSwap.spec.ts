import { describe, expect, it } from 'vitest'

import {
  isSeminarQuestionPaper,
  replaceOneSeminarQuestionPrompt,
  seminarTopLevelQuestions,
  splitSeminarQuestions,
  teacherAskedForQuestions,
} from '@/utils/seminarQuestionSwap'

const five = [
  '1. 导入题，考勾股定理。',
  '2. 计算题，考斜边。',
  '3. 判断题，考直角。',
  '4. 应用题，考路程。',
  '  （1）先算长度。',
  '  （2）再算费用。',
  '5. 探究题，考面积关系。',
].join('\n')

const majorWithSubsteps = [
  '三角函数思维进阶题组',
  '题目一：概念辨析与认知冲突',
  '已知角 α 的终边经过点 P(-3, 4)。',
  '1. 求 sin α, cos α, tan α 的值。',
  '2. 变式追问：若将点 P 改为 P′(-6, 8)。',
  '3. 深度思考：如果点 P 在单位圆上。',
  '题目二：图像变换与逻辑推理',
  '1. 求出该函数的解析式。',
  '2. 思维支架：请使用流程图。',
].join('\n')

describe('splitSeminarQuestions', () => {
  it('keeps sub-parts inside the question they belong to', () => {
    const numbered = seminarTopLevelQuestions(five)
    expect(numbered.map((block) => block.number)).toEqual([1, 2, 3, 4, 5])
    const fourth = splitSeminarQuestions(five).find((block) => block.number === 4)
    expect(fourth?.text).toContain('（1）先算长度')
    expect(fourth?.text).toContain('（2）再算费用')
  })

  it('puts one button on 题目一 when the small steps are also numbered', () => {
    const numbered = seminarTopLevelQuestions(majorWithSubsteps)
    expect(numbered.map((block) => block.number)).toEqual([1, 2])
    expect(numbered[0]?.text).toContain('1. 求 sin α, cos α, tan α 的值。')
    expect(numbered[0]?.text).toContain('3. 深度思考')
    expect(numbered[1]?.text).toContain('1. 求出该函数的解析式。')
    expect(numbered[1]?.text).toContain('2. 思维支架')
  })

  it('keeps the button on a bold 题目 heading, not on the numbered advice after it', () => {
    const reply = [
      '**题目6：故障诊断中的逻辑推理**',
      '(1) 请利用树形图对故障原因分类排查。',
      '(2) 在触点接触问题分支下细化原因。',
      '',
      '**使用建议：**',
      '1. 分层实施：题目1-2适合基础巩固。',
      '2. 图示引导：在纸上画出气泡图。',
      '3. 讨论优先：先让学生预测并辩论。',
    ].join('\n')
    const numbered = seminarTopLevelQuestions(reply)
    expect(numbered.map((block) => block.number)).toEqual([6])
    expect(numbered[0]?.text).toContain('1. 分层实施')
    expect(numbered[0]?.text).toContain('3. 讨论优先')
  })
})

const chinesePaper = [
  '三角函数思维进阶练习设计',
  '本题组旨在通过变式训练。',
  '题目一：概念辨析与本质提取',
  '已知终边经过点 P。',
  '（1）求 sin 的值。',
  '（2）三角函数值是否改变？',
  '题目二：符号判断与逻辑推理',
  '不计算具体数值。',
].join('\n')

describe('isSeminarQuestionPaper', () => {
  it('keeps the replace button off a normal numbered reply', () => {
    const reply = [
      '一、过程性评价',
      '1. 探究阶段的评价：基于气泡图的特征提取',
      '评价标准：优秀、良好、待改进。',
      '2. 论证阶段的评价：基于流程图的逻辑梳理',
    ].join('\n')
    expect(isSeminarQuestionPaper(reply, '勾股定理这节课怎么评价学生')).toBe(false)
  })

  it('shows the replace button on a generated question list', () => {
    expect(isSeminarQuestionPaper(five, '请出 5 道题')).toBe(true)
  })

  it('treats 题目一 / 题目二 as one paper when the teacher asked for questions', () => {
    const numbered = seminarTopLevelQuestions(chinesePaper)
    expect(numbered.map((block) => block.number)).toEqual([1, 2])
    expect(numbered[0]?.text).toContain('（1）求 sin 的值')
    expect(numbered[0]?.text).toContain('（2）三角函数值是否改变')
    expect(isSeminarQuestionPaper(chinesePaper, '帮我出几道关于三角函数的题目')).toBe(true)
  })

  it('keeps the button off a numbered lesson that was not a request for questions', () => {
    const lesson = [
      '收到，下面按概念引入来设计。',
      '1. 创设认知冲突。提出核心问题：距离之差为定值的轨迹是什么？',
      '2. 用对比链图梳理双曲线定义。（重点）',
    ].join('\n')
    expect(isSeminarQuestionPaper(lesson, '什么是双曲线 @MindMate')).toBe(false)
    expect(isSeminarQuestionPaper(lesson, '我没让你出题目 @MindMate')).toBe(false)
    expect(isSeminarQuestionPaper(lesson)).toBe(false)
    expect(teacherAskedForQuestions('我没让你出题目')).toBe(false)
    expect(teacherAskedForQuestions('不要出题')).toBe(false)
    expect(teacherAskedForQuestions('帮我出一些关于中国式现代化的题目')).toBe(true)
    expect(teacherAskedForQuestions('帮我出一组关于磁感线的题目')).toBe(true)
    expect(teacherAskedForQuestions('出关于集体经济的题目')).toBe(true)
    expect(teacherAskedForQuestions('提出一个题目')).toBe(false)
    expect(isSeminarQuestionPaper(lesson, '出关于集体经济的题目 @MindMate')).toBe(true)
    expect(isSeminarQuestionPaper(lesson, '帮我出一些关于中国式现代化的题目 @MindMate')).toBe(true)
    expect(isSeminarQuestionPaper(lesson, '请出两道双曲线题')).toBe(true)
  })
})

describe('replaceOneSeminarQuestionPrompt', () => {
  it('asks to replace only question 4 and leaves the other four in the request', () => {
    const prompt = replaceOneSeminarQuestionPrompt(five, 4)
    expect(prompt).toContain('请只重出第4题')
    expect(prompt).toContain('第1、2、3、5题保持原文不变')
    expect(prompt).toContain('不要和下面已有题目考同一个知识点')
    expect(prompt).toContain('1. 导入题，考勾股定理。')
    expect(prompt).toContain('2. 计算题，考斜边。')
    expect(prompt).toContain('3. 判断题，考直角。')
    expect(prompt).toContain('5. 探究题，考面积关系。')
    expect(prompt).not.toContain('全部重出')
    expect(isSeminarQuestionPaper(five, prompt)).toBe(true)
  })
})

import { describe, expect, it } from 'vitest'

import {
  buildTourSteps,
  classroomLessonActivityOrder,
  classroomLessonGenerateState,
  classroomLessonNotes,
  classroomLessonPageHtml,
  classroomLessonPlanMode,
  classroomLessonPreset,
  classroomLessonSubject,
  classroomLessonSubjectCustom,
  classroomLessonTitle,
  countPracticeNodes,
  interactionTreeFromDiagram,
  sceneFromDiagram,
} from '@/composables/mindMap/classroomInteraction'
import { buildClassroomInteractionHtml } from '@/composables/mindMap/classroomInteractionHtml'
import { generateClassroomLessonPage } from '@/composables/mindMap/classroomLessonGenerate'
import type { Connection, DiagramNode } from '@/types/diagram'

const copy = {
  pageTitle: '课堂交互',
  slides: '节点轮播',
  blanks: '挖空支架图',
  drag: '拖拽练习',
  overview: '全图',
  prev: '上一页',
  next: '下一页',
  check: '核对',
  reveal: '显示答案',
  reset: '重来',
  correct: '全部正确',
  tryAgain: '还有未完成或填错的空',
  dropHint: '拖动',
  typeHint: '填写',
  needBranches: '需要分支',
  voiceOn: '语音讲解：开',
  voiceOff: '语音讲解：关',
  replay: '重听这一段',
  centerLead: '中心是',
  branchLead: '这一支包括：',
}

function node(id: string, text: string, parentId?: string): DiagramNode {
  return { id, text, type: 'branch', ...(parentId ? { parentId } : {}) }
}

describe('classroom interaction html', () => {
  it('names the lesson from the center topic', () => {
    expect(classroomLessonTitle('机器学习', '未命名', '一课一图')).toBe('机器学习——一课一图')
    expect(classroomLessonTitle('  ', '未命名', '一课一图')).toBe('未命名——一课一图')
  })

  it('builds a topic tree from parent links and connection order', () => {
    const nodes = [node('topic', '茶'), node('a', '中国', 'topic'), node('b', '龙井', 'a')]
    const connections: Connection[] = [
      { id: 'e1', source: 'topic', target: 'a' },
      { id: 'e2', source: 'a', target: 'b' },
    ]
    const tree = interactionTreeFromDiagram(nodes, connections)
    expect(tree?.text).toBe('茶')
    expect(tree?.children.map((child) => child.text)).toEqual(['中国'])
    expect(tree?.children[0]?.children[0]?.text).toBe('龙井')
    expect(tree ? countPracticeNodes(tree) : 0).toBe(2)
  })

  it('uses the hidden-answer text when a node is blanked on the canvas', () => {
    const nodes: DiagramNode[] = [
      node('topic', '茶'),
      {
        ...node('a', '', 'topic'),
        data: { hidden: true, hiddenAnswer: '中国' },
      },
    ]
    const tree = interactionTreeFromDiagram(nodes, [{ id: 'e1', source: 'topic', target: 'a' }])
    expect(tree?.children[0]?.text).toBe('中国')
  })

  it('embeds the diagram and all three tasks in one page', () => {
    const nodes: DiagramNode[] = [
      {
        ...node('topic', '茶'),
        type: 'topic',
        position: { x: 0, y: 0 },
        style: { backgroundColor: '#1976d2' },
      },
      { ...node('a', '中国', 'topic'), position: { x: 220, y: 40 } },
    ]
    const connections: Connection[] = [{ id: 'e1', source: 'topic', target: 'a' }]
    const tree = interactionTreeFromDiagram(nodes, connections)
    expect(tree).not.toBeNull()
    if (!tree) return
    const scene = sceneFromDiagram(nodes, connections, new Map())
    expect(scene.edges.some((edge) => edge.d.includes(' L '))).toBe(true)
    scene.edges[0].d = 'M 0 0 C 40 10, 80 10, 120 20'
    const html = buildClassroomInteractionHtml({
      nodes: scene.nodes,
      edges: scene.edges,
      steps: buildTourSteps(tree, copy),
      start: 'slides',
      copy,
    })
    expect(html.startsWith('<!DOCTYPE html>')).toBe(true)
    expect(html).toContain('"start":"slides"')
    expect(html).toContain('中国')
    expect(html).toContain('节点轮播')
    expect(html).toContain('#1976d2')
    expect(html).toContain('M 0 0 C 40 10, 80 10, 120 20')
    expect(html).toContain('<script type="application/json" id="payload">')
  })

  it('builds the page from the selected interactions and a custom subject', () => {
    classroomLessonPlanMode.value = 'preset'
    classroomLessonPreset.value = 'scaffold-ladder'
    classroomLessonSubject.value = 'other'
    classroomLessonSubjectCustom.value = '人工智能'
    classroomLessonNotes.value = '用生活中的例子'
    const nodes: DiagramNode[] = [
      { ...node('topic', '机器学习'), type: 'topic', position: { x: 0, y: 0 } },
      { ...node('a', '数据', 'topic'), position: { x: 200, y: 20 } },
    ]
    const result = generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      {
        copy,
        untitled: '未命名',
        lessonMark: '一课一图',
        stage: '高中',
        subject: '',
        subjectCustom: '其他',
        lessonKind: '新授课',
        guide: '指引读图',
        sheet: '半成品学习单',
        quiz: '拖拽练习',
        draw: '自主绘图',
        drawHint: '把分支画出来。',
        spark: 'AI激发',
        sparkHint: '先别看原图。',
        compare: '与专家图对比',
        compareHint: '对照原图。',
        refine: '完善迭代',
        refineHint: '再改一版。',
        scoreLabel: '得分',
        levelHigh: '优秀',
        levelMid: '良好',
        levelLow: '再练练',
        commentOk: '稳。',
        commentBad: '再改。',
      }
    )
    expect(result).toBe('ready')
    expect(classroomLessonPageHtml.value).toContain('机器学习——一课一图')
    expect(classroomLessonPageHtml.value).toContain('人工智能')
    expect(classroomLessonPageHtml.value).toContain('指引读图')
    expect(classroomLessonPageHtml.value).toContain('半成品学习单')
    expect(classroomLessonPageHtml.value).toContain('拖拽练习')
    expect(classroomLessonPageHtml.value.indexOf('"id":"guide"')).toBeLessThan(
      classroomLessonPageHtml.value.indexOf('"id":"sheet"')
    )
    expect(classroomLessonPageHtml.value).toContain('用生活中的例子')
    classroomLessonPlanMode.value = 'custom'
    classroomLessonActivityOrder.value = ['quiz', 'guide']
    generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      {
        copy,
        untitled: '未命名',
        lessonMark: '一课一图',
        stage: '高中',
        subject: '',
        subjectCustom: '其他',
        lessonKind: '新授课',
        guide: '指引读图',
        sheet: '半成品学习单',
        quiz: '拖拽练习',
        draw: '自主绘图',
        drawHint: '把分支画出来。',
        spark: 'AI激发',
        sparkHint: '先别看原图。',
        compare: '与专家图对比',
        compareHint: '对照原图。',
        refine: '完善迭代',
        refineHint: '再改一版。',
        scoreLabel: '得分',
        levelHigh: '优秀',
        levelMid: '良好',
        levelLow: '再练练',
        commentOk: '稳。',
        commentBad: '再改。',
      }
    )
    expect(classroomLessonPageHtml.value.indexOf('"id":"quiz"')).toBeLessThan(
      classroomLessonPageHtml.value.indexOf('"id":"guide"')
    )
    expect(classroomLessonPageHtml.value).not.toContain('"id":"sheet"')
    classroomLessonActivityOrder.value = ['draw']
    generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      {
        copy,
        untitled: '未命名',
        lessonMark: '一课一图',
        stage: '高中',
        subject: '',
        subjectCustom: '其他',
        lessonKind: '新授课',
        guide: '指引读图',
        sheet: '半成品学习单',
        quiz: '拖拽练习',
        draw: '自主绘图',
        drawHint: '把分支画出来。',
        spark: 'AI激发',
        sparkHint: '先别看原图。',
        compare: '与专家图对比',
        compareHint: '对照原图。',
        refine: '完善迭代',
        refineHint: '再改一版。',
        scoreLabel: '得分',
        levelHigh: '优秀',
        levelMid: '良好',
        levelLow: '再练练',
        commentOk: '稳。',
        commentBad: '再改。',
      }
    )
    expect(classroomLessonPageHtml.value).toContain('"kind":"draw"')
    expect(classroomLessonPageHtml.value).toContain('把分支画出来。')
    classroomLessonActivityOrder.value = []
    expect(
      generateClassroomLessonPage(
        nodes,
        [{ id: 'e1', source: 'topic', target: 'a' }],
        new Map(),
        undefined,
        null,
        {
          copy,
          untitled: '未命名',
          lessonMark: '一课一图',
          stage: '高中',
          subject: '',
          subjectCustom: '其他',
          lessonKind: '新授课',
          guide: '指引读图',
          sheet: '半成品学习单',
          quiz: '拖拽练习',
          draw: '自主绘图',
          drawHint: '把分支画出来。',
          scoreLabel: '得分',
          levelHigh: '优秀',
          levelMid: '良好',
          levelLow: '再练练',
          commentOk: '稳。',
          commentBad: '再改。',
        }
      )
    ).toBe('empty')
    expect(classroomLessonGenerateState.value).toBe('needPlan')
    classroomLessonPlanMode.value = 'preset'
    classroomLessonPreset.value = 'scaffold-ladder'
    classroomLessonActivityOrder.value = ['guide', 'sheet', 'quiz']
    classroomLessonSubject.value = ''
    classroomLessonSubjectCustom.value = ''
    classroomLessonNotes.value = ''
  })

  it('uses the model script for the tour, the drawing hint, and the note', () => {
    classroomLessonPlanMode.value = 'custom'
    classroomLessonActivityOrder.value = ['guide', 'draw']
    classroomLessonNotes.value = '请多举生活例子'
    const nodes: DiagramNode[] = [
      { ...node('topic', '机器学习'), type: 'topic', position: { x: 0, y: 0 } },
      { ...node('a', '数据', 'topic'), position: { x: 200, y: 20 } },
    ]
    const result = generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      {
        copy,
        untitled: '未命名',
        lessonMark: '一课一图',
        stage: '高中',
        subject: '信息技术',
        subjectCustom: '其他',
        lessonKind: '新授课',
        guide: '指引读图',
        sheet: '半成品学习单',
        quiz: '拖拽练习',
        draw: '自主绘图',
        drawHint: '把分支画出来。',
        spark: 'AI激发',
        sparkHint: '先别看原图。',
        compare: '与专家图对比',
        compareHint: '对照原图。',
        refine: '完善迭代',
        refineHint: '再改一版。',
        scoreLabel: '得分',
        levelHigh: '优秀',
        levelMid: '良好',
        levelLow: '再练练',
        commentOk: '稳。',
        commentBad: '再改。',
      },
      {
        overview: '这张图先看整体。',
        branches: [{ id: 'a', narration: '数据这一支讲采集。' }],
        sparks: ['还能想到什么？'],
        drawHint: '只留中心，自己画出数据这一支。',
        note: '用食堂菜单举例。',
      }
    )
    expect(result).toBe('ready')
    expect(classroomLessonPageHtml.value).toContain('这张图先看整体。')
    expect(classroomLessonPageHtml.value).toContain('数据这一支讲采集。')
    expect(classroomLessonPageHtml.value).toContain('只留中心，自己画出数据这一支。')
    expect(classroomLessonPageHtml.value).toContain('用食堂菜单举例。')
    expect(classroomLessonPageHtml.value).not.toContain('请多举生活例子')
    expect(classroomLessonPageHtml.value).not.toContain('还能想到什么？')
    classroomLessonPlanMode.value = 'preset'
    classroomLessonActivityOrder.value = ['guide', 'sheet', 'quiz']
    classroomLessonNotes.value = ''
  })

  it('uses the diverge and compare sequences on the recommended presets', () => {
    classroomLessonPlanMode.value = 'preset'
    classroomLessonPreset.value = 'read-then-quiz'
    const nodes: DiagramNode[] = [
      { ...node('topic', '机器学习'), type: 'topic', position: { x: 0, y: 0 } },
      { ...node('a', '数据', 'topic'), position: { x: 200, y: 20 } },
    ]
    const labels = {
      copy,
      untitled: '未命名',
      lessonMark: '一课一图',
      stage: '高中',
      subject: '信息技术',
      subjectCustom: '其他',
      lessonKind: '新授课',
      guide: '指引读图',
      sheet: '半成品学习单',
      quiz: '拖拽练习',
      draw: '自主绘图',
      drawHint: '把分支画出来。',
      spark: 'AI激发',
      sparkHint: '先别看原图。',
      compare: '与专家图对比',
      compareHint: '对照原图。',
      refine: '完善迭代',
      refineHint: '再改一版。',
      scoreLabel: '得分',
      levelHigh: '优秀',
      levelMid: '良好',
      levelLow: '再练练',
      commentOk: '稳。',
      commentBad: '再改。',
    }
    generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      labels,
      {
        overview: '',
        branches: [],
        sparks: ['还能想到什么？'],
        drawHint: '',
        note: '',
      }
    )
    expect(classroomLessonPageHtml.value.indexOf('"id":"spark"')).toBeLessThan(
      classroomLessonPageHtml.value.indexOf('"id":"draw"')
    )
    expect(classroomLessonPageHtml.value).toContain('还能想到什么？')
    classroomLessonPreset.value = 'sheet-first'
    generateClassroomLessonPage(
      nodes,
      [{ id: 'e1', source: 'topic', target: 'a' }],
      new Map(),
      undefined,
      null,
      labels
    )
    expect(classroomLessonPageHtml.value.indexOf('"id":"draw"')).toBeLessThan(
      classroomLessonPageHtml.value.indexOf('"id":"compare"')
    )
    expect(classroomLessonPageHtml.value.indexOf('"id":"compare"')).toBeLessThan(
      classroomLessonPageHtml.value.indexOf('"id":"refine"')
    )
    classroomLessonPreset.value = 'scaffold-ladder'
  })
})

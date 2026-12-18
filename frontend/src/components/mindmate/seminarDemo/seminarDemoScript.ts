/**
 * Fixed cross-school seminar about 《两小儿辩日》.
 * Spoken lines, MindMate replies, and the double-bubble are prepared ahead of time.
 */
import { seminarBriefSeedContent } from '@/utils/mindmateSeminarCards'

import { SEMINAR_DEMO_DIAGRAM_TITLE } from './seminarDemoDiagram'
import { SEMINAR_DEMO_SCIENCE_REPLY, SEMINAR_DEMO_TOOLS_REPLY } from './seminarDemoReplies'

export interface SeminarDemoPerson {
  id: string
  userId: number
  name: string
  role: 'leader' | 'researcher' | 'expert' | 'leadPrep' | 'coPrep' | 'observer'
  organizationName: string
}

export const SEMINAR_DEMO_SESSION_ID = 'seminar-demo'

export const SEMINAR_DEMO_PEOPLE: readonly SeminarDemoPerson[] = [
  {
    id: 'wang',
    userId: 9101,
    name: '王老师',
    role: 'leader',
    organizationName: '北京师范大学昌平附属学校',
  },
  {
    id: 'yang',
    userId: 9102,
    name: '杨老师',
    role: 'researcher',
    organizationName: '海淀区教师进修学校',
  },
  {
    id: 'zhao',
    userId: 9103,
    name: '赵教授',
    role: 'expert',
    organizationName: '北京师范大学',
  },
  {
    id: 'li',
    userId: 9104,
    name: '李老师',
    role: 'leadPrep',
    organizationName: '北京师范大学昌平附属学校',
  },
  {
    id: 'huang',
    userId: 9105,
    name: '黄老师',
    role: 'coPrep',
    organizationName: '北京师范大学昌平附属学校',
  },
  {
    id: 'liu',
    userId: 9106,
    name: '刘老师',
    role: 'observer',
    organizationName: '人大附中第二分校',
  },
  {
    id: 'zhang',
    userId: 9107,
    name: '张老师',
    role: 'observer',
    organizationName: '北京小学',
  },
]

export function seminarDemoBriefContent(labels: {
  topic: string
  goals: string
  participants: string
  resources: string
  visibility: string
  roleLabel: (role: SeminarDemoPerson['role']) => string
}): string {
  const goalLines = SEMINAR_DEMO_GOALS.map((goal, index) => `${index + 1}. ${goal}`)
  const peopleLines = SEMINAR_DEMO_PEOPLE.map(
    (person, index) => `${index + 1}. ${person.name}（${labels.roleLabel(person.role)}）`
  )
  const fileLines = SEMINAR_DEMO_RESOURCES.map((name, index) => `${index + 1}. ${name}`)
  return seminarBriefSeedContent(
    [
      `${labels.topic}\n${SEMINAR_DEMO_TITLE}`,
      `${labels.goals}\n${goalLines.join('\n')}`,
      `${labels.participants}\n${labels.visibility}`,
      peopleLines.join('\n'),
      `${labels.resources}\n${fileLines.join('\n')}`,
    ].join('\n\n')
  )
}

export const SEMINAR_DEMO_TITLE = '《两小儿辩日》文言文教学中思辨能力培养'

export const SEMINAR_DEMO_GOALS: readonly string[] = [
  '明晰文言文课堂培育思辨能力的切入点，厘清“组织课堂问题设计与辩论，有理有据质疑、辩证思考”在本课的落实路径。',
  '交流并打磨以思辨为导向的教学活动，引导学生读懂两小儿的论据逻辑，理解“孔子不能决”背后蕴含的理性精神，提升学生证据意识与辩证表达能力。',
]

export interface SeminarDemoDocument {
  id: string
  filename: string
  contentType: string
  uploaderName: string
  /** Served copy of the original file. Missing file falls back to text. */
  sourceUrl: string
  text: string
}

export const SEMINAR_DEMO_DOCUMENTS: readonly SeminarDemoDocument[] = [
  {
    id: '00000000-0000-4000-8000-0000000000d1',
    filename: '《两小儿辩日》初版教学设计.docx',
    contentType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    uploaderName: '李老师',
    sourceUrl: '/seminar-demo/lesson.docx',
    text: [
      '课题：《两小儿辩日》',
      '学校：北京师范大学昌平附属学校',
      '设计：梁静',
      '',
      '初版活动是先落实字词，再问“你支持哪个小儿的看法？”。试讲里讨论容易散：有的学生说孔子都不能决，所以没有标准答案；有的学生直接站队；少数学生感到两人依据不一样，却说不出区别。',
      '',
      '卡点：学生把“孔子不能决也”听成没有答案，没有走到两套判断标准。',
    ].join('\n'),
  },
  {
    id: '00000000-0000-4000-8000-0000000000d2',
    filename: '教材《两小儿辩日》.pdf',
    contentType: 'application/pdf',
    uploaderName: '李老师',
    sourceUrl: '/seminar-demo/textbook.pdf',
    text: [
      '孔子东游，见两小儿辩斗，问其故。',
      '',
      '一儿曰：“我以日始出时去人近，而日中时远也。”一儿以日初出远，而日中时近也。',
      '',
      '一儿曰：“日初出大如车盖，及日中则如盘盂，此不为远者小而近者大乎？”',
      '',
      '一儿曰：“日初出沧沧凉凉，及其日中如探汤，此不为近者热而远者凉乎？”',
      '',
      '孔子不能决也。两小儿笑曰：“孰为汝多知乎？”',
    ].join('\n'),
  },
  {
    id: '00000000-0000-4000-8000-0000000000d3',
    filename: '思维发展型课堂的概念、要素与设计.pdf',
    contentType: 'application/pdf',
    uploaderName: '赵教授',
    sourceUrl: '/seminar-demo/thinking-classroom.pdf',
    text: [
      '赵国庆、熊雅雯、王晓玲',
      '《思维发展型课堂的概念、要素与设计》，中国电化教育，2018。',
      '',
      '思维发展型课堂把思维培养放进具体学科，而不是另开一门思维课。设计要抓住真实问题、可检验的学习目标和能暴露思维过程的活动。',
      '',
      '本课对应：必达目标是让学生指出两套判断标准各自能证明什么、不能证明什么，而不是记住太阳远近的科学结论。',
    ].join('\n'),
  },
  {
    id: '00000000-0000-4000-8000-0000000000d4',
    filename: '论思维可视化工具教学应用的原则和着力点.pdf',
    contentType: 'application/pdf',
    uploaderName: '赵教授',
    sourceUrl: '/seminar-demo/thinking-tools.pdf',
    text: [
      '赵国庆、杨宣洋、熊雅雯',
      '《论思维可视化工具教学应用的原则和着力点》，2019。',
      '',
      '可视化工具用来把思维过程摊开，而不是替学生画出标准答案。对比类图形适合呈现“相同点”和“各自依据”。',
      '',
      '本课对应：双气泡图中间写两小儿都在解释远近，两侧分别写视觉大小（车盖、盘盂）和身体冷热（沧沧凉凉、如探汤）。不评谁对谁错。',
    ].join('\n'),
  },
]

export const SEMINAR_DEMO_RESOURCES: readonly string[] = SEMINAR_DEMO_DOCUMENTS.map(
  (file) => file.filename
)

export interface SeminarDemoHighlight {
  id: string
  author: string
  quote: string
  /** Transcript item whose bubble this excerpt was pinned from. */
  sourceId: string
}

export const SEMINAR_DEMO_HIGHLIGHTS: readonly SeminarDemoHighlight[] = [
  {
    id: 'h-li',
    author: '李老师',
    sourceId: 'm2',
    quote: '课堂上最大卡点就是，学生把“孔子不能决也”简单理解成没有答案，抓不到背后思辨的内核。',
  },
  {
    id: 'h-zhao',
    author: '赵教授',
    sourceId: 'm3',
    quote:
      '两个小儿争论的并不是太阳远近本身，他们采用的是两套完全不一样的判断标尺：一个依靠视觉感知物体大小（车盖、盘盂），另一个依靠身体感受温度（沧沧凉凉、如探汤）。',
  },
  {
    id: 'h-mate',
    author: 'MindMate',
    sourceId: 'm5',
    quote:
      '同样的现象，用不同的尺子量，会得到矛盾的结论；视觉大小和触觉温度这两把尺子，在这个情境里都不可靠。',
  },
]

export interface SeminarDemoArtifact {
  id: string
  title: string
  by: string
  kind: 'diagram' | 'doc'
}

export const SEMINAR_DEMO_ARTIFACTS: readonly SeminarDemoArtifact[] = [
  { id: 'a-diagram', title: SEMINAR_DEMO_DIAGRAM_TITLE, by: '赵教授', kind: 'diagram' },
  { id: 'a-path', title: '思维策略工具方案', by: '王老师', kind: 'doc' },
]

export type SeminarDemoBlock =
  | { type: 'text'; text: string }
  | { type: 'diagram' }
  | { type: 'summary'; lines: readonly { label: string; text: string }[] }

export type SeminarDemoItem =
  | { kind: 'speech'; id: string; who: string; time: string; text: string }
  | {
      kind: 'agent'
      id: string
      agent: 'mindmate' | 'mindgraph'
      time: string
      blocks: readonly SeminarDemoBlock[]
    }
  | { kind: 'notice'; id: string; text: string }

export const SEMINAR_DEMO_ITEMS: readonly SeminarDemoItem[] = [
  {
    kind: 'speech',
    id: 'm1',
    who: 'wang',
    time: '14:06',
    text: '欢迎各位老师参加本次协同教研。李老师上周已完成一次试讲，请李老师简单反馈一下情况。@李老师',
  },
  {
    kind: 'speech',
    id: 'm2',
    who: 'li',
    time: '14:07',
    text: '我试讲的时候，先落实字词，再抛出问题“你支持哪个小儿的看法？”，课堂讨论容易散。不少学生直接说“孔子都不能决，所以这个问题没有标准答案”；一部分学生直接站队偏向其中一方；少数学生意识到两人依据不一样，但再往下追问，就说不出区别了。课堂上最大卡点就是，学生把“孔子不能决也”简单理解成没有答案，抓不到背后思辨的内核。',
  },
  {
    kind: 'notice',
    id: 'n1',
    text: '王老师把李老师的学情反馈设为了精华',
  },
  {
    kind: 'speech',
    id: 'm3',
    who: 'zhao',
    time: '14:09',
    text: '核心问题就在这里。两个小儿争论的并不是太阳远近本身，他们采用的是两套完全不一样的判断标尺：一个依靠视觉感知物体大小（车盖、盘盂），另一个依靠身体感受温度（沧沧凉凉、如探汤）。孔子不能决，不是不知道答案，而是不会用其中一套标准去否定另一套标准。学生说没有标准，恰恰丢掉了这个思辨核心。',
  },
  {
    kind: 'notice',
    id: 'n2',
    text: '王老师把“两套完全不一样的判断标尺”这句设为了精华',
  },
  {
    kind: 'speech',
    id: 'm4',
    who: 'huang',
    time: '14:11',
    text: '六年级学生会追着问，那太阳到底什么时候离人更近？如果不解释科学原理，学生心里会存疑，课堂悬在半空。@MindMate',
  },
  {
    kind: 'agent',
    id: 'm5',
    agent: 'mindmate',
    time: '14:12',
    blocks: [
      {
        type: 'text',
        text: SEMINAR_DEMO_SCIENCE_REPLY,
      },
    ],
  },
  {
    kind: 'notice',
    id: 'n3',
    text: '王老师把 MindMate 回复里的关键信息设为了精华',
  },
  {
    kind: 'speech',
    id: 'm6',
    who: 'zhao',
    time: '14:14',
    text: '科学解释要放在思辨辨析完成之后，作为拓展补充，不能提前给出。一旦先告诉学生“太阳早晚和中午距离差异很小”，学生会直接记住科学结论，不再去审视文本里两套论证逻辑，思辨训练就落空了。',
  },
  {
    kind: 'speech',
    id: 'm7',
    who: 'yang',
    time: '14:15',
    text: '本节课的必达目标，是让学生识别两个小儿各自的判断标准，说清楚这条标准能证明什么、适用在哪里。科学结论不作为必学内容，仅做拓展；不把“谁对谁错”作为课堂评价要点。',
  },
  {
    kind: 'speech',
    id: 'm8',
    who: 'zhao',
    time: '14:16',
    text: '@MindGraph 请对比课文中两小儿的论证逻辑。',
  },
  {
    kind: 'agent',
    id: 'm9',
    agent: 'mindgraph',
    time: '14:17',
    blocks: [
      {
        type: 'text',
        text: '按课文，两小儿不是在争一个可以当场测出的距离，而是各拿一把尺子。\n\n甲：日始出大如车盖，日中则如盘盂，用“近大远小”推出始出近、日中远。乙：日始出沧沧凉凉，日中如探汤，用“近热远凉”推出始出远、日中近。\n\n相同处是都在解释太阳远近，都用眼前经验当证据，结论都落在距离上。不同处是一把尺子看大小，一把尺子看冷热。孔子不能决，是因为不能用大小否定冷热，也不能用冷热否定大小。',
      },
      { type: 'diagram' },
    ],
  },
  {
    kind: 'notice',
    id: 'n4',
    text: '赵教授把「两小儿论证逻辑 · 双气泡图」收入了产物',
  },
  {
    kind: 'speech',
    id: 'm10',
    who: 'wang',
    time: '14:19',
    text: '@MindMate 这节课能借助什么思维策略工具？',
  },
  {
    kind: 'agent',
    id: 'm11',
    agent: 'mindmate',
    time: '14:20',
    blocks: [
      {
        type: 'text',
        text: SEMINAR_DEMO_TOOLS_REPLY,
      },
    ],
  },
  {
    kind: 'notice',
    id: 'n5',
    text: '王老师把「思维策略工具方案」收入了产物',
  },
  {
    kind: 'agent',
    id: 'm12',
    agent: 'mindmate',
    time: '14:21',
    blocks: [
      {
        type: 'summary',
        lines: [
          {
            label: '卡点',
            text: '学生把“孔子不能决”理解成没有标准答案。',
          },
          {
            label: '内核',
            text: '两小儿用的是视觉大小和身体冷热两套标准，孔子不能用一套否定另一套。',
          },
          {
            label: '路径',
            text: '先辨标准，再用双气泡图对比；科学解释放在后面作拓展。不判小儿对错，评价看证据意识和辩证表达。',
          },
        ],
      },
    ],
  },
]

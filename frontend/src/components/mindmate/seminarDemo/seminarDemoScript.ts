/**
 * Fixed cross-school seminar about 《两小儿辩日》.
 * Spoken lines follow the prepared script; MindMate and MindGraph turns
 * fill the placeholders using the textbook, the first-draft lesson plan,
 * and Zhao Guoqing's two papers on thinking classrooms and visual tools.
 */
import { seminarBriefSeedContent } from '@/utils/mindmateSeminarCards'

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

/** One-sentence prompt for the MindGraph double-bubble at 14:17. */
export const SEMINAR_DEMO_DOUBLE_BUBBLE_PROMPT =
  '对比小儿甲和小儿乙。左侧中心词只能写“小儿甲”，右侧中心词只能写“小儿乙”，不要把论据写进中心词。小儿甲的不同点写视觉大小、近大远小、早晨近、中午远；小儿乙的不同点写触觉温度、近热远凉、早晨远、中午近。相同点写解释太阳远近、拿眼前经验当证据。'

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
  { id: 'a-diagram', title: '两小儿论证逻辑 · 双气泡图', by: '赵教授', kind: 'diagram' },
  { id: 'a-path', title: '思维策略工具方案', by: '王老师', kind: 'doc' },
]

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

export const SEMINAR_DEMO_PATH_STEPS: readonly string[] = [
  '先接住学情。让学生说出试讲里的三种反应：没有标准答案、站队、说不出两套依据的区别。点明卡点：把“孔子不能决也”听成了“没有答案”。',
  '必达只做一件事。学生能指出甲依据视觉大小（车盖、盘盂），乙依据身体冷热（沧沧凉凉、如探汤），并说清每条标准能证明什么、不能证明距离。',
  '用双气泡图对比，不评谁对谁错。中间写相同点，两侧写判断标准。追问：孔子为什么不能用其中一套标准否定另一套。',
  '科学解释后置。等标准辨清之后，再补充：同一天远近几乎不变；凉和热来自大气路程与受热，不是离人更近。不作为必学，也不作为评价要点。',
  '评价看证据和表达。看学生能否有理有据地质疑、说清适用边界，而不是站在哪一个小儿一边。',
]

/** 14:12 MindMate reply to the science question. */
export const SEMINAR_DEMO_SCIENCE_REPLY = `针对《两小儿辩日》教学中出现的“讨论发散”和“迷思概念固化”问题，核心在于学生未能识别出**“感官经验的局限性”**与**“判断标准的多元性”**之间的冲突。学生将“孔子不能决”等同于“无解”，是因为他们潜意识里认为真理是唯一的、且可以通过单一感官直接获取的。

为了打破这一僵局，我们需要设计一个强力的认知冲突，让学生意识到：**同样的现象，用不同的尺子量，会得到矛盾的结论；而这两把尺子（视觉大小 vs 触觉温度）在特定情境下都不可靠。**

以下是基于“暴露迷思—制造冲突—探究解释—重构认知”四步骤的教学设计方案：

### 一、暴露迷思：从“站队”转向“找尺子”

不要直接问“支持谁”，这会导致情绪化站队。改为诊断性提问，暴露学生的思维模型。

1. **情境重现与预测**：
    * 教师：“如果穿越回古代，你就是那个路人甲。早晨看到太阳像车盖一样大，中午像盘盂一样小，你会觉得什么时候近？”
    * 学生A：“早晨近，因为近大远小。”（记录板书：**视觉标尺：近大远小**）
    * 教师：“中午摸起来像把手伸进热水里烫手，早晨凉飕飕，你会觉得什么时候近？”
    * 学生B：“中午近，因为离热源越近越热。”（记录板书：**触觉标尺：近热远冷**）

2. **锁定迷思**：
    * 教师追问：“这两个小朋友吵得不可开交，是因为他们看到的太阳不一样吗？”
    * 引导学生发现：**太阳是同一个太阳，但他们的‘测量工具’不一样。**
    * **关键卡点暴露**：此时大部分学生会认为，“只要有一个标准是对的，另一个就是错的”，或者“孔子不知道答案”。

### 二、制造冲突：引入“反直觉”的现代实验/类比

这是最关键的一步。利用**方法一：生活经验与科学知识的不一致**，以及**方法三：呈现反直觉现象**。

**策略：构建“失效的尺子”实验场**

不要直接讲天文知识，先在课堂上制造两个小型的“认知崩塌”时刻，证明两小儿的尺子都有缺陷。

#### 冲突点 1：视觉标尺的失效（针对“近大远小”）

* **活动设计**：出示两张完全相同的圆形卡片。
    * 一张放在远处，一张放在近处。问：“哪个大？”（学生答：近处的大。）
    * **反转**：拿出一个放大镜或凸透镜，放在远处的卡片前，或者通过盛水的圆底烧瓶看远处的卡片。
    * **现象**：远处的物体看起来变大了，甚至比近处的还大。
    * **提问**：“这时候，‘近大远小’这个尺子还准吗？如果大气层像一个巨大的透镜（折射），我们的眼睛会被欺骗吗？”
    * **点拨**：告诉学生，早晨太阳在地平线附近，光线穿过的大气层更厚，发生折射和背景参照物（树木、房屋）的对比错觉，导致视觉上的“变大”。**视觉这把尺子，在这里失灵了。**

#### 冲突点 2：触觉标尺的失效（针对“近热远冷”）

* **活动设计**：准备一杯温水（40度）和一杯冰水（5度）。
    * 让学生先摸冰水，再摸温水，感觉温水很热。
    * 让学生先摸热水（60度，注意安全），再摸同一杯温水，感觉温水很凉。
    * **提问**：“水的温度变了吗？”（没变。）“为什么你的感觉变了？”
    * **引申**：引出**“相对感受”**与**“照射角度”**的概念。
    * **模拟实验**：用手电筒垂直照射桌面（中午）和斜射桌面（早晨）。用温度计测量光斑中心的温度变化（或让学生手背感受）。
    * **现象**：垂直照射时，单位面积接收的能量多，温度高；斜射时，能量分散，温度低。这与距离关系不大，而与**照射角度**有关。
    * **点拨**：中午热不是因为离得近，而是因为阳光直射。**触觉这把尺子，也被干扰因素（角度）欺骗了。**

### 三、探究新解释：孔子的“不能决”是高阶智慧

当两把尺子都出现“误差”或“干扰项”时，回到文本。

1. **重新解读“孔子不能决”**：
    * 教师：“现在我们知道，视觉受大气折射影响，触觉受照射角度影响。两小儿用的都是‘日常经验尺子’，但在复杂的天文现象面前，这两把尺子都不够精准。孔子作为博学之人，他难道不知道‘近大远小’和‘近热远冷’吗？”
    * 引导学生思考：孔子之所以“不能决”，不是因为他无知，而是因为他**尊重事实的复杂性**。他没有简单地用一套经验去否定另一套经验，因为他意识到**单凭感官无法触及天体运行的真相**。

2. **解决“悬在半空”的科学疑问**：
    * 对于六年级学生，必须给出科学定论，但要简化。
    * **展示数据**：地球绕太阳公转轨道是椭圆，但近日点（1月初）和远日点（7月初）的距离差异（约500万公里）相对于日地平均距离（1.5亿公里）来说，对一天内的冷热变化影响微乎其微。
    * **核心结论**：一天之内，地球自转造成的距离变化几乎可以忽略不计。所以，**两小儿争了半天，其实太阳离我们的距离几乎没变。**
    * **升华**：他们争论的不是距离，而是**感官体验**。孔子笑的是这种**“以局部感官经验推断宏大宇宙真理”**的局限性。

### 四、重构认知：从“寻找标准答案”到“审视思维工具”

1. **概念重构**：
    * 绘制**“思维工具评估表”**：

| 判断依据 | 常用规则 | 干扰因素 | 可靠性评估 |
| :--- | :--- | :--- | :--- |
| 视觉（大小） | 近大远小 | 大气折射、背景对比 | 低（易受环境欺骗） |
| 触觉（冷热） | 近热远冷 | 照射角度、日照时长 | 中（受角度影响大） |

    * 让学生明白：**科学思维不是盲目相信感官，而是要找到排除干扰变量的方法（如控制变量法、仪器测量）。**

2. **迁移应用**：
    * 提问：“生活中还有哪些‘看似有理，实则被感官欺骗’的例子？”
    * 例如：筷子插入水中变弯（视觉折射）；铁块比木头凉（导热率不同而非温度不同）。
    * 总结：孔子之“智”，在于知止，在于不妄断。真正的科学精神，是承认感官的局限，并寻求更客观的证据。

---

### 给教师的反思性引导

在设计完上述流程后，你可以进一步思考以下几个维度，以优化课堂的深度：

如果在“制造冲突”环节，学生依然固执地认为“早晨太阳肯定更大，因为我亲眼所见”，你会如何引入“参照物”的概念来辅助解释视觉错觉，而不是直接否定他们的观察？

当学生理解了科学原理后，如何避免让他们产生“古人真笨”的优越感，转而引导他们欣赏两小儿善于观察、敢于质疑权威的精神，以及孔子实事求是的态度？

除了视觉和触觉，如果让你引入第三个维度的证据（比如现代卫星数据或光影长度变化），你会选择在课堂的哪个节点抛出，才能最大程度地激发学生对“多维度验证”重要性的理解？`

/** 14:20 MindMate reply: thinking-strategy tools for this lesson. */
export const SEMINAR_DEMO_TOOLS_REPLY = `《两小儿辩日》是一篇极具思辨价值的文言文，核心在于展现两个儿童基于不同观察角度（视觉大小 vs 触觉冷热）得出的相反结论，以及孔子“不能决也”所体现的实事求是态度。

针对这一知识点，为了引导学生从浅层的故事阅读走向深层的逻辑分析与批判性思维，我为你设计了以下三组思维策略工具的应用方案。这些工具分别对应**思维指引**、**思维激发**和**思维组织**三大类，旨在解决学生思考片面、逻辑不清的问题。

### 方案一：深度辨析与多维视角（核心推荐）

**适用场景**：分析两小儿各自的观点依据，以及评价孔子的态度。
**组合工具**：**换位分析法 (OPV)** + **双气泡图**

#### 1. 思维策略工具：换位分析法 (OPV)

* **核心定位**：打破自我中心，站在不同角色立场分析其利益、视角和感受。
* **应用设计**：
    * **步骤一（小孩A视角）**：学生代入第一个小孩（认为日出近，因为大如车盖；日中远，因为小如盘盂）。分析他的观察依据是什么？他的逻辑链条是怎样的？他为什么坚信自己是对的？
    * **步骤二（小孩B视角）**：学生代入第二个小孩（认为日出远，因为沧沧凉凉；日中近，因为探汤）。分析他的感官体验是什么？他的推理逻辑是什么？
    * **步骤三（孔子视角）**：站在孔子的角度，面对两个孩子的质问，他为什么“不能决”？这体现了他怎样的治学态度？如果是现代科学家，会怎么看？
    * **步骤四（旁观者/读者视角）**：作为读者，我们如何评价这场辩论？谁更有道理？还是都有道理？

#### 2. 可视化工具配合：双气泡图

* **作用**：将OPV分析出的两个小孩的观点进行结构化对比。
* **操作**：
    * 左圈：小孩A的观点及依据（视觉-大小）。
    * 右圈：小孩B的观点及依据（触觉-冷热）。
    * 中间重叠部分：两者的共同点（都基于日常经验观察、都试图用逻辑证明观点、都自信满满）。
* **优势**：通过OPV深入挖掘每个角色的内在逻辑，再通过双气泡图清晰呈现冲突与共性，帮助学生理解“角度不同，结论不同”的道理。

---

### 方案二：因果探究与科学思维

**适用场景**：探究两小儿判断失误的根本原因，以及引入科学解释。
**组合工具**：**复流程图** + **因素分析法 (CAF)**

#### 1. 思维策略工具：因素分析法 (CAF)

* **核心定位**：全面梳理影响事件的所有相关因素，避免思考片面。
* **应用设计**：
    * **问题**：为什么两小儿会根据“大小”和“冷热”得出错误的结论？有哪些因素干扰了他们的判断？
    * **引导思考**：
        * 因素1：视觉错觉（背景参照物不同）。
        * 因素2：大气层对阳光的散射与吸收（早晨斜射路程长，热量散失多；中午直射路程短，热量集中）。
        * 因素3：地面辐射升温的滞后性。
        * 因素4：古代科学知识的局限性。
    * **目的**：让学生明白，看似简单的现象背后有多重复杂因素在起作用，培养系统性思维。

#### 2. 可视化工具配合：复流程图

* **作用**：梳理导致“判断错误”的多重原因及其结果。
* **操作**：
    * 中心框：两小儿辩日（结论相反且均不准确）。
    * 左侧分支（原因分析）：列出CAF分析出的关键因素（如：仅凭单一感官、缺乏科学仪器、受自然现象表象迷惑等）。
    * 右侧分支（结果/启示）：引出孔子的态度（知之为知之）、科学探索的重要性、多角度观察的必要性。
* **优势**：CAF确保了原因的全面性，复流程图则将复杂的因果关系可视化，帮助学生从现象深入到本质。

---

### 方案三：价值评判与批判性思维

**适用场景**：评价孔子的行为，讨论“知”与“不知”的价值。
**组合工具**：**三维分析法 (PMI)** + **圆圈图**

#### 1. 思维策略工具：三维分析法 (PMI)

* **核心定位**：从积极、消极、启发三个维度全面客观分析观点或事件，打破非黑即白思维。
* **应用设计**：
    * **对象**：孔子“不能决也”的行为。
    * **P (Plus, 积极面)**：诚实、实事求是、不耻下问、尊重孩童、严谨治学。
    * **M (Minus, 消极/局限面)**：在当时可能被视作权威缺失、未能当场解答疑惑、知识体系的盲区。
    * **I (Interesting, 启发/有趣点)**：圣人也有不知道的事、知识是无限的、承认无知是智慧的开始、激发了后人对天文现象的探索兴趣。
* **目的**：引导学生辩证地看待权威人物，理解“知不知”的哲学意义，培养理性的批判性思维。

#### 2. 可视化工具配合：圆圈图

* **作用**：围绕核心概念进行联想和定义。
* **操作**：
    * 内圈：核心词“实事求是”或“科学精神”。
    * 外圈：填入通过PMI分析得出的关键词（如：诚实、探索、谦逊、客观、证据等）。
    * 最外层边框：可以写下对这一精神的个人感悟或生活中的类似案例。
* **优势**：PMI提供了深度的分析维度，圆圈图则将这些抽象的品质具象化并建立关联，强化情感态度价值观的教育。

---

### 综合应用建议

在实际教学设计中，建议按照**“感知—分析—升华”**的逻辑串联使用：

1. **初读阶段**：使用**双气泡图**梳理两小儿的观点差异（直观对比）。
2. **深读阶段**：使用**换位分析法 (OPV)** 深入体会两小儿的逻辑和孔子的心理，结合**因素分析法 (CAF)** 探讨现象背后的科学原理（如果有跨学科拓展需求）。
3. **拓展阶段**：使用**三维分析法 (PMI)** 评价孔子的态度，最后用**圆圈图**或**概念图**总结本课的核心人文精神与科学态度。

这种组合不仅覆盖了文本内容的理解，更将思维训练从“信息提取”提升到了“逻辑论证”和“价值判断”的高阶层次。`

export type SeminarDemoBlock =
  | { type: 'text'; text: string }
  | { type: 'diagram' }
  | { type: 'steps'; title: string; steps: readonly string[] }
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
    text: '@MindMate 这节课能借助什么思维略工具？',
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

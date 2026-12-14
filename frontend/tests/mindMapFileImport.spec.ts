/**
 * XMind, MindManager, iMindMap, FreeMind, and EdrawMind files become a mind-map spec.
 */
import { strToU8, zipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import { loadMindMapSpec } from '@/stores/specLoader/mindMap'
import type { Connection, DiagramNode } from '@/types'
import {
  MINDMAP_FILE_PARSE_FAILED,
  decodeMindMapInterchangeToSpec,
} from '@/utils/mindMapFileImport'
import { materializeImportedMindMapAssociations } from '@/utils/mindMapFileImportAssociations'
import {
  isMindMapAssociationConnection,
  mindMapLocationPathKey,
  mindMapNodeSide,
} from '@/utils/mindMapLocation'

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer
}

function textBytes(text: string): ArrayBuffer {
  return toArrayBuffer(strToU8(text))
}

function zipBytes(files: Record<string, string | Uint8Array>): ArrayBuffer {
  const packed: Record<string, Uint8Array> = {}
  for (const [name, text] of Object.entries(files)) {
    packed[name] = typeof text === 'string' ? strToU8(text) : text
  }
  return toArrayBuffer(zipSync(packed))
}

/** 1×1 PNG. Extensionless zip entries must still be kept for xap: and appcell images. */
const TINY_PNG = Uint8Array.from(
  atob(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
  ),
  (char) => char.charCodeAt(0)
)

function l1Texts(spec: Record<string, unknown>, side: 'left' | 'right'): string[] {
  const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
  return loaded.connections
    .filter((edge) => edge.source === 'topic')
    .filter(
      (edge) =>
        mindMapNodeSide(edge.target, {
          nodes: loaded.nodes,
          connections: loaded.connections,
        }) === side
    )
    .map((edge) => loaded.nodes.find((node) => node.id === edge.target)?.text ?? '')
}

function allBranchTexts(spec: Record<string, unknown>): string[] {
  const lists = [spec.children, spec.leftBranches, spec.rightBranches].filter(Array.isArray) as {
    text: string
    children?: { text: string }[]
  }[][]
  const texts: string[] = []
  const walk = (branch: { text: string; children?: { text: string }[] }): void => {
    texts.push(branch.text)
    for (const child of branch.children ?? []) walk(child)
  }
  for (const list of lists) for (const branch of list) walk(branch)
  return texts
}

function parentText(
  nodes: DiagramNode[],
  connections: Connection[],
  childText: string
): string | undefined {
  const child = nodes.find((node) => node.text === childText)
  const edge = connections.find((item) => item.target === child?.id)
  return nodes.find((node) => node.id === edge?.source)?.text
}

describe('decodeMindMapInterchangeToSpec', () => {
  it('reads an XMind Zen map and keeps left and right branches', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify([
          {
            title: 'Sheet 1',
            rootTopic: {
              title: '中心主题',
              structureClass: 'org.xmind.ui.map.unbalanced',
              children: {
                attached: [
                  {
                    title: '右侧',
                    position: { x: 200, y: -20 },
                    children: { attached: [{ title: '子节点' }] },
                  },
                  { title: '左侧', position: { x: -180, y: 10 } },
                ],
              },
            },
          },
          {
            title: 'Sheet 2',
            rootTopic: { title: '附录', children: { attached: [{ title: '条目' }] } },
          },
        ]),
      }),
      'map.xmind'
    )

    expect(spec).toMatchObject({
      type: 'mind_map',
      topic: '中心主题',
      preserveLeftRight: true,
    })
    expect(l1Texts(spec, 'right')).toEqual(['右侧', '附录'])
    expect(l1Texts(spec, 'left')).toEqual(['左侧'])
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    expect(parentText(loaded.nodes, loaded.connections, '子节点')).toBe('右侧')
    expect(parentText(loaded.nodes, loaded.connections, '条目')).toBe('附录')
  })

  it('pins an XMind logic-right map to the right', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify({
          rootTopic: {
            title: 'Root',
            structureClass: 'org.xmind.ui.logic.right',
            children: { attached: [{ title: 'A' }, { title: 'B' }] },
          },
        }),
      }),
      'logic.xmind'
    )

    expect(l1Texts(spec, 'right')).toEqual(['A', 'B'])
    expect(l1Texts(spec, 'left')).toEqual([])
  })

  it('reads XMind 8 content.xml positions', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" xmlns:svg="http://www.w3.org/2000/svg">
        <sheet id="s1">
          <topic id="root">
            <title>Center</title>
            <children>
              <topics type="attached">
                <topic id="a">
                  <title>East</title>
                  <position svg:x="120" svg:y="0"/>
                </topic>
                <topic id="b">
                  <title>West</title>
                  <position svg:x="-90" svg:y="12"/>
                </topic>
              </topics>
            </children>
          </topic>
        </sheet>
      </xmap-content>`
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({ 'content.xml': xml }),
      'legacy.xmind'
    )
    expect(spec.topic).toBe('Center')
    expect(l1Texts(spec, 'right')).toEqual(['East'])
    expect(l1Texts(spec, 'left')).toEqual(['West'])
  })

  it('uses the file name when the XMind root title is empty', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify({
          rootTopic: { title: '   ', children: { attached: [{ title: 'Only' }] } },
        }),
      }),
      '我的导图.xmind'
    )
    expect(spec.topic).toBe('我的导图')
    expect(l1Texts(spec, 'right')).toEqual(['Only'])
    expect(l1Texts(spec, 'left')).toEqual([])
  })

  it('reads FreeMind text, rich content, and sides', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <map version="1.0.1">
        <node TEXT="中心">
          <node TEXT="右" POSITION="right">
            <node TEXT="子"/>
          </node>
          <node POSITION="left">
            <richcontent TYPE="NODE"><html><body><p>左 &amp; 边</p></body></html></richcontent>
          </node>
        </node>
      </map>`
    const spec = decodeMindMapInterchangeToSpec('mm', textBytes(xml), 'notes.mm')
    expect(spec.topic).toBe('中心')
    expect(l1Texts(spec, 'right')).toEqual(['右'])
    expect(l1Texts(spec, 'left')).toEqual(['左 & 边'])
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    expect(parentText(loaded.nodes, loaded.connections, '子')).toBe('右')
  })

  it('reads Freeplane top_or_left and bottom_or_right as sides', () => {
    const xml = `<map><node TEXT="Guide">
      <node TEXT="Right" POSITION="bottom_or_right"/>
      <node TEXT="Left" POSITION="top_or_left"/>
    </node></map>`
    const spec = decodeMindMapInterchangeToSpec('mm', textBytes(xml), 'guide.mm')
    expect(l1Texts(spec, 'right')).toEqual(['Right'])
    expect(l1Texts(spec, 'left')).toEqual(['Left'])
  })

  it('splits a FreeMind map that does not record sides', () => {
    const xml = `<map><node TEXT="Root"><node TEXT="One"/><node TEXT="Two"/></node></map>`
    const spec = decodeMindMapInterchangeToSpec('mm', textBytes(xml), 'plain.mm')
    expect(spec).not.toHaveProperty('preserveLeftRight')
    expect(l1Texts(spec, 'right')).toEqual(['One'])
    expect(l1Texts(spec, 'left')).toEqual(['Two'])
  })

  it('reads an EdrawMind page and places branches by X', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <Page>
        <Shape ID="1" Type="MainIdea">
          <Text><TextBlock><Text><tp><pp>中心</pp></tp></Text></TextBlock></Text>
          <LevelData><SubLevel V="2;3"/></LevelData>
        </Shape>
        <Shape ID="2" Type="MainTopic">
          <Transform><X V="220"/></Transform>
          <Text><TextBlock><Text><tp>右</tp></Text></TextBlock></Text>
          <LevelData><SubLevel V="4"/></LevelData>
        </Shape>
        <Shape ID="3" Type="MainTopic">
          <Transform><X V="-200"/></Transform>
          <Text><TextBlock><Text><pp>左</pp></Text></TextBlock></Text>
        </Shape>
        <Shape ID="4" Type="SubTopic">
          <Text><TextBlock><Text><tp>子节点</tp></Text></TextBlock></Text>
        </Shape>
      </Page>`
    const spec = decodeMindMapInterchangeToSpec(
      'emmx',
      zipBytes({ 'page/page.xml': xml }),
      'map.emmx'
    )
    expect(spec.topic).toBe('中心')
    expect(l1Texts(spec, 'right')).toEqual(['右'])
    expect(l1Texts(spec, 'left')).toEqual(['左'])
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    expect(parentText(loaded.nodes, loaded.connections, '子节点')).toBe('右')
  })

  it('keeps EdrawMind summary, floating, and callout text, and leaves notes off the title', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <Page>
        <Shape ID="1" Type="MainIdea">
          <Text><tp>中心</tp></Text>
          <Note><Text><tp>这是备注</tp></Text></Note>
          <LevelData><SubLevel V="2"/></LevelData>
        </Shape>
        <Shape ID="2" Type="MainTopic">
          <Transform><CX V="300"/></Transform>
          <Text><tp>右</tp></Text>
          <LevelData><Super V="1"/></LevelData>
        </Shape>
        <Shape ID="10" Type="Summary">
          <LevelData><SubLevel V="11"/></LevelData>
          <Shapes V="2"/>
        </Shape>
        <Shape ID="11" Type="SummaryTopic">
          <Text><tp>概括</tp></Text>
          <LevelData><Super V="10"/></LevelData>
        </Shape>
        <Shape ID="20" Type="Floating">
          <Transform><CX V="-40"/></Transform>
          <Text><tp>游离</tp></Text>
          <LevelData><SubLevel V="21"/></LevelData>
        </Shape>
        <Shape ID="21" Type="SubTopic">
          <Text><tp>游离子</tp></Text>
          <LevelData><Super V="20"/></LevelData>
        </Shape>
        <Shape ID="30" Type="Callout">
          <Text><tp>标注</tp></Text>
        </Shape>
      </Page>`
    const spec = decodeMindMapInterchangeToSpec(
      'emmx',
      zipBytes({ 'page/page.xml': xml }),
      'map.emmx'
    )
    expect(spec.topic).toBe('中心')
    expect(allBranchTexts(spec)).toEqual(['游离', '游离子', '右', '概括', '标注'])
    expect(l1Texts(spec, 'left')).toEqual(['游离'])
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    expect(parentText(loaded.nodes, loaded.connections, '游离子')).toBe('游离')
    expect(parentText(loaded.nodes, loaded.connections, '概括')).toBe('中心')
  })

  it('keeps an XMind summary title and ignores the Zen warning stub', () => {
    const withSummary = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify({
          rootTopic: {
            title: 'Build',
            children: {
              attached: [{ title: 'Mobile' }, { title: 'API' }],
              summary: [{ title: 'Core engineering' }],
            },
          },
        }),
        'content.xml': `<?xml version="1.0" encoding="UTF-8"?>
          <xmap-content>
            <sheet id="warn"><topic id="w">
              <title>Warning: This file can not be opened normally, please do not modify and save, otherwise the contents will be permanently lost!</title>
            </topic></sheet>
          </xmap-content>`,
      }),
      'both.xmind'
    )
    expect(withSummary.topic).toBe('Build')
    expect(allBranchTexts(withSummary)).toEqual(['Mobile', 'API', 'Core engineering'])

    const warning = `<?xml version="1.0" encoding="UTF-8"?>
      <xmap-content><sheet id="warn"><topic id="w">
        <title>Warning: This file can not be opened normally, please do not modify and save, otherwise the contents will be permanently lost!</title>
      </topic></sheet></xmap-content>`
    expect(() =>
      decodeMindMapInterchangeToSpec('xmind', zipBytes({ 'content.xml': warning }), 'warn.xmind')
    ).toThrow(MINDMAP_FILE_PARSE_FAILED)
  })

  it('keeps an XMind summary brace, link, and relationship', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify([
          {
            rootTopic: {
              id: 'root',
              title: 'Root',
              children: {
                attached: [
                  {
                    id: 'a',
                    title: 'A',
                    href: 'https://example.com/a',
                    markers: [{ markerId: 'priority-1' }],
                    position: { x: 120, y: 0 },
                    summaries: [{ id: 'sm1', range: '(0,1)', topicId: 'sum1' }],
                    boundaries: [{ id: 'b1', title: 'Group A', range: '(0,1)' }],
                    children: {
                      attached: [
                        { id: 'a1', title: 'A1' },
                        { id: 'a2', title: 'A2' },
                      ],
                      summary: [{ id: 'sum1', title: 'Summary of A' }],
                    },
                  },
                  { id: 'b', title: 'B', position: { x: 80, y: 40 } },
                ],
              },
            },
            relationships: [{ id: 'rel1', end1Id: 'a', end2Id: 'b', title: 'A to B' }],
          },
        ]),
      }),
      'relations.xmind'
    )
    expect(allBranchTexts(spec)).toEqual(['A', 'A1', 'A2', 'B'])
    expect(spec._mindmap_summaries).toEqual([
      { id: 'import-summary-1', text: 'Summary of A', coveredPaths: ['r/0/0', 'r/0/1'] },
    ])
    expect(spec._mindmap_adornments).toMatchObject({
      'r/0': { href: 'https://example.com/a', icon: '🔴' },
    })
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    materializeImportedMindMapAssociations(loaded, spec._mindmap_import_associations)
    const association = loaded.connections.find((edge) => isMindMapAssociationConnection(edge))
    expect(association?.label).toBe('A to B')
    const source = loaded.nodes.find((node) => node.id === association?.source)
    const target = loaded.nodes.find((node) => node.id === association?.target)
    expect([source?.text, target?.text].sort()).toEqual(['A', 'B'])
    const a = loaded.nodes.find((node) => node.text === 'A')
    expect(a && mindMapLocationPathKey(a.id, loaded.connections, { nodes: loaded.nodes })).toBe(
      'r/0'
    )
  })

  it('keeps a prefixed XMind marker and an extensionless resource image', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify({
          rootTopic: {
            title: 'Markers',
            children: {
              attached: [
                {
                  title: 'Flagged',
                  markers: [{ markerId: 'org.xmind.ui.flag-green' }],
                  image: { src: 'xap:resources/pic' },
                },
              ],
            },
          },
        }),
        'resources/pic': TINY_PNG,
      }),
      'markers.xmind'
    )
    expect(spec._mindmap_adornments).toMatchObject({
      'r/0': { icon: '🚩', imageUrl: expect.stringMatching(/^data:image\/png;base64,/) },
    })
  })

  it('keys links to the clockwise split used when a file records no sides', () => {
    const spec = decodeMindMapInterchangeToSpec(
      'xmind',
      zipBytes({
        'content.json': JSON.stringify({
          rootTopic: {
            id: 'root',
            title: 'Clock',
            children: {
              attached: [
                { id: 'a', title: 'A' },
                { id: 'b', title: 'B' },
                { id: 'c', title: 'C', href: 'https://example.com/c' },
                { id: 'd', title: 'D', href: 'https://example.com/d' },
              ],
            },
          },
          relationships: [{ end1Id: 'a', end2Id: 'd', title: 'across' }],
        }),
      }),
      'clock.xmind'
    )
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    const pathOf = (text: string): string | null => {
      const node = loaded.nodes.find((item) => item.text === text)
      return node
        ? mindMapLocationPathKey(node.id, loaded.connections, { nodes: loaded.nodes })
        : null
    }
    expect(pathOf('D')).toBe('l/2')
    expect(pathOf('C')).toBe('l/3')
    expect(spec._mindmap_adornments).toMatchObject({
      'l/2': { href: 'https://example.com/d' },
      'l/3': { href: 'https://example.com/c' },
    })
    materializeImportedMindMapAssociations(loaded, spec._mindmap_import_associations)
    const association = loaded.connections.find((edge) => isMindMapAssociationConnection(edge))
    expect(association?.label).toBe('across')
    const ends = [association?.source, association?.target]
      .map((id) => loaded.nodes.find((node) => node.id === id)?.text)
      .sort()
    expect(ends).toEqual(['A', 'D'])
  })

  it('reads a MindManager map, including side, link, and a floating topic', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <ap:Map xmlns:ap="http://schemas.mindjet.com/MindManager/Application/2003">
        <ap:OneTopic>
          <ap:Topic OId="root">
            <ap:Text PlainText="Plan"/>
            <ap:SubTopics>
              <ap:Topic OId="research">
                <ap:Text PlainText="Research"/>
                <ap:Offset CX="-40" CY="0"/>
                <ap:IconsGroup><ap:Icons><ap:Icon IconType="urn:mindjet:Priority1"/></ap:Icons></ap:IconsGroup>
                <ap:SubTopics><ap:Topic OId="market"><ap:Text PlainText="Market"/></ap:Topic></ap:SubTopics>
              </ap:Topic>
              <ap:Topic OId="launch">
                <ap:Text PlainText="Launch"/>
                <ap:Offset CX="80" CY="0"/>
                <ap:Hyperlink Url="https://example.com/launch"/>
                <ap:NotesGroup><ap:NotesXhtmlData><html><body><p>Leave this note off the title.</p></body></html></ap:NotesXhtmlData></ap:NotesGroup>
              </ap:Topic>
            </ap:SubTopics>
          </ap:Topic>
        </ap:OneTopic>
        <ap:FloatingTopics>
          <ap:Topic OId="legend"><ap:Text PlainText="Legend"/></ap:Topic>
        </ap:FloatingTopics>
        <ap:Relationships>
          <ap:Relationship>
            <ap:Text PlainText="feeds"/>
            <ap:ConnectionGroup Index="0"><ap:Connection><ap:ObjectReference OIdRef="research"/></ap:Connection></ap:ConnectionGroup>
            <ap:ConnectionGroup Index="1"><ap:Connection><ap:ObjectReference OIdRef="launch"/></ap:Connection></ap:ConnectionGroup>
          </ap:Relationship>
        </ap:Relationships>
      </ap:Map>`
    const spec = decodeMindMapInterchangeToSpec(
      'mmap',
      zipBytes({ 'Document.xml': xml }),
      'plan.mmap'
    )
    expect(spec.topic).toBe('Plan')
    expect(l1Texts(spec, 'left')).toEqual(['Research'])
    expect(l1Texts(spec, 'right')).toEqual(['Launch', 'Legend'])
    expect(allBranchTexts(spec)).toEqual(['Research', 'Market', 'Launch', 'Legend'])
    expect(spec._mindmap_adornments).toMatchObject({
      'l/2': { icon: '1️⃣' },
      'r/0': { href: 'https://example.com/launch' },
    })
    expect(spec._mindmap_import_associations).toEqual([
      { sourcePath: 'l/2', targetPath: 'r/0', label: 'feeds' },
    ])
    expect(() =>
      decodeMindMapInterchangeToSpec('xmmap', textBytes(xml), 'plan.xmmap')
    ).not.toThrow()
  })

  it('reads an iMindMap graph of branch edges and branch boxes', () => {
    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <mmGraphModel><root>
        <floatingIdea id="center">
          <properties as="value">
            <property key="com.thinkbuzan.gaia.cell.text">freeCode</property>
            <propertylist key="com.thinkbuzan.gaia.cell.hyperlinks">
              <property><hyperlink><link>www.example.com</link><linkType>WEB</linkType></hyperlink></property>
            </propertylist>
          </properties>
          <mxGeometry as="geometry" x="1000" y="500"/>
        </floatingIdea>
        <branch edge="1" id="branch-html" source="center" target="joint-html">
          <properties as="value">
            <property key="com.thinkbuzan.gaia.cell.order">1</property>
            <property key="com.thinkbuzan.gaia.cell.text">HTML</property>
          </properties>
        </branch>
        <branchNode id="joint-html"><mxGeometry as="geometry" x="1400" y="400"/></branchNode>
        <branch edge="1" id="edge-box" source="joint-html" target="box-css">
          <properties as="value"><property key="com.thinkbuzan.gaia.cell.order">1</property></properties>
        </branch>
        <branchBox id="box-css">
          <properties as="value">
            <property key="com.thinkbuzan.gaia.cell.order">1</property>
            <property key="com.thinkbuzan.gaia.cell.text">CSS</property>
          </properties>
          <mxGeometry as="geometry" x="1600" y="380"/>
        </branchBox>
        <floatingIdea id="float">
          <properties as="value"><property key="com.thinkbuzan.gaia.cell.text">Notes</property></properties>
          <mxGeometry as="geometry" x="600" y="700"/>
        </floatingIdea>
        <branch edge="1" id="branch-ps" source="float" target="joint-ps">
          <properties as="value"><property key="com.thinkbuzan.gaia.cell.text">PS</property></properties>
        </branch>
        <branchNode id="joint-ps"><mxGeometry as="geometry" x="500" y="760"/></branchNode>
        <appcell id="ps-image" parent="branch-ps" style="shape=image;image=pic1"/>
      </root></mmGraphModel>`
    const spec = decodeMindMapInterchangeToSpec(
      'imx',
      zipBytes({ 'data.xml': xml, 'data/pic1': TINY_PNG }),
      'map.imx'
    )
    expect(spec.topic).toBe('freeCode')
    expect(l1Texts(spec, 'right')).toEqual(['HTML'])
    expect(l1Texts(spec, 'left')).toEqual(['Notes'])
    const loaded = loadMindMapSpec(spec, { canvasMode: 'legacy' })
    expect(parentText(loaded.nodes, loaded.connections, 'CSS')).toBe('HTML')
    expect(parentText(loaded.nodes, loaded.connections, 'PS')).toBe('Notes')
    expect(spec._mindmap_adornments).toMatchObject({
      topic: { href: 'https://www.example.com' },
      'l/1/0': { imageUrl: expect.stringMatching(/^data:image\/png;base64,/) },
    })
  })

  it('rejects a file that is not one of the interchange formats', () => {
    expect(() => decodeMindMapInterchangeToSpec('mm', textBytes('not xml'), 'bad.mm')).toThrow(
      MINDMAP_FILE_PARSE_FAILED
    )
    expect(() =>
      decodeMindMapInterchangeToSpec('xmind', zipBytes({ 'readme.txt': 'hi' }), 'bad.xmind')
    ).toThrow(MINDMAP_FILE_PARSE_FAILED)
    expect(() => decodeMindMapInterchangeToSpec('emmx', textBytes('nope'), 'bad.emmx')).toThrow(
      MINDMAP_FILE_PARSE_FAILED
    )
    expect(() => decodeMindMapInterchangeToSpec('mmap', textBytes('nope'), 'bad.mmap')).toThrow(
      MINDMAP_FILE_PARSE_FAILED
    )
    expect(() =>
      decodeMindMapInterchangeToSpec('imx', zipBytes({ 'readme.txt': 'hi' }), 'bad.imx')
    ).toThrow(MINDMAP_FILE_PARSE_FAILED)
  })
})

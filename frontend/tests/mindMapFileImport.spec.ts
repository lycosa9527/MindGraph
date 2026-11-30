/**
 * XMind, FreeMind, and EdrawMind files become a mind-map spec the canvas can lay out.
 */
import { strToU8, zipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import { loadMindMapSpec } from '@/stores/specLoader/mindMap'
import type { Connection, DiagramNode } from '@/types'
import {
  MINDMAP_FILE_PARSE_FAILED,
  decodeMindMapInterchangeToSpec,
} from '@/utils/mindMapFileImport'
import { mindMapNodeSide } from '@/utils/mindMapLocation'

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer
}

function textBytes(text: string): ArrayBuffer {
  return toArrayBuffer(strToU8(text))
}

function zipBytes(files: Record<string, string>): ArrayBuffer {
  const packed: Record<string, Uint8Array> = {}
  for (const [name, text] of Object.entries(files)) {
    packed[name] = strToU8(text)
  }
  return toArrayBuffer(zipSync(packed))
}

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

  it('rejects a file that is not one of the three formats', () => {
    expect(() => decodeMindMapInterchangeToSpec('mm', textBytes('not xml'), 'bad.mm')).toThrow(
      MINDMAP_FILE_PARSE_FAILED
    )
    expect(() =>
      decodeMindMapInterchangeToSpec('xmind', zipBytes({ 'readme.txt': 'hi' }), 'bad.xmind')
    ).toThrow(MINDMAP_FILE_PARSE_FAILED)
    expect(() => decodeMindMapInterchangeToSpec('emmx', textBytes('nope'), 'bad.emmx')).toThrow(
      MINDMAP_FILE_PARSE_FAILED
    )
  })
})

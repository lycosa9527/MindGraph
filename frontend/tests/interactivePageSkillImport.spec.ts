import { strToU8, zipSync } from 'fflate'
import { describe, expect, it, vi } from 'vitest'

import { fitSkillGuidance } from '@/interactivePages/skillGuidance'
import { importPresentationSkill } from '@/interactivePages/skillImport'

function folderFile(path: string, text: string) {
  const file = new File([text], path.slice(path.lastIndexOf('/') + 1))
  return Object.defineProperty(file, 'webkitRelativePath', { value: path })
}

function zip(entries: Record<string, string>) {
  const data = Object.fromEntries(
    Object.entries(entries).map(([path, text]) => [path, strToU8(text)])
  )
  return new File([new Uint8Array(zipSync(data))], 'presentation.ZIP')
}

const style = {
  name: 'black-gold',
  label: '黑金述职',
  palette: { primary: 'C9A66B', accent: '#e8cf9a', bg_top: '0b0a09', text: 'F3EBDD' },
  fonts: { heading_ea: 'Source Han Serif SC', body_latin: 'Arial', extra: 'NOT_GUIDANCE' },
  shape: { shadow: false, radius: 0.06 },
  decor: { number_style: 'diamond', chrome: 'NOT_GUIDANCE\n' },
  rules: ['金色只做细线、数字和小面积点缀', '标题用宋体'],
  unrelated: 'NOT_GUIDANCE',
}

describe('importPresentationSkill', () => {
  it('reads standalone Markdown with or without skill front matter', async () => {
    const text =
      '\uFEFF---\r\nname: "guizang-ppt-skill"\r\ntools: ignored\r\n---\r\n# Deck\r\nUse whitespace.'
    expect(await importPresentationSkill([new File([text], 'SKILL.md')])).toEqual({
      name: 'guizang-ppt-skill',
      guidance: '# Deck\nUse whitespace.',
      styles: [],
    })
    const plain = await importPresentationSkill([new File(['One idea per slide.'], '我的模板.md')])
    expect(plain.name).toBe('我的模板')
    expect(plain.guidance).toBe('One idea per slide.')
  })

  it('keeps the shallowest GitHub SKILL.md when nested examples also ship one', async () => {
    const result = await importPresentationSkill([
      zip({
        'html-ppt-skill-main/SKILL.md':
          '---\nname: html-ppt\ndescription: Classroom slides.\n---\n# Deck\nUse cards.',
        'html-ppt-skill-main/examples/demo/SKILL.md': '---\nname: nested\n---\n# Nested',
        'html-ppt-skill-main/references/scenario-routing.md': 'Pick a classroom scene.',
      }),
    ])
    expect(result.name).toBe('html-ppt')
    expect(result.guidance).toContain('Classroom slides.')
    expect(result.guidance).toContain('Use cards.')
  })

  it('imports only the selected skill’s references and Luobo presets from an archive', async () => {
    const file = zip({
      'luobo-ppt-main/SKILL.md': '---\nname: luobo-ppt\n---\n# 萝卜 PPT',
      'luobo-ppt-main/references/layouts.md': '版式库',
      'luobo-ppt-main/references/generate.md': '从零生成',
      'luobo-ppt-main/references/styles/index.json': '{"styles":[]}',
      'luobo-ppt-main/references/styles/black-gold.json': JSON.stringify(style),
      'luobo-ppt-main/references/styles/config.json': 'NOT_GUIDANCE',
      'luobo-ppt-main/references/imagegen_config.md': 'NOT_GUIDANCE',
      'luobo-ppt-main/references/design-secrets.md': 'NOT_GUIDANCE',
      'luobo-ppt-main/references/design-auth.md': 'NOT_GUIDANCE',
      'luobo-ppt-main/references/配色配置.md': 'NOT_GUIDANCE',
      'luobo-ppt-main/references/styles/ApiKeySettings.json': 'NOT_GUIDANCE',
      'luobo-ppt-main/scripts/setup.js': 'throw new Error("NOT_GUIDANCE")',
      'luobo-ppt-main/.env': 'NOT_GUIDANCE',
      'other/references/design.md': 'NOT_GUIDANCE',
      'other/references/styles/broken.json': 'not JSON',
      '__MACOSX/SKILL.md': 'NOT_GUIDANCE',
    })
    const result = await importPresentationSkill([file])
    expect(result.name).toBe('luobo-ppt')
    expect(result.guidance).toContain('萝卜 PPT')
    expect(result.guidance).toContain('版式库')
    expect(result.guidance).toContain('从零生成')
    expect(result.styles).toHaveLength(1)
    expect(result.styles[0]).toMatchObject({
      name: '黑金述职',
      palette: { primary: '#C9A66B', accent: '#E8CF9A', background: '#0B0A09', text: '#F3EBDD' },
    })
    for (const rule of style.rules) expect(result.styles[0].guidance).toContain(rule)
    for (const detail of [
      'Source Han Serif SC',
      'Arial',
      'shadow: false',
      'radius: 0.06',
      'diamond',
    ]) {
      expect(result.styles[0].guidance).toContain(detail)
    }
    expect(JSON.stringify(result)).not.toContain('NOT_GUIDANCE')
    const downloaded = new Uint8Array(await file.arrayBuffer())
    expect(await importPresentationSkill(downloaded)).toEqual(result)
  })

  it('keeps later references through both import and three-skill request clipping', async () => {
    const refs = [
      'layouts',
      'generate',
      'style_extraction',
      'fonts',
      'critique',
      '03-图表与数据可视化',
      '04-动画',
    ]
    const skill = await importPresentationSkill([
      folderFile('deck/SKILL.md', '# Main\n' + 'x'.repeat(12000)),
      ...refs.map((name) =>
        folderFile(`deck/references/${name}.md`, `Rule: ${name}\n` + 'y'.repeat(8000))
      ),
    ])
    expect(skill.guidance.length).toBeLessThanOrEqual(21000)
    const combined = fitSkillGuidance(`Style\n${skill.guidance}`, 7666)
    expect(combined.length).toBeLessThanOrEqual(7666)
    expect(combined).toContain('Style\n# Main')
    for (const name of refs) expect(combined).toContain(`Rule: ${name}`)
    expect(fitSkillGuidance('A🌏B', 2)).toBe('A')
  })

  it('stops reading the folder after closing a picker mid-import', async () => {
    const main = folderFile('slides/SKILL.md', '# Deck')
    const reference = folderFile('slides/references/layout.md', 'Rules')
    const pending = Promise.withResolvers<ArrayBuffer>()
    const first = vi.spyOn(main, 'arrayBuffer').mockReturnValue(pending.promise)
    const next = vi.spyOn(reference, 'arrayBuffer')
    const controller = new AbortController()
    const result = importPresentationSkill([main, reference], controller.signal)
    expect(first).toHaveBeenCalledOnce()
    controller.abort()
    pending.resolve(new TextEncoder().encode('# Deck').buffer)
    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
    expect(next).not.toHaveBeenCalled()
  })

  it('skips ZIP processing if the picker is closed before the file read finishes', async () => {
    const archive = new File(['not a zip'], 'skill.zip')
    const controller = new AbortController()
    const result = importPresentationSkill([archive], controller.signal)
    controller.abort()
    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('bounds folder guidance, sanitizes names and never reads unrelated files', async () => {
    const config = folderFile('slides/config.json', 'private')
    const script = folderFile('slides/scripts/run.js', 'throw new Error()')
    const configRead = vi.spyOn(config, 'arrayBuffer')
    const scriptRead = vi.spyOn(script, 'arrayBuffer')
    const preset = { ...style, label: '演示\u202e<>', rules: ['a'.repeat(3000)] }
    const result = await importPresentationSkill([
      config,
      script,
      folderFile('slides/references/styles/one.json', JSON.stringify(preset)),
      folderFile('slides/references/design-system.md', 'Design rules\n' + 'd'.repeat(20_000)),
      folderFile('slides/references/layout-patterns.md', 'Layout rules\n' + 'l'.repeat(20_000)),
      folderFile('slides/references/generation.md', 'Generate rules\n' + 'g'.repeat(20_000)),
      folderFile('slides/references/typography.md', 't'.repeat(20_000)),
      folderFile('slides/skill.MD', '# <Deck>\u202e' + 'x'.repeat(30_000)),
    ])
    expect(configRead).not.toHaveBeenCalled()
    expect(scriptRead).not.toHaveBeenCalled()
    expect(result.name).not.toMatch(/[<>\u202e]/)
    expect(result.name.length).toBeLessThanOrEqual(80)
    expect(result.styles[0].name).toBe('演示')
    expect(result.styles[0].guidance.length).toBeLessThanOrEqual(2000)
    expect(result.guidance.length).toBeLessThanOrEqual(21_000)
    for (const topic of ['Design rules', 'Layout rules', 'Generate rules']) {
      expect(result.guidance).toContain(topic)
    }
  })

  it.each(
    [
      [],
      [new File(['hello'], 'run.js')],
      [new File(['private'], 'credentials.md')],
      [new File([' \n'], 'SKILL.md')],
      [new File(['---\nname: empty\n---'], 'SKILL.md')],
      [new File([new Uint8Array([255, 254])], 'SKILL.md')],
      [new File(['not a zip'], 'skill.zip')],
      [zip({ 'README.md': 'Not a skill' })],
      [zip({ 'a/SKILL.md': 'First', 'b/SKILL.md': 'Second' })],
      [zip({ 'SKILL.md': 'First', 'skill.md': 'Second' })],
      [zip({ 'SKILL.md': 'Deck', '../references/design.md': 'Outside' })],
      [folderFile('slides\\..\\SKILL.md', 'Outside')],
      [zip({ 'SKILL.md': 'Deck', 'references/styles/preset.json': '{' })],
      [
        zip({
          'SKILL.md': 'Deck',
          'references/styles/preset.json': '{"palette":{"primary":"red"}}',
        }),
      ],
    ].map((files) => ({ files }))
  )('rejects malformed or unsafe selection $0', async ({ files }) => {
    await expect(importPresentationSkill(files)).rejects.toThrow()
  })

  it('limits input before reading oversized files or inflating highly compressed documents', async () => {
    const huge = new File(['x'.repeat(300_000)], 'SKILL.md')
    const read = vi.spyOn(huge, 'arrayBuffer')
    await expect(importPresentationSkill([huge])).rejects.toThrow()
    expect(read).not.toHaveBeenCalled()
    await expect(
      importPresentationSkill([zip({ 'SKILL.md': 'x'.repeat(200_000) })])
    ).rejects.toThrow()
    const rows = Array.from({ length: 10 }, (_, i) =>
      folderFile(`slides/references/styles/${i}.json`, 'x'.repeat(240_000))
    )
    const readStyle = vi.spyOn(rows[0], 'arrayBuffer')
    await expect(
      importPresentationSkill([folderFile('slides/SKILL.md', 'Deck'), ...rows])
    ).rejects.toThrow()
    expect(readStyle).not.toHaveBeenCalled()
  })
})

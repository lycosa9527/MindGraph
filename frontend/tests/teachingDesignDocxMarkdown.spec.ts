import { strToU8, zipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import { teachingDesignMarkdownFromDocx } from '@/utils/teachingDesignDocxMarkdown'

function packDocx(documentXml: string): Uint8Array {
  return zipSync({
    'word/document.xml': strToU8(documentXml),
  })
}

describe('teachingDesignMarkdownFromDocx', () => {
  it('rebuilds headings, emphasis, lists, and tables', () => {
    const markdown = teachingDesignMarkdownFromDocx(
      packDocx(`
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body>
            <w:p>
              <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
              <w:r><w:t>基本信息</w:t></w:r>
            </w:p>
            <w:p>
              <w:r><w:rPr><w:b/></w:rPr><w:t>课例名称</w:t></w:r>
              <w:r><w:t>：《呼吸作用》教学设计</w:t></w:r>
            </w:p>
            <w:p>
              <w:r><w:t>• 观察实验现象</w:t></w:r>
            </w:p>
            <w:tbl>
              <w:tr>
                <w:tc><w:p><w:r><w:t>环节</w:t></w:r></w:p></w:tc>
                <w:tc><w:p><w:r><w:t>活动</w:t></w:r></w:p></w:tc>
              </w:tr>
              <w:tr>
                <w:tc><w:p><w:r><w:t>导入</w:t></w:r></w:p></w:tc>
                <w:tc><w:p><w:r><w:t>提出问题</w:t></w:r></w:p></w:tc>
              </w:tr>
            </w:tbl>
          </w:body>
        </w:document>
      `)
    )
    expect(markdown).toContain('# 基本信息')
    expect(markdown).toContain('**课例名称**：《呼吸作用》教学设计')
    expect(markdown).toContain('- 观察实验现象')
    expect(markdown).toContain('| 环节 | 活动 |')
    expect(markdown).toContain('| 导入 | 提出问题 |')
  })

  it('returns empty markdown for a non-docx payload', () => {
    expect(teachingDesignMarkdownFromDocx(new TextEncoder().encode('not-a-docx'))).toBe('')
  })
})

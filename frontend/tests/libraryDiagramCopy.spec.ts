import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '../src')

function source(relativePath: string): string {
  return readFileSync(join(ROOT, relativePath), 'utf8')
}

describe('library diagram copy', () => {
  it('offers copy on the diagram card overflow menu', () => {
    const menu = source('components/library/LibraryDiagramCardMenu.vue')
    expect(menu).toContain('command="copy"')
    expect(menu).toContain('k="sidebar.actions.copy"')
    expect(menu).toContain("diagram.share_role !== 'recipient'")
  })

  it('wires copy on the diagram tab and the all tab', () => {
    expect(source('composables/sidebar/useMyLibraryDiagramPane.ts')).toContain(
      'savedDiagramsStore.duplicateDiagram'
    )
    expect(source('composables/sidebar/useMyResourceLibraryActions.ts')).toContain(
      'savedDiagramsStore.duplicateDiagram'
    )
    expect(source('components/library/MyLibraryResourceCard.vue')).toContain('command="copy"')
  })
})

describe('library card submenu alignment', () => {
  it('keeps submenu labels on the same inset as the other overflow rows', () => {
    const card = source('components/library/MyLibraryResourceCard.vue')
    const diagramMenu = source('components/library/MyLibraryDiagramPane.css')
    expect(card).toContain('.library-conversation-card-menu.user-dropdown-popper')
    expect(card).toContain('.el-dropdown-menu__item.conversation-submenu-item')
    expect(card).toContain('padding: 8px 14px')
    expect(diagramMenu).toContain(
      '.library-diagram-card-menu.user-dropdown-popper .el-dropdown-menu__item.diagram-submenu-item'
    )
    expect(diagramMenu).toContain('padding: 8px 14px')
  })
})

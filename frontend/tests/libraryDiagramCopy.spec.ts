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

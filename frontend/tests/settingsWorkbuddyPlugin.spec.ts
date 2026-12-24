import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '../src')

function source(relativePath: string): string {
  return readFileSync(join(ROOT, relativePath), 'utf8')
}

describe('settings WorkBuddy plugin card', () => {
  it('offers one WorkBuddy download that includes the connector snippet', () => {
    const panel = source('components/settings/SettingsAccountPanels.vue')
    expect(panel).toContain('k="auth.downloadOpenclawSkill"')
    expect(panel).toContain('form.openclawSkillZipUrl')
    expect(panel).not.toContain('copyWorkbuddyConnector')
    expect(source('locales/messages/zh/auth.ts')).toContain('mcp.json')
    expect(source('locales/messages/zh/auth.ts')).not.toContain('auth.copyWorkbuddyConnector')
  })
})

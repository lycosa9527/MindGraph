/**
 * Loads fixtures exported by scripts/validate_mindmap_soft_load_from_pg.py
 * and exercises the real frontend soft/hard load paths.
 *
 * Set PG_MINDMAP_SOFT_DIR for private exports. Skip when no local fixtures are configured.
 */
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { loadSpecForDiagramType } from '@/stores/specLoader'
import { MINDMAP_LEGACY_ID_DATA_KEY } from '@/utils/mindMapIdentityMigrate'

const FIXTURE_DIR =
  process.env.PG_MINDMAP_SOFT_DIR ?? resolve(__dirname, '../../tmp/mindmap_soft_load_e2e/fixtures')

type FixtureFile = { spec: Record<string, unknown> }

function loadFixtures(): FixtureFile[] {
  if (!existsSync(FIXTURE_DIR)) return []
  return readdirSync(FIXTURE_DIR)
    .filter((name) => name.endsWith('.json'))
    .sort()
    .map((name) => {
      const raw = readFileSync(join(FIXTURE_DIR, name), 'utf-8')
      return JSON.parse(raw) as FixtureFile
    })
    .filter((f) => Array.isArray(f.spec?.nodes) && Array.isArray(f.spec?.connections))
}

const fixtures = loadFixtures()

describe('PG mind-map soft load fixtures', () => {
  it.runIf(fixtures.length > 0 || Boolean(process.env.PG_MINDMAP_SOFT_DIR))(
    `soft-loads ${fixtures.length} real PG mind maps without reshuffling positions`,
    () => {
      expect(fixtures.length).toBeGreaterThan(0)
      for (const fixture of fixtures) {
        const soft = loadSpecForDiagramType(structuredClone(fixture.spec), 'mindmap', {
          mindMapCanvasMode: 'v2',
          preferLaidOutMindMapNodes: true,
        })
        const stampedNodes = fixture.spec.nodes as Array<{
          id?: string
          position?: { x?: number; y?: number }
        }>
        expect(soft.nodes).toHaveLength(stampedNodes.length)
        expect(soft.nodes.some((n) => n.id === 'topic')).toBe(true)

        const byId = new Map(stampedNodes.map((node) => [node.id, node.position]))
        for (const node of soft.nodes) {
          const legacy = node.data?.[MINDMAP_LEGACY_ID_DATA_KEY]
          const position =
            byId.get(node.id) ?? (typeof legacy === 'string' ? byId.get(legacy) : undefined)
          expect(position).toBeDefined()
          expect(node.position).toEqual(position)
        }

        const hard = loadSpecForDiagramType(fixture.spec, 'mindmap', {
          mindMapCanvasMode: 'v2',
          preferLaidOutMindMapNodes: false,
        })
        expect(hard.nodes.some((n) => n.id === 'topic')).toBe(true)
        expect(hard.connections.length).toBeGreaterThan(0)

        for (const { nodes, connections } of [soft, hard]) {
          const ids = new Set(nodes.map((node) => node.id))
          expect(ids.size).toBe(nodes.length)
          expect(connections.every((c) => ids.has(c.source) && ids.has(c.target))).toBe(true)
        }
      }
    },
    30000
  )
})

/**
 * vod-js-sdk-v6 still calls require('uuid/v4')(). Delegate to uuid's public
 * export so the bundler selects its browser implementation and Node selects
 * its own. A direct dist/cjs import would pull Node crypto into the browser.
 */
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const uuidDir = join(root, 'node_modules', 'uuid')
const pkgPath = join(uuidDir, 'package.json')

if (!existsSync(pkgPath)) {
  process.exit(0)
}

const pkg = JSON.parse(readFileSync(pkgPath, 'utf8'))
const major = Number.parseInt(String(pkg.version).split('.')[0] ?? '', 10)
if (!Number.isFinite(major) || major < 11) {
  process.exit(0)
}

writeFileSync(join(uuidDir, 'v4.cjs'), `module.exports = require('uuid').v4\n`)
pkg.exports['./v4'] = './v4.cjs'
writeFileSync(pkgPath, `${JSON.stringify(pkg, null, 2)}\n`)

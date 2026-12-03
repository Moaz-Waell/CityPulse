// Generates TypeScript types from the committed OpenAPI exports (docs/api/openapi-*.json).
// Output: src/shared/api/generated/openapi-<service>.ts (committed; CI fails if stale).
import { existsSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import openapiTS, { astToString } from 'openapi-typescript'

const here = dirname(fileURLToPath(import.meta.url))
const apiDir = resolve(here, '../../../docs/api')
const outDir = resolve(here, '../src/shared/api/generated')

const specs = existsSync(apiDir)
  ? readdirSync(apiDir).filter((f) => /^openapi-[a-z]+\.json$/.test(f)).sort()
  : []

if (specs.length === 0) {
  console.log('gen:api: no docs/api/openapi-*.json found yet — nothing to generate.')
  process.exit(0)
}

mkdirSync(outDir, { recursive: true })
for (const file of specs) {
  const ast = await openapiTS(pathToFileURL(join(apiDir, file)))
  const header = `/* GENERATED FILE — do not edit. Source: docs/api/${file}. Run \`npm run gen:api\`. */\n`
  const out = join(outDir, file.replace(/\.json$/, '.ts'))
  writeFileSync(out, header + astToString(ast))
  console.log(`gen:api: wrote src/shared/api/generated/${file.replace(/\.json$/, '.ts')}`)
}

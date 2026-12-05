// Replaces __INLINE_SCRIPT_HASHES__ in security-headers.conf with the CSP hashes of the inline
// scripts in the built index.html. Usage: node render-csp.mjs <index.html> <security-headers.conf>
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'

const PLACEHOLDER = '__INLINE_SCRIPT_HASHES__'
const [htmlPath, confPath] = process.argv.slice(2)

// The HTML parser turns CRLF into LF before the browser hashes a script (Windows checkouts).
const html = readFileSync(htmlPath, 'utf8').replace(/\r\n?/g, '\n')
const inline = [...html.matchAll(/<script(?![^>]*\ssrc=)[^>]*>([\s\S]*?)<\/script>/gi)]
const hashes = inline.map(([, code]) => `'sha256-${createHash('sha256').update(code).digest('base64')}'`)

const conf = readFileSync(confPath, 'utf8')
if (!conf.includes(PLACEHOLDER)) throw new Error(`${PLACEHOLDER} not found in ${confPath}`)
writeFileSync(confPath, conf.replaceAll(PLACEHOLDER, hashes.join(' ')))
console.log(`CSP: ${hashes.length} inline script hash(es): ${hashes.join(' ')}`)

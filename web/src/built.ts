import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from 'vite'
import type { TestProject } from 'vitest/node'

// The web tests' one build of the pages, for those that open them: each had built its own, and a build
// runs the engine in Pyodide twice over

declare module 'vitest' {
  export interface ProvidedContext {
    dist: string
  }
}

export default async function ({ provide }: TestProject) {
  const dist = mkdtempSync(join(tmpdir(), 'twinky-dist-'))
  await build({ logLevel: 'silent', build: { outDir: dist, emptyOutDir: true } })
  provide('dist', dist)
  return () => rmSync(dist, { recursive: true, force: true })
}

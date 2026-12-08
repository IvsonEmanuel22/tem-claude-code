// Gera preview/cobra.js com a Cobra Fumando exatamente como o mod desenha (snakeSvg de draw.ts).
// Rode da raiz do repositório depois de mudar a arte ou o draw.ts:  node preview/gerar_cobra.mjs
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const hooks = 'src/mod/hooks'
const tmp = mkdtempSync(join(tmpdir(), 'tem-cobra-'))
try {
  // O Node roda TypeScript direto, mas exige a extensão nos imports relativos.
  for (const f of ['art', 'rules', 'draw']) {
    const src = readFileSync(join(hooks, `${f}.ts`), 'utf8').replace(/from '\.\/(\w+)'/g, "from './$1.ts'")
    writeFileSync(join(tmp, `${f}.ts`), src)
  }
  const { snakeSvg } = await import(pathToFileURL(join(tmp, 'draw.ts')).href)
  const poses = ['calm', 'work', 'wait', 'alert', 'read', 'edit', 'agent', 'think', 'done']
  // A versão parada só muda o <style>: guarda o SVG animado inteiro e, da parada, só o estilo.
  const style = svg => svg.match(/<style>[^]*?<\/style>/)[0]
  const out = { anim: {}, still: {}, small: {}, smallStill: {} }
  for (const pose of poses) {
    out.anim[pose] = snakeSvg({ pose, size: 54, animate: true })
    out.still[pose] = style(snakeSvg({ pose, size: 54, animate: false }))
    out.small[pose] = snakeSvg({ pose, size: 26, animate: true, small: true })
    out.smallStill[pose] = style(snakeSvg({ pose, size: 26, animate: false, small: true }))
  }
  const js = '// Gerado por preview/gerar_cobra.mjs a partir de src/mod/hooks/draw.ts: não edite à mão.\n' +
    `window.COBRA = ${JSON.stringify(out)};\n`
  writeFileSync('preview/cobra.js', js)
  console.log(`preview/cobra.js: ${poses.length} poses (${Math.round(js.length / 1024)} KB); maior SVG ${Math.max(...Object.values(out.anim).map(s => s.length))} caracteres`)
} finally {
  rmSync(tmp, { recursive: true, force: true })
}

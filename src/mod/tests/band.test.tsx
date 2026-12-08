import { expect, test } from 'claude-code/testing'

const MIN = 60_000
const COLD = {
  startedAt: -90 * MIN,
  context: { tokens: 180_000, window: 1_000_000, percent: 18 },
  rateLimits: [{ kind: 'five_hour', percentUsed: 64 }, { kind: 'seven_day', percentUsed: 30 }],
  promptCache: { isWarm: false, expiresAt: -12 * MIN, ttl: '1h' },
}
const CALM = {
  startedAt: 0,
  context: { tokens: 55_000, window: 1_000_000, percent: 5 },
  rateLimits: [{ kind: 'five_hour', percentUsed: 18 }, { kind: 'seven_day', percentUsed: 34 }],
  promptCache: { isWarm: true, expiresAt: 52 * MIN, ttl: '1h' },
}
const band = (surface: 'desktop' | 'terminal' = 'desktop', bodyColumns = 130) => ({
  plugin: 'tem-indicador', component: 'AbovePrompt', surface,
  props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 20, bodyColumns, scroll: { offset: 0, bodyRows: 20 }, view: {} },
}) as const
const start = { cwd: '/', surface: 'desktop', isInteractive: true } as const

type Seen = { toasts: string[]; filled: string[]; copied: string[]; stored: Record<string, unknown>; draft: string }

function stand(on: any, usage: () => unknown, seen: Seen, own: string[] = []) {
  const mock = (name: string, fn: any) => { if (!own.includes(name)) on(name, fn) }
  on('command.register', () => ({ value: { command: 'tem-painel' } }))
  // A faixa é o único lugar: a linha "tem-indicador" abaixo da caixa não volta.
  on('ui.status', () => { throw new Error('a linha de status não deve ser usada') })
  on('ui.toast', (_: any, e: any) => { seen.toasts.push(e.text); return { value: undefined } })
  on('ui.copy', (_: any, e: any) => { seen.copied.push(e.text); return { value: { isCopied: true } } })
  on('prompt.read', () => ({ value: { text: seen.draft, cursor: 0 } }))
  on('prompt.fill', (_: any, e: any) => { seen.filled.push(e.text); return { isFilled: true, text: e.text, cursor: e.text.length } })
  on('store.get', (_: any, e: any) => ({ value: seen.stored[e.key] }))
  on('store.set', (_: any, e: any) => { seen.stored[e.key] = e.value; return { value: undefined } })
  on('clock.every', () => ({ value: { id: 1 } }))
  mock('clock.now', () => ({ value: 0 }))
  mock('env.get', () => ({ value: undefined }))
  mock('vcs.detect', () => ({ vcs: 'git', root: '/', mainRoot: null, revision: 'abc', branch: 'main', defaultBranch: 'main', remote: null }))
  on('session.model', () => ({ value: 'claude-sonnet-5-5' }))
  on('session.usage', () => ({ value: usage() }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.state', (_: any, e: any) => ({ status: e.status }))
  on('session.end', () => ({ sessionId: 's1' }))
  on('command.run', () => ({ text: '' }))
}
const fresh = (): Seen => ({ toasts: [], filled: [], copied: [], stored: {}, draft: '' })
const text = async (ui: any, pattern: RegExp) => (await ui.find({ type: 'Text', text: pattern }))?.text

test('a faixa fica sempre visível: tudo certo, eficiência A e os medidores', async ($, on) => {
  const seen = fresh()
  stand(on, () => CALM, seen)
  await $.session.start(start)
  for (const surface of ['desktop', 'terminal'] as const) {
    const ui = await $.ui.mount(band(surface))
    expect(await text(ui, /^Tudo certo\.$/)).toBe('Tudo certo.')
    expect(await text(ui, /^TEM$/)).toBe('TEM')
    expect(await text(ui, /^100$/)).toBe('100')
    expect(await text(ui, /^22%$/)).toBe('22%')
    expect(await text(ui, /^52 min$/)).toBe('52 min')
    expect(await text(ui, /^conversa$/)).toBe('conversa')
    expect(await ui.find({ type: 'Button', text: /usar/ })).toBe(undefined)
  }
  expect(seen.toasts.length).toBe(0)
})

test('vermelho: número em destaque, um toast por evento e "usar /clear" põe o comando na caixa', async ($, on) => {
  const seen = fresh()
  stand(on, () => COLD, seen)
  await $.session.start(start)
  await $.session.start(start)
  expect(seen.toasts.length).toBe(1)
  const ui = await $.ui.mount(band())
  expect(await text(ui, /^180 mil tokens$/)).toBe('180 mil tokens')
  expect(await text(ui, /^0$/)).toBe('0')
  expect((await ui.find({ type: 'Button', text: /usar/ }))?.text).toBe('usar /clear')
  await ui.press({ key: 'use' })
  expect(seen.filled).toEqual(['/clear'])
  expect(await text(ui, /envie com Enter/)).toBe('✓ Comando na caixa de mensagem: envie com Enter quando quiser.')
})

test('com texto já digitado, não apaga: copia o comando', async ($, on) => {
  const seen = fresh()
  seen.draft = 'minha pergunta'
  stand(on, () => COLD, seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  await ui.press({ key: 'use' })
  expect(seen.filled).toEqual([])
  expect(seen.copied).toEqual(['/clear'])
  expect(await text(ui, /copiado/)).toBe('✓ Comando copiado: cole e envie quando quiser.')
})

test('/tem-painel abre a faixa expandida; ▴ recolhe; –/+ fica salvo', async ($, on) => {
  const seen = fresh()
  stand(on, () => COLD, seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  expect(await text(ui, /^LIMITES$/)).toBe(undefined)
  const r = await $.command.run({ command: 'tem-painel', args: '' } as any)
  expect(r.text?.startsWith('Faixa do TEM expandida')).toBe(true)
  expect(await text(ui, /^LIMITES$/)).toBe('LIMITES')
  expect(await text(ui, /^EFICIÊNCIA/)).toBe('EFICIÊNCIA E')
  expect(await text(ui, /^main$/)).toBe('main')
  expect(await text(ui, /sessão de/)).toBe('sessão de 1h30')
  expect(seen.stored['faixa-tamanho']).toBe(undefined)
  await ui.press({ key: 'expand' })
  expect(await text(ui, /^LIMITES$/)).toBe(undefined)
  await ui.press({ key: 'size' })
  expect(seen.stored['faixa-tamanho']).toBe('min')
  expect(await text(ui, /^TEM$/)).toBe(undefined)
  // Na mínima, o vermelho mantém o botão.
  expect((await ui.find({ type: 'Button', text: /usar/ }))?.text).toBe('usar /clear')
  await ui.press({ key: 'size' })
  expect(seen.stored['faixa-tamanho']).toBe('normal')
  expect(await text(ui, /^TEM$/)).toBe('TEM')
})

test('o tamanho salvo volta na próxima sessão', async ($, on) => {
  const seen = fresh()
  seen.stored['faixa-tamanho'] = 'min'
  stand(on, () => CALM, seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  expect(await text(ui, /^TEM$/)).toBe(undefined)
  expect(await text(ui, /^Tudo certo\.$/)).toBe('Tudo certo.')
})

test('responsiva: rótulos encurtam, depois somem; muito estreita vira a mínima', async ($, on) => {
  const seen = fresh()
  stand(on, () => CALM, seen)
  await $.session.start(start)
  expect(await text(await $.ui.mount(band('desktop', 100)), /^conv\.$/)).toBe('conv.')
  const stack = await $.ui.mount(band('desktop', 70))
  expect(await text(stack, /^conv/)).toBe(undefined)
  expect(await text(stack, /^22%$/)).toBe('22%')
  const tiny = await $.ui.mount(band('desktop', 40))
  expect(await text(tiny, /^TEM$/)).toBe(undefined)
  expect(await text(tiny, /^Tudo certo\.$/)).toBe('Tudo certo.')
  // A largura não muda o tamanho que a pessoa escolheu.
  expect(seen.stored['faixa-tamanho']).toBe(undefined)
})

test('a frase acompanha a atividade do Claude', async ($, on) => {
  const seen = fresh()
  stand(on, () => CALM, seen)
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  await $.tool.call({ tool: 'Read', file_path: '/a.txt' } as any)
  expect(await text(ui, /Lendo/)).toBe('Lendo arquivos…')
  await $.session.state({ status: 'waiting', waitingFor: 'permission prompt' })
  expect(await text(ui, /Esperando/)).toBe('Esperando seu OK')
  await $.session.state({ status: 'busy' })
  expect(await text(ui, /Pensando/)).toBe('Pensando…')
  await $.session.state({ status: 'idle' })
  expect(await text(ui, /^Tudo certo\.$/)).toBe('Tudo certo.')
})

test('depois do /clear com aviso: "Tudo limpo de novo."', async ($, on) => {
  const seen = fresh()
  let usage: any = COLD
  stand(on, () => usage, seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  usage = { startedAt: 0, context: { window: 1_000_000 }, rateLimits: [] }
  await $.session.end({ reason: 'clear' } as any)
  expect(await text(ui, /limpo/)).toBe('✓ Tudo limpo de novo.')
})

test('sem dados (primeira mensagem, sem limites, sem git, sem config): desenha sem erro', async ($, on) => {
  const seen = fresh()
  stand(on, () => ({ startedAt: 0, context: { window: 1_000_000 }, rateLimits: [] }), seen, ['vcs.detect'])
  on('vcs.detect', () => { throw new Error('not a repo') })
  on('fs.read', () => { throw new Error('ENOENT') })
  on('fs.stat', () => { throw new Error('ENOENT') })
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  expect(await text(ui, /^Tudo certo\.$/)).toBe('Tudo certo.')
  expect(await text(ui, /^\?$/)).toBe('?')
  expect(await text(ui, /^—$/)).toBe(undefined)
  await $.command.run({ command: 'tem-painel', args: '' } as any)
  expect(await text(ui, /ainda não salva/)).toBe('nota de continuidade ainda não salva')
  expect(await text(ui, /^main$/)).toBe(undefined)
})

test('com nota gravada, a expandida diz há quanto tempo e o aviso da pausa a cita', async ($, on) => {
  const seen = fresh()
  on('fs.stat', () => ({ value: { kind: 'file', size: 10, mtimeMs: -3 * MIN, isLink: false, version: 1 } }))
  stand(on, () => ({ ...COLD, promptCache: { isWarm: false, expiresAt: -MIN, ttl: '5m' } }), seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  await $.command.run({ command: 'tem-painel', args: '' } as any)
  expect(await text(ui, /salva há/)).toBe('nota de continuidade salva há 3 min')
  expect(await text(ui, /anotado/)).toMatch(/anotado há 3 min/)
})

test('/tem faixa aviso <nome> off silencia só aquele aviso', async ($, on) => {
  const seen = fresh()
  stand(on, () => ({ ...CALM, rateLimits: [{ kind: 'seven_day', percentUsed: 80 }] }), seen, ['env.get'])
  on('env.get', (_: any, e: any) => ({ value: e.name === 'HOME' ? '/home/x' : undefined }))
  on('fs.read', (_: any, e: any) => {
    if (String(e.path).endsWith('config.json')) return { value: JSON.stringify({ faixa: { avisos: { week: false } } }) }
    throw new Error('ENOENT')
  })
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  expect(await text(ui, /da semana/)).toBe(undefined)
  expect(await text(ui, /^Tudo certo\.$/)).toBe('Tudo certo.')
})

test('▴ volta ao tamanho salvo; na largura mínima não há "+" sem efeito', async ($, on) => {
  const seen = fresh()
  seen.stored['faixa-tamanho'] = 'min'
  stand(on, () => CALM, seen)
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  await ui.press({ key: 'expand' })
  expect(await text(ui, /^LIMITES$/)).toBe('LIMITES')
  await ui.press({ key: 'expand' })
  expect(await text(ui, /^TEM$/)).toBe(undefined)
  const tiny = await $.ui.mount(band('desktop', 40))
  expect(await tiny.find({ type: 'Button', text: /^＋$/ })).toBe(undefined)
})


test('a cobra segura a pose por 3 s antes de trocar', async ($, on) => {
  const seen = fresh()
  let now = 10_000
  let redraw: (() => unknown) | undefined
  stand(on, () => CALM, seen, ['clock.now'])
  on('clock.now', () => ({ value: now }))
  on('clock.after', (_: any, e: any, next: any) => next(e))
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await $.session.start(start)
  const ui = await $.ui.mount(band())
  const snake = async () => String(((await ui.find({ type: 'Svg' })) as any)?.props?.source)
  const calm = await snake()
  now += 500
  await $.tool.call({ tool: 'Read', file_path: '/a.txt' } as any)
  expect(await snake()).toBe(calm)
  now += 3000
  await $.session.state({ status: 'busy' })
  await $.tool.call({ tool: 'Edit', file_path: '/a.txt' } as any)
  expect(await snake() === calm).toBe(false)
})

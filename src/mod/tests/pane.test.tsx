import { expect, test } from 'claude-code/testing'

test('o painel (aberto sob demanda) mostra estado, um alerta e o comando para copiar', async ($, on) => {
  on('command.register', () => ({ value: { command: 'tem-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('ui.status', () => ({ value: undefined }))
  on('clock.every', () => ({ value: { id: 1 } }))
  on('clock.now', () => ({ value: 0 }))
  on('session.model', () => ({ value: 'claude-sonnet-5-5' }))
  on('session.usage', () => ({
    value: {
      startedAt: 0,
      context: { tokens: 310_000, window: 1_000_000, percent: 31 },
      rateLimits: [{ kind: 'five_hour', percentUsed: 12 }, { kind: 'seven_day', percentUsed: 2 }],
      promptCache: { isWarm: true, expiresAt: 3_360_000, ttl: '1h' },
    },
  }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))

  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  const ui = await $.ui.mount({
    plugin: 'tem-indicador', component: 'Pane', requestId: 'tem', surface: 'desktop',
    props: { title: 'TEM', isFocused: false, bodyColumns: 40, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
  })
  const text = async (pattern: RegExp) => (await ui.find({ type: 'Text', text: pattern }))?.text
  expect(await text(/Hora de/)).toBe('Hora de resumir a conversa')
  expect(await text(/ficou grande/)).toBe('A conversa ficou grande')
  expect(await text(/Sonnet/)).toBe('Sonnet 5.5')
  expect(await text(/ativa/)).toBe('ativa · expira em 56 min')
  expect(await ui.find({ type: 'Button', text: /Copiar/ })).toBeDefined()
  // Os detalhes técnicos começam recolhidos.
  expect(await text(/tokens/)).toBe(undefined)
})

const COLD = {
  startedAt: 0,
  context: { tokens: 200_000, window: 1_000_000, percent: 20 },
  rateLimits: [{ kind: 'seven_day', percentUsed: 10 }],
  promptCache: { isWarm: false, expiresAt: -60_000, ttl: '1h' },
}
const BAND = {
  plugin: 'tem-indicador', component: 'AbovePrompt', surface: 'desktop',
  props: { hasSurvey: false, isCollapsed: false, isWorking: false, bodyColumns: 100, scroll: { offset: 0, bodyRows: 20 }, view: {} },
} as const

function stand(on: any, usage: () => unknown, seen: { toasts: number; opens: number }, own = false) {
  on('command.register', () => ({ value: { command: 'tem-painel' } }))
  // `own`: o teste responde ui.open e ui.toast ele mesmo.
  if (!own) on('ui.open', () => { seen.opens += 1; return { value: { isPlaced: true } } })
  on('ui.status', () => ({ value: undefined }))
  if (!own) on('ui.toast', () => { seen.toasts += 1; return { value: undefined } })
  on('ui.render', () => ({ type: 'Box', children: [] }))
  on('clock.every', () => ({ value: { id: 1 } }))
  on('clock.now', () => ({ value: 0 }))
  on('session.model', () => ({ value: 'claude-sonnet-5-5' }))
  on('session.usage', () => ({ value: usage() }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
}
const start = { cwd: '/', surface: 'desktop', isInteractive: true } as const

test('vermelho: um toast por evento, faixa com botões, e o painel não abre sozinho', async ($, on) => {
  const seen = { toasts: 0, opens: 0 }
  stand(on, () => COLD, seen)
  await $.session.start(start)
  await $.session.start(start)
  expect(seen.toasts).toBe(1)
  expect(seen.opens).toBe(0)

  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Text', text: /expirou/ }))?.text).toBe('A memória rápida expirou')
  expect(await ui.find({ type: 'Button', text: /Copiar/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /decisões/ })).toBe(undefined)
  expect(await ui.find({ type: 'Text', text: /anotado/ })).toBe(undefined)
  await ui.press({ key: 'more' })
  expect(await ui.find({ type: 'Text', text: /decisões/ })).toBeDefined()
  await ui.press({ key: 'close' })
  expect(await ui.find({ type: 'Text', text: /expirou/ })).toBe(undefined)
})

test('faixa fechada só volta se piorar; sem alerta não há faixa', async ($, on) => {
  const seen = { toasts: 0, opens: 0 }
  let tokens = 80_000
  let week = 80
  stand(on, () => ({ ...COLD, context: { tokens }, rateLimits: [{ kind: 'seven_day', percentUsed: week }], promptCache: undefined }), seen)
  await $.session.start(start)
  const ui = await $.ui.mount(BAND)
  const title = async () => (await ui.find({ type: 'Text', text: /semana|ficou grande/ }))?.text
  expect(await title()).toBe('Você já usou 80% da semana')
  await ui.press({ key: 'close' })
  await $.session.start(start)
  expect(await title()).toBe(undefined)
  tokens = 300_000
  await $.session.start(start)
  expect(await title()).toBe('A conversa ficou grande')
  await ui.press({ key: 'close' })
  tokens = 80_000
  week = 10
  await $.session.start(start)
  expect(await title()).toBe(undefined)
  week = 80
  await $.session.start(start)
  expect(await title()).toBe('Você já usou 80% da semana')
  expect(seen.toasts).toBe(0)
})

test('copiar na faixa: rótulo com o comando e confirmação "Copiado"', async ($, on) => {
  const seen = { toasts: 0, opens: 0 }
  const copied: string[] = []
  stand(on, () => COLD, seen)
  on('ui.copy', (_: any, e: any) => { copied.push(e.text); return { value: { isCopied: true } } })
  await $.session.start(start)
  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Button', text: /Copiar/ }))?.text).toBe('Copiar /clear')
  const before = seen.toasts
  await ui.press({ key: 'copy' })
  expect(copied).toEqual(['/clear'])
  expect(seen.toasts).toBe(before + 1)
})

test('"Abrir painel" e /tem-painel reabrem; se não der, a mensagem diz o que fazer', async ($, on) => {
  const seen = { toasts: 0, opens: 0 }
  const calls: string[] = []
  const toasts: string[] = []
  let isPlaced = true
  on('ui.panes', () => ({ value: [{ id: 'tem', title: 'TEM', isShown: false, isPlaced: true }] }))
  on('ui.close', () => { calls.push('close'); return { value: undefined } })
  on('ui.open', (_: any, e: any) => {
    calls.push(e.focus ? 'open+focus' : 'open')
    return { value: isPlaced ? { isPlaced: true } : { isPlaced: false, reason: 'no surface' } }
  })
  on('ui.toast', (_: any, e: any) => { toasts.push(e.text); return { value: undefined } })
  on('clock.sleep', () => ({ value: undefined }))
  on('command.run', () => ({ text: '' }))
  stand(on, () => COLD, seen, true)
  await $.session.start(start)

  const run = () => $.command.run({ command: 'tem-painel', args: '' } as any)
  expect((await run()).text).toBe('Painel do TEM aberto.')
  expect(calls).toEqual(['close', 'open+focus'])

  const ui = await $.ui.mount(BAND)
  await ui.press({ key: 'more' })
  isPlaced = false
  calls.length = 0
  await ui.press({ key: 'pane' })
  expect(calls).toEqual(['close', 'open+focus', 'open+focus'])
  expect(toasts.at(-1)).toBe('Não consegui abrir o painel; abra pelo /tem-painel.')
  expect((await run()).text?.startsWith('Não consegui abrir o painel (no surface)')).toBe(true)
})

test('com nota gravada, o painel diz há quanto tempo e o cartão da pausa a cita', async ($, on) => {
  const seen = { toasts: 0, opens: 0 }
  on('fs.stat', () => ({ value: { kind: 'file', size: 10, mtimeMs: -3 * 60_000, isLink: false, version: 1 } }))
  stand(on, () => ({ ...COLD, promptCache: { isWarm: false, expiresAt: -60_000, ttl: '5m' } }), seen)
  await $.session.start(start)
  const ui = await $.ui.mount({
    plugin: 'tem-indicador', component: 'Pane', requestId: 'tem', surface: 'desktop',
    props: { title: 'TEM', isFocused: false, bodyColumns: 40, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
  })
  expect((await ui.find({ type: 'Text', text: /Nota de onde/ }))?.text).toBe('Nota de onde você parou salva há 3 min')
  expect((await ui.find({ type: 'Text', text: /anotado/ }))?.text).toMatch(/anotado há 3 min/)
})

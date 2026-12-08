import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import { gradeSvg, ringSvg, snakeSvg, statusSvg, THIN } from './draw'
import {
  activityKey, bandPrefs, cacheMinutes, cacheTone, contextPercent, contextTone, copyLabel, duration, efficiency, friendlyModel, isHeavyTurn,
  layoutFor, limitTone, LIMITS, meterLabel, noteAge, parseRecommendation, phraseOf, pickAlert, poseOf, redEvent, resetText, rounded, severity,
  signals, statusIcon, statusText, toneOf, useLabel, clockTime,
} from './rules'
import type { Alert, Layout, Tone } from './rules'
import type { BandSize, Doing, Facts, Feedback, Prefs, Previous, Snapshot } from '../types'


const EMPTY: Snapshot = { model: '?', modelId: '?', missCauses: [] }
/** Medidor sem número: o app só entrega cache e limites depois de uma resposta nesta sessão do app. */
const NO_DATA = 'sem dados ainda; aparece depois da próxima resposta do Claude.'
const snapshot = atom({ plugin: 'tem-indicador', key: 'snapshot' } as const, EMPTY, { shape: 'snapshot-6' })
const clock = atom({ plugin: 'tem-indicador', key: 'now' } as const, 0, { shape: 'now-1' })
const size = atom({ plugin: 'tem-indicador', key: 'size' } as const, 'normal' as BandSize, { shape: 'size-1' })
const doing = atom({ plugin: 'tem-indicador', key: 'doing' } as const, { status: 'idle' } as Doing, { shape: 'doing-1' })
// Sem retorno = texto vazio (o estado do app não guarda null).
const NO_FEEDBACK: Feedback = { text: '', until: 0 }
const feedback = atom({ plugin: 'tem-indicador', key: 'feedback' } as const, NO_FEEDBACK, { shape: 'feedback-2' })
const previous = atom({ plugin: 'tem-indicador', key: 'previous' } as const, {} as Previous, { shape: 'previous-1' })
const shown = atom({ plugin: 'tem-indicador', key: 'shown' } as const, {} as Previous, { shape: 'shown-1' })
const facts = atom({ plugin: 'tem-indicador', key: 'facts' } as const, { tools: 0 } as Facts, { shape: 'facts-1' })
const prefs = atom({ plugin: 'tem-indicador', key: 'prefs' } as const, { animations: true, size: 'normal', muted: [] } as Prefs, { shape: 'prefs-1' })
const toasted = atom({ plugin: 'tem-indicador', key: 'toasted' } as const, [] as string[], { shape: 'toasted-1' })

/** Chave no store do app: o tamanho escolhido no –/+ vale também nas próximas sessões. */
const SIZE_KEY = 'faixa-tamanho'
const TONE_COLOR: Record<Tone, string> = { ok: 'success', warn: 'warning', orange: '#dd7424', crit: 'error' }
const TINT: Record<Tone, string | undefined> = { ok: undefined, warn: '#e0b10a14', orange: '#e276201a', crit: '#d6463b1c' }

/** Quando a nota automática do projeto foi gravada; undefined se não existe. */
async function noteSavedAt($: any): Promise<number | undefined> {
  let dir = 'docs/tem'
  try {
    dir = JSON.parse(await $.fs.read('.claude/tem.json')).docs_dir || dir
  } catch {
    // Sem ajuste por projeto: pasta padrão.
  }
  try {
    return (await $.fs.stat(`${dir}/STATE-auto.md`)).mtimeMs
  } catch {
    return undefined
  }
}

/** Opções da faixa gravadas por `/tem faixa …` em ~/.claude/tem/config.json. */
async function loadPrefs($: any): Promise<Prefs> {
  try {
    const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))
    if (!home) return bandPrefs({})
    return bandPrefs(JSON.parse(await $.fs.read(`${home}/.claude/tem/config.json`)))
  } catch {
    return bandPrefs({})
  }
}

/** Lê os números do app e redesenha. Não chama o modelo: custo zero de tokens. */
async function refresh($: any) {
  const u = await $.session.usage()
  const now: number = await $.clock.now()
  const modelId: string = await $.session.model()
  const limits: any[] = Array.isArray(u?.rateLimits) ? u.rateLimits : []
  const limit = (kind: string) => limits.find(r => r.kind === kind)
  const cache = u?.promptCache
  const expiresAt: number | undefined = cache?.expiresAt
  const ttlMinutes = cache?.ttl === '5m' ? 5 : 60
  const savedAt = await noteSavedAt($)
  const tokens: number | undefined = u?.context?.tokens

  await update($, snapshot, (old: Snapshot) => ({
    model: friendlyModel(modelId),
    modelId,
    tokens,
    weekPercent: limit('seven_day')?.percentUsed,
    fiveHourPercent: limit('five_hour')?.percentUsed,
    weekResetsAt: limit('seven_day')?.resetsAt,
    fiveHourResetsAt: limit('five_hour')?.resetsAt,
    expiresAt: expiresAt ?? old.expiresAt,
    ttlMinutes: cache === undefined ? old.ttlMinutes : ttlMinutes,
    lastRequestAt: expiresAt === undefined ? old.lastRequestAt : expiresAt - ttlMinutes * 60_000,
    missCauses: cache?.lastMissCauses ?? [],
    turns: old.turns,
    noteSavedAt: savedAt,
    startedAt: typeof u?.startedAt === 'number' ? u.startedAt : old.startedAt,
    // Uma recomendação deixa de valer quando o contexto volta a ficar pequeno.
    recommendation: (tokens ?? 0) >= LIMITS.compactTokens ? old.recommendation : undefined,
  }))
  await update($, clock, () => now)
  const p = await loadPrefs($)
  await update($, prefs, () => p)
  const s = await read($, snapshot)
  const alert = pickAlert(s, now, p.muted)
  const eff = efficiency(severity(alert))
  $.ui.status(statusText(s, now, p.muted))

  // Valores mostrados agora; os anteriores servem de ponto de partida das animações.
  const m = cacheMinutes(s, now)
  const next: Previous = {
    ctx: contextPercent(s), cache: m === undefined ? undefined : (m / (s.ttlMinutes ?? 60)) * 100,
    h5: s.fiveHourPercent, wk: s.weekPercent, grade: eff.letter, tone: eff.tone,
  }
  const before = await read($, shown)
  if (JSON.stringify(before) !== JSON.stringify(next)) {
    await update($, previous, () => before)
    await update($, shown, () => next)
  }

  // Toast só na entrada em vermelho, uma vez por evento.
  const event = redEvent(s, alert)
  if (event !== undefined && !(await read($, toasted)).includes(event)) {
    await update($, toasted, list => [...list, event].slice(-20))
    $.ui.toast(`TEM: ${alert!.title}. ${alert!.short}.`, { timeoutMs: 8000 })
  }
}

/** Fatos da sessão que só mudam de vez em quando (branch do git). */
async function loadFacts($: any) {
  let branch: string | undefined
  try {
    const copy = await $.vcs.detect({ path: '.' })
    branch = typeof copy?.branch === 'string' ? copy.branch : undefined
  } catch {
    // Fora de um repositório (ou sem permissão): sem branch.
  }
  await update($, facts, f => ({ ...f, branch }))
}

/** Mostra um retorno curto na faixa e o apaga sozinho depois de `ms`. */
async function flash($: any, text: string, ms: number, isClean = false) {
  const until = (await $.clock.now()) + ms
  await update($, feedback, () => ({ text, until, isClean }))
  $.clock.after(ms, () => void update($, feedback, f => (f.until === until ? NO_FEEDBACK : f)))
}

/**
 * Põe o comando na caixa de mensagem, para a pessoa conferir e enviar com Enter.
 * O TEM nunca executa nada sozinho. Se a caixa já tem texto ou não aceita, copia.
 */
async function useCommand($: any, command: string, surface: any) {
  let isFilled = false
  try {
    const box = await $.prompt.read()
    if ((box?.text ?? '').trim() === '') isFilled = (await $.prompt.fill({ text: command, mode: 'replace' }))?.isFilled === true
  } catch {
    isFilled = false
  }
  if (isFilled) return flash($, 'Comando na caixa de mensagem: envie com Enter quando quiser.', 3000)
  await copyCommand($, command, surface)
}

async function copyCommand($: any, command: string, surface: any) {
  const result = await $.ui.copy({ text: command, surface })
  if (result?.isCopied) await flash($, 'Comando copiado: cole e envie quando quiser.', 3000)
  else $.ui.toast('Não consegui copiar; abra os detalhes (▾) e selecione o comando.')
}

async function setSize($: any, value: BandSize) {
  await update($, size, () => value)
  // Só "mínima" e "normal" ficam salvas; a expandida é de momento.
  if (value !== 'max') await $.store.set(SIZE_KEY, value)
}

export const register: Register = on => {
  on('tool.call', async ($, e: any, next) => {
    tools.push({ tool: e.tool, command: typeof e.command === 'string' ? e.command : undefined })
    await update($, doing, d => ({ ...d, status: 'busy' as const, tool: String(e.tool) }))
    await update($, facts, f => ({ ...f, tools: f.tools + 1 }))
    return next(e)
  })

  on('session.state', async ($, e: any, next) => {
    await update($, doing, d => ({ status: e.status, tool: e.status === 'busy' ? d.tool : undefined }))
    return next(e)
  })

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'tem-painel', description: 'Abre a faixa do TEM expandida (detalhes)' })
    const p = await loadPrefs($)
    let saved: unknown
    try {
      saved = await $.store.get(SIZE_KEY)
    } catch {
      saved = undefined
    }
    await update($, size, () => (saved === 'min' || saved === 'normal' ? saved : p.size))
    $.clock.every(30_000, () => void refresh($))
    await refresh($)
    await loadFacts($)

    return next(e)
  })

  on('session.attach', async ($, e, next) => {
    const attached = await next(e)
    await refresh($)

    return attached
  })

  // /tem-painel virou atalho: abre a faixa já expandida.
  on('command.run', { command: 'tem-painel' }, async $ => {
    await refresh($)
    await setSize($, 'max')

    return { text: 'Faixa do TEM expandida (acima da caixa de mensagem). Recolha com ▴.' }
  })

  on('session.measure', async ($, e, next) => {
    await refresh($)

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId === undefined) {
      const heavy = isHeavyTurn(tools, e.usage?.output_tokens)
      tools = []
      await update($, snapshot, s => ({ ...s, turns: [...(s.turns ?? []), heavy].slice(-LIMITS.routineTurns) }))
      const found = parseRecommendation(e.answer ?? '')
      if (found !== undefined) await update($, snapshot, s => ({ ...s, recommendation: found }))
      await refresh($)
    }

    return done
  })

  // Depois do /clear não há novo session.start: zera o que era da conversa anterior.
  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') {
      const s = await read($, snapshot)
      const hadAlert = pickAlert(s, await read($, clock), (await read($, prefs)).muted) !== undefined
      await update($, snapshot, () => EMPTY)
      await update($, previous, () => ({}))
      await update($, shown, () => ({}))
      await update($, facts, f => ({ ...f, tools: 0 }))
      if (hadAlert) await flash($, 'Tudo limpo de novo.', 4000, true)
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const s = await read($, snapshot)
    const now = await read($, clock)
    const pr = await read($, prefs)
    const chosen = await read($, size)
    const d = await read($, doing)
    const fb = await read($, feedback)
    const prev = await read($, previous)
    const fact = await read($, facts)
    const alert = pickAlert(s, now, pr.muted)
    const tone = toneOf(alert)
    const act = activityKey(d.status, d.tool)
    const eff = efficiency(severity(alert))
    const layout: Layout = layoutFor(e.props.bodyColumns)
    const view: BandSize = chosen === 'max' ? 'max' : layout === 'min' ? 'min' : chosen
    const ui = $.ui.resolve(e)
    const { Box, Text, Button } = ui
    const Svg = e.surface === 'terminal' ? undefined : (ui as any).Svg
    const anim = pr.animations
    const isClean = fb.text !== '' && fb.isClean === true
    // (não chame um parâmetro de `h`: é a fábrica do JSX)
    const pic = (source: string, pw: number, ph: number, alt: string, isInteractive = false) =>
      Svg === undefined ? undefined : <Svg source={source} alt={alt} width={pw} height={ph} isInteractive={isInteractive || undefined} />

    const command = alert?.command
    const phrase = phraseOf(alert, act, s, now)
    const icon = statusIcon(alert, act)
    const snake = (px: number, small = false) =>
      pic(snakeSvg({ pose: poseOf(tone, act, isClean), size: px, animate: anim, small }), px, px, `Cobra Fumando (${act === 'idle' ? 'sentinela' : act})`, true)
    const statusMark = Svg === undefined
      ? <Text color={TONE_COLOR[tone]}>●</Text>
      : pic(statusSvg(icon, tone, anim), 16, 16, icon === 'spin' ? 'trabalhando' : icon === 'ask' ? 'esperando seu OK' : 'estado')
    const action = (key: string) => command === undefined ? undefined : (
      <Button key={key} label={useLabel(command)} variant="primary" onPress={(press: any) => void useCommand($, command, press.surface)} />
    )
    const sizeButtons = (
      <Box flexDirection="row" gap="xs" alignItems="center">
        <Button key="expand" plain dimColor label={view === 'max' ? '▴' : '▾'} onPress={() => void setSize($, view === 'max' ? 'normal' : 'max')} />
        <Button key="size" plain dimColor label={view === 'min' ? '+' : '−'} onPress={() => void setSize($, view === 'min' ? 'normal' : 'min')} />
      </Box>
    )
    const phraseText = (lines?: number) => (
      <Text key="phrase" weight={alert === undefined ? 'medium' : 'semibold'} color={alert === undefined ? (act === 'idle' ? 'subtle' : 'text') : TONE_COLOR[tone]} maxLines={lines} wrap={lines === 1 ? 'truncate-end' : 'wrap'}>
        {phrase.lead}
        {phrase.em !== undefined && <Text weight="bold" color={TONE_COLOR[tone === 'ok' ? 'crit' : tone]}>{phrase.em}</Text>}
        {phrase.tail ?? ''}
      </Text>
    )
    const feedbackText = fb.text !== '' && now <= fb.until + 60_000
      ? <Text key="fb" color="success" weight="medium">{`✓ ${fb.text}`}</Text>
      : undefined

    // ---------- faixa mínima: uma linha, mas a cor do alerta fica
    if (view === 'min') {
      return (
        <Box key="band" flexDirection="row" alignItems="center" gap="sm" paddingX="sm" borderStyle="round" borderColor={tone === 'ok' ? 'promptBorder' : TONE_COLOR[tone]} backgroundColor={TINT[tone]}>
          {snake(26, true)}
          <Box flexGrow={1} flexShrink={1} minWidth={0}>{feedbackText ?? phraseText(1)}</Box>
          {tone === 'crit' && action('use-min')}
          {sizeButtons}
        </Box>
      )
    }

    // ---------- andar 2: medidores
    const labelMode: Layout = layout === 'full' || layout === 'compact' ? layout : 'stack'
    const ctxP = contextPercent(s)
    const cacheM = cacheMinutes(s, now)
    const ttl = s.ttlMinutes ?? 60
    const numColor = (t: Tone, hot = false) => (t !== 'ok' || hot ? TONE_COLOR[t === 'ok' ? tone : t] : 'text')
    const hot = (k: string) =>
      (alert?.id === 'cold' && (k === 'cache' || k === 'ctx')) || ((alert?.id === 'compact' || alert?.id === 'topic') && k === 'ctx') ||
      (alert?.id === 'week' && k === 'wk') || (alert?.id === 'opus' && k === 'model')
    const meter = (k: 'ctx' | 'cache' | 'h5' | 'wk', pct: number | undefined, value: string, t: Tone) => {
      const label = meterLabel(k, labelMode)
      return (
        <Box key={`m-${k}`} flexDirection="row" alignItems="center" gap="xs" paddingX="xs" hover={{ scope: `m-${k}`, backgroundColor: '#8a877f24' }}>
          {pct === undefined ? undefined : pic(ringSvg(pct, t, anim, prev[k]), 14, 14, '')}
          <Text weight="bold" tabular color={value === '?' ? 'subtle' : numColor(t, hot(k))} dimColor={value === '?' || undefined}>{value}</Text>
          {label !== '' && <Text color="subtle">{label}</Text>}
        </Box>
      )
    }
    const detailOf: Record<string, string> = {
      eff: `Eficiência ${eff.letter} (${eff.score}): o quanto a conversa está gastando bem a cota, não a qualidade das respostas.`,
      ctx: `Conversa: ${rounded(s.tokens)} de ${rounded(LIMITS.compactTokens)} (o ideal do TEM).`,
      cache: cacheM === undefined ? `Memória rápida (cache): ${NO_DATA}`
        : cacheM > 0 ? `Memória rápida: esfria às ${clockTime(s.expiresAt!)}, ${ttl === 5 ? '5 min' : '1h'} de duração; cada resposta renova.`
          : `Memória rápida: expirou às ${clockTime(s.expiresAt!)}; a próxima mensagem relê tudo a preço cheio.`,
      h5: s.fiveHourPercent === undefined ? `Últimas 5 horas: ${NO_DATA}` : `Últimas 5 horas: ${Math.round(s.fiveHourPercent)}% usado${resetText(s.fiveHourResetsAt, now) ? ` · renova ${resetText(s.fiveHourResetsAt, now)}` : ''}.`,
      wk: s.weekPercent === undefined ? `Semana: ${NO_DATA}` : `Semana: ${Math.round(s.weekPercent)}% usado${resetText(s.weekResetsAt, now) ? ` · renova ${resetText(s.weekResetsAt, now)}` : ''}.`,
      model: `Modelo atual: ${s.model}.`,
    }
    const chip = (key: string) => (
      <Box key={key} flexDirection="row" alignItems="center" flexShrink={0} paddingX="xs" backgroundColor="#8a877f22" hover={{ scope: 'm-model' }}>
        <Text weight={hot('model') ? 'semibold' : undefined} color={hot('model') ? TONE_COLOR[tone] : 'subtle'} wrap="truncate-end" maxLines={1}>{layout === 'full' ? s.model : s.model.split(' ')[0]}</Text>
      </Box>
    )
    const chipUp = layout === 'stack' || layout === 'narrow'
    const meters = (
      <Box key="meters" flexDirection="row" alignItems="center" flexWrap="wrap" columnGap={layout === 'full' ? 3 : 2} rowGap="xs" minWidth={0}>
        <Box key="m-eff" flexDirection="row" alignItems="center" gap="xs" paddingX="xs" hover={{ scope: 'm-eff', backgroundColor: '#8a877f24' }}>
          {Svg === undefined ? <Text weight="bold" color={TONE_COLOR[eff.tone]}>[{eff.letter}]</Text> : pic(gradeSvg(eff.letter, eff.tone, anim, prev.tone as Tone | undefined), 18, 18, `eficiência ${eff.letter}`)}
          <Text weight="bold" tabular>{eff.score}</Text>
          {meterLabel('eff', labelMode) !== '' && <Text color="subtle">{meterLabel('eff', labelMode)}</Text>}
        </Box>
        {meter('ctx', ctxP === undefined ? undefined : Math.min(100, ctxP), ctxP === undefined ? '?' : `${ctxP}%`, contextTone(ctxP))}
        {meter('cache', cacheM === undefined ? undefined : (cacheM / ttl) * 100, cacheM === undefined ? '?' : cacheM <= 0 ? 'expirou' : duration(cacheM), cacheTone(cacheM))}
        {meter('h5', s.fiveHourPercent, s.fiveHourPercent === undefined ? '?' : `${Math.round(s.fiveHourPercent)}%`, limitTone(s.fiveHourPercent))}
        {meter('wk', s.weekPercent, s.weekPercent === undefined ? '?' : `${Math.round(s.weekPercent)}%`, limitTone(s.weekPercent))}
        {!chipUp && chip('chip')}
      </Box>
    )
    // Ao passar o mouse num medidor, a linha abaixo diz o que ele é e quando renova.
    const reveal = (
      <Box key="reveal" flexDirection="column">
        {Object.entries(detailOf).map(([k, text]) => (
          <Box key={`d-${k}`} display="none" hover={{ scope: `m-${k}`, display: 'flex' }}>
            <Text size="caption" color="subtle">{text}</Text>
          </Box>
        ))}
      </Box>
    )

    // ---------- andar 1
    const narrow = layout === 'narrow'
    const row1 = (
      <Box key="row1" flexDirection="row" alignItems="center" gap="sm" minWidth={0}>
        <Box flexShrink={0} flexDirection="row" alignItems="center" gap="sm">{statusMark}<Text weight="semibold">TEM</Text></Box>
        <Box flexGrow={1} flexShrink={1} minWidth={0}>{feedbackText ?? phraseText(narrow ? 2 : 1)}</Box>
        {!narrow && feedbackText === undefined && <Box flexShrink={0}>{action('use')}</Box>}
        {chipUp && chip('chip-top')}
      </Box>
    )

    const main = (
      <Box key="main" flexDirection="row" alignItems="center" gap="md" paddingX="md" paddingY="sm">
        <Box flexShrink={0}>{snake(narrow ? 40 : 54)}</Box>
        <Box flexDirection="column" gap="xs" flexGrow={1} flexShrink={1} minWidth={0}>
          {row1}
          {narrow && feedbackText === undefined && command !== undefined && <Box flexDirection="row">{action('use')}</Box>}
          {meters}
          {reveal}
        </Box>
        <Box alignSelf="center" flexShrink={0}>{sizeButtons}</Box>
      </Box>
    )

    return (
      <Box key="band" flexDirection="column" borderStyle="round" borderColor={tone === 'ok' ? 'promptBorder' : TONE_COLOR[tone]} backgroundColor={TINT[tone]}>
        {main}
        {view === 'max' && details(ui, $, s, now, alert, eff, fact, Svg)}
      </Box>
    )
  })
}

// Ferramentas usadas desde a última resposta (recomeça numa recarga, sem prejuízo).
let tools: { tool: string; command?: string }[] = []

/** A faixa expandida: só explicações. Os números já estão no andar 2. */
function details(ui: any, $: any, s: Snapshot, now: number, alert: Alert | undefined, eff: ReturnType<typeof efficiency>, fact: Facts, Svg: any) {
  const { Box, Text, Button } = ui
  const command = alert?.command
  const MARK = { ok: ['✓', 'success'], warn: ['!', 'warning'], bad: ['✕', 'error'] } as const
  const heading = (t: string) => <Text size="caption" color="subtle" weight="semibold">{t.toUpperCase()}</Text>
  const thin = (svg: string, text: string, key: string) => (
    <Box key={key} flexDirection="row" alignItems="center" gap="xs">
      {Svg !== undefined && <Svg source={svg} alt="" width={14} height={14} />}
      <Text size="footnote" color="subtle">{text}</Text>
    </Box>
  )
  const age = noteAge(s, now)
  const m = cacheMinutes(s, now)
  const turns = (s.turns ?? []).slice(-4).reverse()

  return (
    <Box key="more" flexDirection="column" gap="sm" paddingX="md" paddingBottom="sm">
      <Box flexDirection="column" gap="xs">
        <Text weight="semibold">{alert?.headline ?? 'Tudo certo'}</Text>
        <Text color="subtle">{alert?.why ?? 'Nada para fazer agora. Pode continuar.'}</Text>
        {command !== undefined && (
          <Box flexDirection="row" alignItems="center" gap="sm" flexWrap="wrap">
            <Text mono color="claude">{command}</Text>
            <Button key="use-card" label={useLabel(command)} variant="primary" onPress={(p: any) => void useCommand($, command, p.surface)} />
            <Button key="copy-card" plain dimColor label={copyLabel(command)} onPress={(p: any) => void copyCommand($, command, p.surface)} />
          </Box>
        )}
        {alert?.note !== undefined && <Text size="footnote" color="subtle">{alert.note}</Text>}
      </Box>

      <Box flexDirection="column">
        {heading('Quando cada limite renova')}
        <Text size="footnote">Memória rápida: {m === undefined ? 'sem dados ainda' : m > 0 ? `expira às ${clockTime(s.expiresAt!)} se ninguém escrever; cada resposta renova` : `expirou às ${clockTime(s.expiresAt!)}; a próxima mensagem cria de novo, a preço cheio`}</Text>
        <Text size="footnote">Últimas 5 horas: {s.fiveHourPercent === undefined ? 'sem dados ainda' : `${Math.round(s.fiveHourPercent)}% usado${resetText(s.fiveHourResetsAt, now) ? ` · renova ${resetText(s.fiveHourResetsAt, now)}` : ''}`}</Text>
        <Text size="footnote">Semana: {s.weekPercent === undefined ? 'sem dados ainda' : `${Math.round(s.weekPercent)}% usado${resetText(s.weekResetsAt, now) ? ` · renova ${resetText(s.weekResetsAt, now)}` : ''}`}</Text>
        <Text size="footnote">Conversa: {rounded(s.tokens)} de {rounded(LIMITS.compactTokens)} (o ideal do TEM) · {s.model}</Text>
      </Box>

      <Box flexDirection="column">
        {heading(`Por que a eficiência está ${eff.letter}`)}
        {signals(s, now).map((sg, i) => (
          <Box key={`sg-${i}`} flexDirection="row" gap="xs">
            <Text weight="bold" color={MARK[sg.mark][1]}>{MARK[sg.mark][0]}</Text>
            <Text size="footnote">{sg.text}{sg.detail ? ` · ${sg.detail}` : ''}</Text>
          </Box>
        ))}
        <Text size="caption" color="subtle">A eficiência não avalia as respostas do Claude: mostra o quanto esta conversa está gastando bem a sua cota.</Text>
      </Box>

      {turns.length > 0 && (
        <Box flexDirection="column">
          {heading('Últimas respostas')}
          <Text size="footnote" color="subtle">{turns.map(h => (h ? 'pesada' : 'leve')).join(' · ')} (da mais recente)</Text>
        </Box>
      )}

      <Box flexDirection="row" flexWrap="wrap" columnGap={3} rowGap="xs">
        {fact.branch !== undefined && thin(THIN.branch, fact.branch, 'f-branch')}
        {s.startedAt !== undefined && thin(THIN.time, `sessão de ${duration(Math.max(0, Math.floor((now - s.startedAt) / 60_000)))}`, 'f-time')}
        {thin(THIN.tools, `${fact.tools} ${fact.tools === 1 ? 'ferramenta usada' : 'ferramentas usadas'}`, 'f-tools')}
        {thin(THIN.note, age === undefined ? 'nota de continuidade ainda não salva' : `nota de continuidade salva ${age}`, 'f-note')}
      </Box>
    </Box>
  )
}

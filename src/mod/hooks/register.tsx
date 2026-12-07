import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import {
  barColor, copyLabel, friendlyModel, isHeavyTurn, LIMITS, memoryText, noteAge, parseRecommendation, pickAlert, redEvent, rounded, severity,
  statusText,
} from './rules'
import type { Alert, Level } from './rules'
import type { Snapshot } from '../types'

const PANE = 'tem'
const EMPTY: Snapshot = { model: '?', modelId: '?', missCauses: [] }
const snapshot = atom({ plugin: 'tem-indicador', key: 'snapshot' } as const, EMPTY, { shape: 'snapshot-5' })
const clock = atom({ plugin: 'tem-indicador', key: 'now' } as const, 0, { shape: 'now-1' })
const details = atom({ plugin: 'tem-indicador', key: 'details' } as const, false, { shape: 'details-1' })
// Faixa: gravidade com que foi fechada (0 = não fechada) e se o cartão está aberto.
const dismissed = atom({ plugin: 'tem-indicador', key: 'dismissed' } as const, 0, { shape: 'dismissed-1' })
const expanded = atom({ plugin: 'tem-indicador', key: 'expanded' } as const, false, { shape: 'expanded-1' })
const toasted = atom({ plugin: 'tem-indicador', key: 'toasted' } as const, [] as string[], { shape: 'toasted-1' })

const COLOR: Record<Level, 'success' | 'warning' | 'error'> = { ok: 'success', attention: 'warning', action: 'error' }

// Ícones de traço, num cinza que serve ao tema claro e ao escuro.
const icon = (path: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="#8a8a8a" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">${path}</svg>`
const ICONS = {
  model: icon('<path d="M8 2l5 3v6l-5 3-5-3V5z"/><path d="M3 5l5 3 5-3M8 8v6"/>'),
  chat: icon('<path d="M2.5 3.5h11v7h-6l-3 2.5v-2.500h-2z"/>'),
  memory: icon('<path d="M9 1.500L3.500 9H8l-1 5.500L12.500 7H8z"/>'),
  plan: icon('<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3l2 1.500"/>'),
}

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

/** Lê os números do app e redesenha. Não chama o modelo: custo zero de tokens. */
async function refresh($: any) {
  const u = await $.session.usage()
  const now: number = await $.clock.now()
  const modelId: string = await $.session.model()
  const model = friendlyModel(modelId)
  const percent = (kind: string): number | undefined => u.rateLimits.find((r: any) => r.kind === kind)?.percentUsed
  const cache = u.promptCache
  const expiresAt: number | undefined = cache?.expiresAt
  const ttlMs = cache?.ttl === '5m' ? 5 * 60_000 : 60 * 60_000
  const savedAt = await noteSavedAt($)

  await update($, snapshot, (old: Snapshot) => ({
    model,
    modelId,
    tokens: u.context?.tokens,
    weekPercent: percent('seven_day'),
    fiveHourPercent: percent('five_hour'),
    expiresAt: expiresAt ?? old.expiresAt,
    lastRequestAt: expiresAt === undefined ? old.lastRequestAt : expiresAt - ttlMs,
    missCauses: cache?.lastMissCauses ?? [],
    turns: old.turns,
    noteSavedAt: savedAt,
    // Uma recomendação deixa de valer quando o contexto volta a ficar pequeno.
    recommendation: (u.context?.tokens ?? 0) >= LIMITS.compactTokens ? old.recommendation : undefined,
  }))
  await update($, clock, () => now)
  const s = await read($, snapshot)
  const alert = pickAlert(s, now)
  $.ui.status(statusText(s, now))

  // Voltou ao normal: um próximo alerta aparece de novo.
  if (alert === undefined) {
    await update($, dismissed, () => 0)
    await update($, expanded, () => false)
  }
  // Toast só na entrada em vermelho, uma vez por evento.
  const event = redEvent(s, alert)
  if (event !== undefined && !(await read($, toasted)).includes(event)) {
    await update($, toasted, list => [...list, event].slice(-20))
    $.ui.toast(`TEM: ${alert!.title}. ${alert!.short}.`, { timeoutMs: 8000 })
  }
}

/** Copia e confirma; se o app não aceitar, diz isso em vez de "Copiado". */
async function copy($: any, text: string, surface: any) {
  const result = await $.ui.copy({ text, surface })
  $.ui.toast(result.isCopied ? 'Copiado' : 'Não consegui copiar; selecione o comando em "ver mais".')
}

/**
 * Abre o painel porque a pessoa pediu. Devolve o motivo se não der.
 * Um painel já aberto e escondido só muda de título no ui.open: por isso fecha antes.
 */
async function openPane($: any): Promise<string | undefined> {
  try {
    if ((await $.ui.panes()).some((pane: any) => pane.id === PANE)) await $.ui.close({ id: PANE })
    let opened = await $.ui.open({ id: PANE, title: 'TEM', focus: true })
    if (!opened.isPlaced) {
      // A tela pode ainda não estar ligada: espera um pouco e tenta uma vez mais.
      await $.clock.sleep(800)
      opened = await $.ui.open({ id: PANE, title: 'TEM', focus: true })
    }
    return opened.isPlaced ? undefined : String(opened.reason ?? 'nenhuma tela ligada')
  } catch (error: any) {
    return String(error?.message ?? error)
  }
}

/** O cartão do alerta: o mesmo no painel e na faixa aberta. */
function card($: any, ui: any, alert: Alert) {
  const { Box, Text, Button } = ui
  const color = COLOR[alert.level]
  const command = alert.command

  return (
    <Box flexDirection="column" gap={1} padding={1} borderStyle="round" borderColor={color}>
      <Text weight="semibold">{alert.title}</Text>
      <Text>{alert.why}</Text>
      {command !== undefined && (
        <Box flexDirection="column" gap={1}>
          <Text mono color="claude">{command}</Text>
          {alert.note !== undefined && <Text size="footnote" color="subtle">{alert.note}</Text>}
          <Box flexDirection="row">
            <Button
              key="copy-card"
              label="Copiar comando"
              variant="primary"
              onPress={(press: any) => void copy($, command, press.surface)}
            />
          </Box>
        </Box>
      )}
    </Box>
  )
}

export const register: Register = on => {
  // Ferramentas usadas desde a última resposta (recomeça numa recarga, sem prejuízo).
  let tools: { tool: string; command?: string }[] = []

  on('tool.call', ($, e: any, next) => {
    tools.push({ tool: e.tool, command: typeof e.command === 'string' ? e.command : undefined })
    return next(e)
  })

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'tem-painel', description: 'Abre o painel do TEM' })
    $.clock.every(30_000, () => void refresh($))
    await refresh($)

    return next(e)
  })

  on('session.attach', async ($, e, next) => {
    const attached = await next(e)
    await refresh($)

    return attached
  })

  on('command.run', { command: 'tem-painel' }, async $ => {
    await refresh($)
    const problem = await openPane($)

    return {
      text: problem === undefined
        ? 'Painel do TEM aberto.'
        : `Não consegui abrir o painel (${problem}). O resumo continua na linha de status; tente de novo em alguns segundos.`,
    }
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
      const found = parseRecommendation(e.answer)
      if (found !== undefined) await update($, snapshot, s => ({ ...s, recommendation: found }))
      await refresh($)
    }

    return done
  })

  // Depois do /clear não há novo session.start: zera o que era da conversa anterior.
  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') {
      await update($, snapshot, () => EMPTY)
      await update($, dismissed, () => 0)
      await update($, expanded, () => false)
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const s = await read($, snapshot)
    const alert = pickAlert(s, await read($, clock))
    const closedAt = await read($, dismissed)
    const isOpen = await read($, expanded)
    if (e.props.hasSurvey || alert === undefined || severity(alert) <= closedAt) return next(e)

    const ui = $.ui.resolve(e)
    const { Box, Text, Button } = ui
    const command = alert.command

    return (
      <Box key="band" flexDirection="column" gap={1}>
        <Box flexDirection="row" alignItems="center" flexWrap="wrap" gap={1}>
          <Text color={COLOR[alert.level]}>●</Text>
          <Text weight="semibold">{isOpen ? alert.headline : alert.title}</Text>
          {!isOpen && <Text color="subtle">{alert.short}</Text>}
          {!isOpen && command !== undefined && (
            <Box key="copy-box" flexDirection="column">
              <Box flexDirection="row">
                <Button
                  key="copy"
                  label={copyLabel(command)}
                  variant="primary"
                  onPress={press => void copy($, command, press.surface)}
                />
              </Box>
              {copyLabel(command).endsWith('…') && (
                <Box display="none" hover={{ display: 'flex' }}>
                  <Text size="caption" color="subtle">{command}</Text>
                </Box>
              )}
            </Box>
          )}
          <Button key="more" label={isOpen ? 'ver menos' : 'ver mais'} onPress={() => void update($, expanded, v => !v)} />
          <Button
            key="close"
            plain
            dimColor
            label="fechar"
            onPress={() => void update($, dismissed, () => severity(alert))}
          />
        </Box>
        {isOpen && card($, ui, alert)}
        {isOpen && (
          <Box flexDirection="row">
            <Button key="pane" plain dimColor label="Abrir painel" onPress={async () => {
              if ((await openPane($)) !== undefined) $.ui.toast('Não consegui abrir o painel; abra pelo /tem-painel.')
            }} />
          </Box>
        )}
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Progress } = $.ui.resolve(e)
    const Svg = e.surface === 'terminal' ? undefined : $.ui.resolve(e).Svg
    const s = await read($, snapshot)
    const now = await read($, clock)
    const isOpen = await read($, details)
    const alert = pickAlert(s, now)
    const level: Level = alert?.level ?? 'ok'

    const label = (path: string, text: string) => (
      <Box flexDirection="row" alignItems="center" gap={1}>
        {Svg !== undefined && <Svg source={path} alt="" width={14} height={14} />}
        <Text size="footnote" color="subtle">{text}</Text>
      </Box>
    )
    const meter = (name: string, percent: number | undefined, valueText: string) =>
      percent === undefined ? (
        <Text size="footnote" color="subtle">{name}: sem dados ainda</Text>
      ) : (
        <Progress
          label={name}
          value={Math.min(1, percent / 100)}
          valueText={valueText}
          color={barColor(percent)}
        />
      )
    const size = s.tokens === undefined ? undefined : (s.tokens / LIMITS.compactTokens) * 100

    return (
      <Box key="root" flexDirection="column" gap={1} padding={1}>
        <Box flexDirection="row" alignItems="center" gap={1}>
          <Text size="title" color={COLOR[level]}>●</Text>
          <Text size="title" weight="semibold">{alert?.headline ?? 'Tudo certo'}</Text>
        </Box>

        {alert === undefined ? (
          <Text color="subtle">Nada para fazer agora. Pode continuar.</Text>
        ) : (
          card($, $.ui.resolve(e), alert)
        )}

        <Box flexDirection="column">
          {label(ICONS.model, 'Modelo')}
          <Text weight="medium">{s.model}</Text>
        </Box>

        <Box flexDirection="column">
          {label(ICONS.chat, 'Tamanho da conversa')}
          {size === undefined ? (
            <Text weight="medium">{rounded(s.tokens)}</Text>
          ) : (
            meter(rounded(s.tokens), size, size < 100 ? `de ${rounded(LIMITS.compactTokens)}` : 'passou do ideal')
          )}
        </Box>

        <Box key="memory" flexDirection="column">
          {label(ICONS.memory, 'Memória rápida ⓘ')}
          <Text weight="medium">{memoryText(s, now)}</Text>
          <Box display="none" hover={{ display: 'flex' }}>
            <Text size="caption" color="subtle">
              Enquanto está ativa, reler a conversa custa bem menos.
            </Text>
          </Box>
        </Box>

        <Box flexDirection="column">
          {label(ICONS.plan, 'Uso do plano')}
          <Box flexDirection="column" gap={1}>
            {meter('Últimas 5 horas', s.fiveHourPercent, `${Math.round(s.fiveHourPercent ?? 0)}%`)}
            {meter('Semana', s.weekPercent, `${Math.round(s.weekPercent ?? 0)}%`)}
          </Box>
        </Box>

        {noteAge(s, now) !== undefined && (
          <Text size="footnote" color="subtle">Nota de onde você parou salva {noteAge(s, now)}</Text>
        )}

        <Box flexDirection="column">
          <Box flexDirection="row">
            <Button
              key="details"
              plain
              dimColor
              label={isOpen ? '▾ Ocultar detalhes' : '▸ Ver detalhes'}
              onPress={() => void update($, details, open => !open)}
            />
          </Box>
          {isOpen && (
            <Box flexDirection="column">
              <Text size="caption" color="subtle">Modelo (id): {s.modelId}</Text>
              <Text size="caption" color="subtle">Contexto: {s.tokens === undefined ? 'sem dados' : `${s.tokens} tokens`}</Text>
              <Text size="caption" color="subtle">Limite de aviso: {LIMITS.compactTokens} tokens</Text>
              <Text size="caption" color="subtle">Cache: {s.missCauses.join(', ') || 'sem quebra registrada'}</Text>
            </Box>
          )}
        </Box>
      </Box>
    )
  })
}

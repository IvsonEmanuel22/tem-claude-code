// Regras do indicador (plano v4, seção 4). Funções puras: sem `$`, sem relógio.
import type { Snapshot } from '../types'

export const LIMITS = {
  idleMinutes: 55,
  coldTokens: 150_000,
  compactTokens: 250_000,
  weekPercent: 75,
  weekCriticalPercent: 90,
  /** Abaixo disto, trocar de modelo no meio sai barato. */
  switchTokens: 50_000,
  /** Quantas respostas seguidas sem trabalho pesado indicam rotina. */
  routineTurns: 6,
}

export type BarColor = 'success' | 'warning' | 'error'

/** Cor de uma barra pelo quanto do limite já foi usado (0 a 100). */
export const barColor = (percent: number): BarColor => (percent > 90 ? 'error' : percent >= 60 ? 'warning' : 'success')

export const GENERIC_COMPACT = '/compact manter: objetivo atual, decisões, erros abertos e próximos passos'

export type Activity = 'unknown' | 'routine' | 'heavy'

/** Pistas de trabalho pesado numa resposta, sem gastar tokens. */
export function isHeavyTurn(tools: ReadonlyArray<{ tool: string; command?: string }>, outputTokens = 0): boolean {
  const writes = /sed -i|git commit|write_(text|bytes)|<<\s*['"]?EOF|\btee\b/
  return (
    tools.length >= 15 ||
    outputTokens >= 8_000 ||
    tools.some(t => ['Edit', 'Write', 'MultiEdit', 'NotebookEdit'].includes(t.tool) || writes.test(t.command ?? ''))
  )
}

export function activity(turns: readonly boolean[] = []): Activity {
  const recent = turns.slice(-LIMITS.routineTurns)
  if (recent.some(Boolean)) return 'heavy'
  return recent.length < LIMITS.routineTurns ? 'unknown' : 'routine'
}

/** No Opus: o que sugerir, e quando trocar. Com trabalho pesado recente, nada. */
function modelAlert(s: Snapshot): Alert | undefined {
  const work = activity(s.turns)
  if (!s.model.startsWith('Opus') || work === 'heavy') return undefined
  const isSmall = (s.tokens ?? 0) < LIMITS.switchTokens
  const reason =
    work === 'routine'
      ? 'Esta conversa é de coordenação e mensagens: o Sonnet basta.'
      : 'Se for tarefa simples, o Sonnet gasta menos do seu limite.'
  return {
    id: 'opus',
    level: 'attention',
    headline: work === 'routine' ? 'O Sonnet basta aqui' : 'Modelo mais caro em uso',
    title: work === 'routine' ? 'O Sonnet basta aqui' : 'Você está no Opus',
    short:
      work === 'routine'
        ? isSmall ? 'só mensagens e leituras: troque agora' : 'só mensagens: Sonnet na próxima conversa'
        : isSmall ? 'se for simples, troque agora' : 'na próxima conversa, use o Sonnet',
    why: isSmall
      ? `${reason} A conversa ainda é pequena, então trocar agora é barato.`
      : `${reason} Como a conversa já cresceu, abra uma nova no Sonnet: ela já lê sozinha a nota de continuidade, quando houver. Trocar no meio relê tudo sem a memória rápida.`,
    command: '/model sonnet',
    note: isSmall ? 'pode usar agora' : 'use ao abrir a próxima conversa',
  }
}

export type Level = 'ok' | 'attention' | 'action'

export type Alert = {
  id: string
  level: Exclude<Level, 'ok'>
  headline: string
  title: string
  why: string
  /** O porquê em poucas palavras, para a faixa acima da caixa de mensagem. */
  short: string
  command?: string
  note?: string
}

export const DOT: Record<Level, string> = { ok: '🟢', attention: '🟡', action: '🔴' }

export function friendlyModel(id: string): string {
  const m = /(opus|sonnet|haiku|fable)-(\d+)(?:-(\d{1,2}))?(?!\d)/i.exec(id)
  if (!m) return id
  const name = m[1]![0]!.toUpperCase() + m[1]!.slice(1).toLowerCase()
  return `${name} ${m[2]}${m[3] === undefined ? '' : `.${m[3]}`}`
}

export function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  const rest = minutes % 60
  return `${Math.floor(minutes / 60)}h${rest === 0 ? '' : String(rest).padStart(2, '0')}`
}

/** 126_400 -> "126 mil"; 1_240_000 -> "1,2 milhão". */
export function rounded(tokens: number | undefined): string {
  if (tokens === undefined) return 'sem dados ainda'
  if (tokens < 1000) return 'menos de 1 mil'
  if (tokens < 999_500) return `${Math.round(tokens / 1000)} mil`
  const millions = Math.round(tokens / 100_000) / 10
  return `${String(millions).replace('.', ',')} ${millions < 2 ? 'milhão' : 'milhões'}`
}

const idleMinutes = (s: Snapshot, now: number): number | undefined =>
  s.lastRequestAt === undefined ? undefined : Math.max(0, Math.floor((now - s.lastRequestAt) / 60_000))

export function memoryText(s: Snapshot, now: number): string {
  if (s.expiresAt === undefined) return 'sem dados ainda'
  if (s.expiresAt > now) return `ativa · expira em ${duration(Math.ceil((s.expiresAt - now) / 60_000))}`
  return `expirada há ${duration(Math.floor((now - s.expiresAt) / 60_000))}`
}

/** "há 3 min", ou undefined quando não há nota. */
export const noteAge = (s: Snapshot, now: number): string | undefined =>
  s.noteSavedAt === undefined ? undefined : `há ${duration(Math.max(0, Math.floor((now - s.noteSavedAt) / 60_000)))}`

/** Folga entre a última resposta e a nota (o Stop grava no máximo a cada 3 min). */
const NOTE_SLACK_MS = 10 * 60_000

/** A frase da pausa: só cita a nota quando ela é desta parte da conversa. */
function coldWhy(s: Snapshot, now: number): string {
  const base = 'Continuar assim relê a conversa inteira e gasta muito mais.'
  const isFresh = s.noteSavedAt !== undefined && s.noteSavedAt >= (s.lastRequestAt ?? 0) - NOTE_SLACK_MS
  return isFresh
    ? `${base} Onde você parou foi anotado ${noteAge(s, now)}: depois do /clear, peça "continue de onde paramos".`
    : `${base} Arquivos e decisões já gravados continuam lá; antes de limpar, anote o que faltar.`
}

/** Só um alerta por vez: o primeiro que valer, do mais caro ao menos caro, fora os silenciados. */
export function pickAlert(s: Snapshot, now: number, muted: readonly string[] = []): Alert | undefined {
  return allAlerts(s, now).find(a => !muted.includes(a.id))
}

/** Todos os alertas que valem agora, do mais caro ao menos caro. */
export function allAlerts(s: Snapshot, now: number): Alert[] {
  const found: Alert[] = []
  const tokens = s.tokens ?? 0
  const idle = idleMinutes(s, now)
  const isCold = s.expiresAt !== undefined && s.expiresAt <= now

  if (tokens >= LIMITS.coldTokens && (isCold || (idle ?? 0) >= LIMITS.idleMinutes)) {
    found.push({
      id: 'cold',
      level: isCold ? 'action' : 'attention',
      headline: 'Limpe antes de continuar',
      title: isCold ? 'A memória rápida expirou' : 'A memória rápida está acabando',
      short: 'continuar relê tudo e gasta muito mais',
      why: coldWhy(s, now),
      command: '/clear',
    })
  }
  const week = s.weekPercent ?? 0
  const weekAlert = (level: 'attention' | 'action'): Alert => ({
    id: 'week',
    level,
    headline: 'Atenção ao limite da semana',
    title: `Você já usou ${Math.round(week)}% da semana`,
    short: 'guarde o Opus para o difícil',
    why: 'Guarde o Opus para o que for difícil de verdade.',
  })
  if (week >= LIMITS.weekCriticalPercent) found.push(weekAlert('action'))
  if (tokens >= LIMITS.compactTokens) {
    if (s.recommendation === '/clear') {
      found.push({
        id: 'topic',
        level: 'attention',
        headline: 'Hora de limpar a conversa',
        title: 'Você mudou de assunto',
        short: 'a conversa antiga só pesa',
        why: 'O que veio antes não ajuda mais, mas é relido a cada mensagem.',
        command: '/clear',
      })
    } else found.push({
      id: 'compact',
      level: 'attention',
      headline: 'Hora de resumir a conversa',
      title: 'A conversa ficou grande',
      short: 'cada mensagem relê tudo',
      why: 'Cada mensagem relê tudo e gasta mais. Resumir guarda o importante. Mudou de assunto? Use /clear.',
      command: s.recommendation ?? GENERIC_COMPACT,
    })
  }
  // Com a conversa pequena a troca é barata (e às vezes é a que o TEM sugeriu): não reclama.
  if (tokens >= LIMITS.switchTokens && s.missCauses.some(c => c === 'model_changed' || c === 'tools_changed')) {
    found.push({
      id: 'broken',
      level: 'attention',
      headline: 'Atenção às trocas no meio',
      title: 'A memória rápida foi refeita',
      short: 'troque modelo ou ferramentas antes de começar',
      why: 'Trocar de modelo ou de ferramentas no meio gasta mais. Da próxima vez, troque antes de começar.',
    })
  }
  if (week >= LIMITS.weekPercent && week < LIMITS.weekCriticalPercent) found.push(weekAlert('attention'))
  const opus = modelAlert(s)
  if (opus !== undefined) found.push(opus)
  return found
}

/** Rótulo do botão da faixa: diz o comando; o /compact com foco é longo demais. */
export const copyLabel = (command: string): string =>
  command.startsWith('/compact ') ? 'Copiar /compact…' : `Copiar ${command}`

/** O botão que põe o comando na caixa de mensagem (o usuário confirma com Enter). */
export const useLabel = (command: string): string =>
  command.startsWith('/compact ') ? 'usar /compact…' : `usar ${command}`

/** Quão grave é um alerta. A faixa fechada só volta quando este número sobe. */
export function severity(alert: Alert | undefined): number {
  if (alert === undefined) return 0
  if (alert.level === 'action') return alert.id === 'cold' ? 7 : 6
  return { cold: 5, compact: 4, topic: 4, broken: 3, week: 2, opus: 1 }[alert.id] ?? 1
}

/** Identifica um evento vermelho, para avisar dele uma única vez. */
export function redEvent(s: Snapshot, alert: Alert | undefined): string | undefined {
  if (alert?.level !== 'action') return undefined
  // Cada pausa é um evento; a semana crítica é um só.
  return alert.id === 'cold' ? `cold:${s.lastRequestAt}` : alert.id
}

/** Linha curta abaixo da caixa de mensagem. A bolinha leva a cor do estado. */
export function statusText(s: Snapshot, now: number, muted: readonly string[] = []): string {
  const alert = pickAlert(s, now, muted)
  const parts = [`${DOT[alert?.level ?? 'ok']} ${alert?.headline ?? 'Tudo certo'}`, `eficiência ${efficiency(severity(alert)).letter}`, s.model]
  if (s.tokens !== undefined) parts.push(`conversa ${rounded(s.tokens)}`)
  if (s.weekPercent !== undefined) parts.push(`semana ${Math.round(s.weekPercent)}%`)
  return parts.join(' · ')
}

/** O comando que o Claude escreveu entre crases no fim da resposta (linha pedida pelo hook D-027). */
export function parseRecommendation(answer: string): string | undefined {
  const found = [...answer.slice(-600).matchAll(/`(\/(?:clear|compact)(?: [^`\n]+)?)`/g)].map(m => m[1]!)
  const kinds = new Set(found.map(c => c.split(' ')[0]))
  return kinds.size === 1 ? found.at(-1) : undefined
}

// ---------------------------------------------------------------- v0.3: faixa única

/** Tom de cor da faixa e dos números. */
export type Tone = 'ok' | 'warn' | 'orange' | 'crit'

export const toneOf = (alert: Alert | undefined): Tone => {
  const g = severity(alert)
  return g === 0 ? 'ok' : g <= 3 ? 'warn' : g <= 5 ? 'orange' : 'crit'
}

/**
 * Eficiência A–E: a mesma gravidade 0–7 que escolhe o aviso.
 * Não avalia as respostas: mostra o quanto a conversa está gastando bem a cota.
 * 0 = A · 1–2 = B · 3 = C · 4–5 = D · 6–7 = E; o número é a gravidade em 0–100 (100 = nada a melhorar).
 */
export const GRADES = ['A', 'B', 'B', 'C', 'D', 'D', 'E', 'E'] as const
export type Grade = (typeof GRADES)[number]
const GRADE_TONE: Record<Grade, Tone> = { A: 'ok', B: 'ok', C: 'warn', D: 'orange', E: 'crit' }

export function efficiency(sev: number): { letter: Grade; score: number; tone: Tone } {
  const g = Math.max(0, Math.min(7, Math.round(sev)))
  const letter = GRADES[g]!
  return { letter, score: Math.round(100 - (g * 100) / 7), tone: GRADE_TONE[letter] }
}

/** O que o Claude está fazendo, pelo estado da sessão e pela última ferramenta. */
export type ActKey = 'idle' | 'read' | 'edit' | 'bash' | 'web' | 'agent' | 'think' | 'waiting'

export const ACTS: Record<ActKey, string> = {
  idle: 'Tudo certo.',
  read: 'Lendo arquivos…',
  edit: 'Editando…',
  bash: 'Rodando um comando…',
  web: 'Pesquisando na web…',
  agent: 'Delegando a um subagente…',
  think: 'Pensando…',
  waiting: 'Esperando seu OK',
}

const TOOL_ACT: Record<string, ActKey> = {
  Read: 'read', Grep: 'read', Glob: 'read', LS: 'read', NotebookRead: 'read',
  Edit: 'edit', Write: 'edit', MultiEdit: 'edit', NotebookEdit: 'edit',
  Bash: 'bash', PowerShell: 'bash',
  WebFetch: 'web', WebSearch: 'web',
  Agent: 'agent', Task: 'agent',
}

export function activityKey(status: string | undefined, tool?: string): ActKey {
  if (status === 'waiting') return 'waiting'
  if (status !== 'busy') return 'idle'
  return (tool === undefined ? undefined : TOOL_ACT[tool]) ?? 'think'
}

/**
 * Poses da cobra. Hoje há arte para `calm` e `alert`; as outras caem na pose
 * da cadeia abaixo até achar uma com arte. Quando a arte nova chegar, basta
 * pôr o arquivo e listá-lo em ART (art.ts).
 */
export type Pose = 'calm' | 'work' | 'wait' | 'alert' | 'read' | 'edit' | 'agent' | 'think' | 'done'
export const POSE_FALLBACK: Record<Pose, Pose | undefined> = {
  read: 'work', edit: 'work', agent: 'work', think: 'work', done: 'calm', wait: 'calm', work: 'calm', alert: 'calm', calm: undefined,
}

/** A pose desejada, conforme alerta, atividade e o retorno de uma ação. */
export function poseOf(tone: Tone, act: ActKey, isClean = false): Pose {
  if (tone === 'crit') return 'alert'
  if (isClean) return 'done'
  if (act === 'waiting') return 'wait'
  if (act === 'read' || act === 'edit' || act === 'agent' || act === 'think') return act
  return act === 'idle' ? 'calm' : 'work'
}

/** A primeira pose da cadeia que tem arte; `calm` sempre tem. */
export function poseArt(pose: Pose, has: (p: Pose) => boolean): Pose {
  for (let p: Pose | undefined = pose; p !== undefined; p = POSE_FALLBACK[p]) if (has(p)) return p
  return 'calm'
}

/** Ícone antes da frase. */
export type StatusIcon = 'ok' | 'ask' | 'spin' | 'hourglass' | 'down' | 'info'

export function statusIcon(alert: Alert | undefined, act: ActKey): StatusIcon {
  if (alert !== undefined && severity(alert) >= 6) return 'down'
  if (act === 'waiting') return 'ask'
  if (act !== 'idle') return 'spin'
  if (alert === undefined) return 'ok'
  return alert.id === 'cold' ? 'hourglass' : 'info'
}

/** A frase da faixa, com o número-chave à parte para ganhar cor. */
export type Phrase = { lead: string; em?: string; tail?: string }

export function phraseOf(alert: Alert | undefined, act: ActKey, s: Snapshot, now: number): Phrase {
  if (alert === undefined) return { lead: ACTS[act] }
  const tokens = s.tokens === undefined ? undefined : `${rounded(s.tokens)} tokens`
  const left = s.expiresAt === undefined ? 0 : Math.ceil((s.expiresAt - now) / 60_000)
  switch (alert.id) {
    case 'cold':
      return alert.level === 'action'
        ? { lead: 'A cobra vai fumar! Cache expirou: a próxima mensagem relê ', em: tokens, tail: '' }
        : { lead: left > 0 ? `Cache esfria em ${duration(left)}. A próxima mensagem relê ` : 'Pausa longa: a próxima mensagem relê ', em: tokens }
    case 'compact':
      return { lead: 'Conversa grande: cada mensagem relê ', em: tokens, tail: '. Resuma antes de seguir.' }
    case 'topic':
      return { lead: 'Mudou de assunto: a conversa antiga ainda pesa ', em: tokens }
    case 'week':
      return { lead: 'Você já usou ', em: `${Math.round(s.weekPercent ?? 0)}%`, tail: ' da semana: guarde o Opus para o difícil.' }
    default:
      return { lead: `${alert.title}: ${alert.short}.` }
  }
}

/** Minutos que faltam na memória rápida (0 quando expirou; undefined sem dados). */
export const cacheMinutes = (s: Snapshot, now: number): number | undefined =>
  s.expiresAt === undefined ? undefined : Math.max(0, Math.ceil((s.expiresAt - now) / 60_000))

/** Tamanho da conversa em % do ideal do TEM (250 mil). */
export const contextPercent = (s: Snapshot): number | undefined =>
  s.tokens === undefined ? undefined : Math.round((s.tokens / LIMITS.compactTokens) * 100)

/** Tom de um medidor de limite (0–100). */
export const limitTone = (p: number | undefined): Tone =>
  p === undefined ? 'ok' : p >= 90 ? 'crit' : p >= 75 ? 'orange' : p >= 60 ? 'warn' : 'ok'
export const contextTone = (p: number | undefined): Tone => (p !== undefined && p >= 100 ? 'orange' : limitTone(p))
export const cacheTone = (m: number | undefined): Tone => (m === undefined ? 'ok' : m <= 0 ? 'crit' : m <= 5 ? 'orange' : 'ok')

/**
 * Forma da faixa pela largura que o app dá a ela (`bodyColumns`, em colunas de texto).
 * No desktop uma coluna tem ~8 px: 112 ≈ 900 px, 88 ≈ 700, 65 ≈ 520, 48 ≈ 380.
 */
export type Layout = 'full' | 'compact' | 'stack' | 'narrow' | 'min'
export const BREAKS = { full: 112, compact: 88, stack: 65, narrow: 48 }

export function layoutFor(columns: number | undefined): Layout {
  if (columns === undefined || columns >= BREAKS.full) return 'full'
  if (columns >= BREAKS.compact) return 'compact'
  if (columns >= BREAKS.stack) return 'stack'
  return columns >= BREAKS.narrow ? 'narrow' : 'min'
}

/** Rótulo de um medidor em cada forma: inteiro, curto ou nenhum (o nome vai no detalhe ao passar o mouse). */
export const LABELS = {
  eff: ['eficiência', 'efic.'], ctx: ['conversa', 'conv.'], cache: ['cache', 'cache'], h5: ['5h', '5h'], wk: ['semana', 'sem.'],
} as const
export function meterLabel(key: keyof typeof LABELS, layout: Layout): string {
  return layout === 'full' ? LABELS[key][0] : layout === 'compact' ? LABELS[key][1] : ''
}

/** Os sinais que pesaram na eficiência, para a faixa expandida. */
export type Signal = { mark: 'ok' | 'warn' | 'bad'; text: string; detail?: string }

export function signals(s: Snapshot, now: number): Signal[] {
  const out: Signal[] = []
  const t = s.tokens
  if (t !== undefined) {
    out.push(t >= LIMITS.compactTokens
      ? { mark: 'bad', text: 'Conversa passou do ideal', detail: `${rounded(t)} de ${rounded(LIMITS.compactTokens)}` }
      : { mark: t >= LIMITS.coldTokens ? 'warn' : 'ok', text: t >= LIMITS.coldTokens ? 'Conversa grande' : 'Conversa dentro do ideal', detail: `${rounded(t)} de ${rounded(LIMITS.compactTokens)}` })
  }
  const m = cacheMinutes(s, now)
  if (m !== undefined) out.push(m > 0 ? { mark: 'ok', text: 'Memória rápida ativa', detail: `expira em ${duration(m)}` } : { mark: 'bad', text: 'Memória rápida expirou' })
  const idle = idleMinutes(s, now)
  if (idle !== undefined) out.push(idle >= LIMITS.idleMinutes && (t ?? 0) >= LIMITS.coldTokens ? { mark: 'bad', text: 'Pausa longa com conversa grande', detail: `${duration(idle)} parado` } : { mark: 'ok', text: 'Sem pausa longa' })
  if (s.model.startsWith('Opus')) {
    const work = activity(s.turns)
    out.push(work === 'heavy' ? { mark: 'ok', text: 'Opus com trabalho pesado' } : { mark: 'warn', text: 'Opus em conversa de rotina', detail: 'o Sonnet basta' })
  } else if (s.model !== '?') out.push({ mark: 'ok', text: 'Modelo combina com o trabalho', detail: s.model })
  const broke = (t ?? 0) >= LIMITS.switchTokens && s.missCauses.some(c => c === 'model_changed' || c === 'tools_changed')
  out.push(broke ? { mark: 'warn', text: 'Troca de modelo ou ferramentas no meio' } : { mark: 'ok', text: 'Sem trocas no meio' })
  const w = s.weekPercent
  if (w !== undefined) out.push({ mark: w >= LIMITS.weekCriticalPercent ? 'bad' : w >= LIMITS.weekPercent ? 'warn' : 'ok', text: w >= LIMITS.weekPercent ? 'Semana perto do fim' : 'Semana tranquila', detail: `${Math.round(w)}%` })
  return out
}

/** Hora local "15:12" de um instante em ms. */
export function clockTime(ms: number): string {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** Quando um limite renova: "16:40", ou "qui, 09:00" se for outro dia. */
export function resetText(iso: string | undefined, now: number): string | undefined {
  if (iso === undefined) return undefined
  const at = Date.parse(iso)
  if (Number.isNaN(at)) return undefined
  const sameDay = new Date(at).toDateString() === new Date(now).toDateString()
  const day = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'][new Date(at).getDay()]
  return sameDay ? clockTime(at) : `${day}, ${clockTime(at)}`
}

/** Opções da faixa em ~/.claude/tem/config.json ("faixa"), com padrões seguros. */
export type BandPrefs = { animations: boolean; size: 'min' | 'normal'; muted: string[] }
export function bandPrefs(raw: unknown): BandPrefs {
  const f = (raw as any)?.faixa ?? {}
  const avisos = f.avisos && typeof f.avisos === 'object' ? f.avisos : {}
  return {
    animations: f.animacoes !== false,
    size: f.tamanho === 'minima' ? 'min' : 'normal',
    muted: Object.keys(avisos).filter(k => avisos[k] === false),
  }
}

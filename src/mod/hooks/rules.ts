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

/** Só um alerta por vez: o primeiro que valer, do mais caro ao menos caro. */
export function pickAlert(s: Snapshot, now: number): Alert | undefined {
  const tokens = s.tokens ?? 0
  const idle = idleMinutes(s, now)
  const isCold = s.expiresAt !== undefined && s.expiresAt <= now

  if (tokens >= LIMITS.coldTokens && (isCold || (idle ?? 0) >= LIMITS.idleMinutes)) {
    return {
      id: 'cold',
      level: isCold ? 'action' : 'attention',
      headline: 'Limpe antes de continuar',
      title: isCold ? 'A memória rápida expirou' : 'A memória rápida está acabando',
      short: 'continuar relê tudo e gasta muito mais',
      why: coldWhy(s, now),
      command: '/clear',
    }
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
  if (week >= LIMITS.weekCriticalPercent) return weekAlert('action')
  if (tokens >= LIMITS.compactTokens) {
    if (s.recommendation === '/clear') {
      return {
        id: 'topic',
        level: 'attention',
        headline: 'Hora de limpar a conversa',
        title: 'Você mudou de assunto',
        short: 'a conversa antiga só pesa',
        why: 'O que veio antes não ajuda mais, mas é relido a cada mensagem.',
        command: '/clear',
      }
    }
    return {
      id: 'compact',
      level: 'attention',
      headline: 'Hora de resumir a conversa',
      title: 'A conversa ficou grande',
      short: 'cada mensagem relê tudo',
      why: 'Cada mensagem relê tudo e gasta mais. Resumir guarda o importante. Mudou de assunto? Use /clear.',
      command: s.recommendation ?? GENERIC_COMPACT,
    }
  }
  // Com a conversa pequena a troca é barata (e às vezes é a que o TEM sugeriu): não reclama.
  if (tokens >= LIMITS.switchTokens && s.missCauses.some(c => c === 'model_changed' || c === 'tools_changed')) {
    return {
      id: 'broken',
      level: 'attention',
      headline: 'Atenção às trocas no meio',
      title: 'A memória rápida foi refeita',
      short: 'troque modelo ou ferramentas antes de começar',
      why: 'Trocar de modelo ou de ferramentas no meio gasta mais. Da próxima vez, troque antes de começar.',
    }
  }
  if (week >= LIMITS.weekPercent) return weekAlert('attention')
  return modelAlert(s)
}

/** Rótulo do botão da faixa: diz o comando; o /compact com foco é longo demais. */
export const copyLabel = (command: string): string =>
  command.startsWith('/compact ') ? 'Copiar /compact…' : `Copiar ${command}`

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
export function statusText(s: Snapshot, now: number): string {
  const alert = pickAlert(s, now)
  const parts = [`${DOT[alert?.level ?? 'ok']} ${alert?.headline ?? 'Tudo certo'}`, s.model]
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

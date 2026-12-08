export type Snapshot = {
  model: string
  tokens?: number
  modelId: string
  weekPercent?: number
  fiveHourPercent?: number
  /** Quando cada limite renova (ISO 8601, como o app informa). */
  weekResetsAt?: string
  fiveHourResetsAt?: string
  expiresAt?: number
  /** Duração da memória rápida, em minutos (5 ou 60). */
  ttlMinutes?: number
  lastRequestAt?: number
  missCauses: string[]
  recommendation?: string
  /** Quando a nota automática (STATE-auto.md) foi gravada. */
  noteSavedAt?: number
  /** As últimas respostas: true = trabalho pesado (edição, muitas ferramentas, texto longo). */
  turns?: boolean[]
  /** Início da sessão (usage.startedAt). */
  startedAt?: number
}

/** O que o Claude está fazendo agora (session.state + tool.call). */
export type Doing = { status: 'busy' | 'waiting' | 'idle'; tool?: string }

/** Retorno curto depois de uma ação: some sozinho em alguns segundos. */
export type Feedback = { text: string; until: number; isClean?: boolean }

/** Valores da última vez, para os anéis e o selo animarem só quando mudam. */
export type Previous = { ctx?: number; cache?: number; h5?: number; wk?: number; grade?: string; tone?: string }

/** Fatos da sessão para a faixa expandida. */
export type Facts = { branch?: string; tools: number }

export type BandSize = 'min' | 'normal' | 'max'

export type Prefs = { animations: boolean; size: 'min' | 'normal'; muted: string[] }

declare module 'claude-code' {
  interface PluginState {
    'tem-indicador': {
      snapshot: Shaped<Snapshot>
      now: Shaped<number>
      size: Shaped<BandSize>
      doing: Shaped<Doing>
      feedback: Shaped<Feedback>
      previous: Shaped<Previous>
      shown: Shaped<Previous>
      facts: Shaped<Facts>
      prefs: Shaped<Prefs>
      toasted: Shaped<string[]>
    }
  }
}

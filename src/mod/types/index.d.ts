export type Snapshot = {
  model: string
  tokens?: number
  modelId: string
  weekPercent?: number
  fiveHourPercent?: number
  expiresAt?: number
  lastRequestAt?: number
  missCauses: string[]
  recommendation?: string
  /** Quando a nota automática (STATE-auto.md) foi gravada. */
  noteSavedAt?: number
  /** As últimas respostas: true = trabalho pesado (edição, muitas ferramentas, texto longo). */
  turns?: boolean[]
}

declare module 'claude-code' {
  interface PluginState {
    'tem-indicador': {
      snapshot: Shaped<Snapshot>
      now: Shaped<number>
      details: Shaped<boolean>
      dismissed: Shaped<number>
      expanded: Shaped<boolean>
      toasted: Shaped<string[]>
    }
  }
}

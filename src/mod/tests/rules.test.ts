import { expect, test } from 'claude-code/testing'

import {
  activity, barColor, copyLabel, friendlyModel, isHeavyTurn, GENERIC_COMPACT, memoryText, parseRecommendation, pickAlert, rounded, statusText,
} from '../hooks/rules'
import type { Snapshot } from '../types'

const MIN = 60_000
const NOW = 1_000 * MIN
const snap = (over: Partial<Snapshot> = {}): Snapshot => ({
  model: 'Sonnet 5.5', modelId: 'claude-sonnet-5-5', tokens: 126_400, weekPercent: 4, missCauses: [],
  expiresAt: NOW + 56 * MIN, lastRequestAt: NOW - 4 * MIN, ...over,
})

test('nome do modelo legível', () => {
  expect(friendlyModel('claude-sonnet-5-5')).toBe('Sonnet 5.5')
  expect(friendlyModel('claude-opus-5-5[1m]')).toBe('Opus 5.5')
  expect(friendlyModel('claude-haiku-4-5-20251001')).toBe('Haiku 4.5')
  expect(friendlyModel('claude-sonnet-5-20260101')).toBe('Sonnet 5')
  expect(friendlyModel('outro')).toBe('outro')
})

test('memória rápida e números em linguagem simples', () => {
  expect(memoryText(snap({ expiresAt: NOW + 12 * MIN }), NOW)).toBe('ativa · expira em 12 min')
  expect(memoryText(snap({ expiresAt: NOW - 60 * MIN }), NOW)).toBe('expirada há 1h')
  expect(memoryText(snap({ expiresAt: NOW - 80 * MIN }), NOW)).toBe('expirada há 1h20')
  expect(memoryText(snap({ expiresAt: undefined }), NOW)).toBe('sem dados ainda')
  expect(rounded(126_400)).toBe('126 mil')
  expect(rounded(1_240_000)).toBe('1,2 milhão')
})

test('linha curta com a cor do estado', () => {
  expect(pickAlert(snap(), NOW)).toBe(undefined)
  expect(statusText(snap(), NOW)).toBe('🟢 Tudo certo · Sonnet 5.5 · conversa 126 mil · semana 4%')
  expect(statusText(snap({ tokens: 300_000 }), NOW).startsWith('🟡 Hora de resumir a conversa')).toBe(true)
  expect(statusText(snap({ model: 'Opus 5.5' }), NOW).startsWith('🟡')).toBe(true)
})

test('um alerta por vez, na ordem de custo', () => {
  const cold = { expiresAt: NOW - MIN, lastRequestAt: NOW - 61 * MIN }
  const all = snap({ model: 'Opus 5.5', tokens: 300_000, weekPercent: 80, missCauses: ['model_changed'] })
  expect(pickAlert({ ...all, ...cold }, NOW)?.id).toBe('cold')
  expect(pickAlert(all, NOW)?.id).toBe('compact')
  expect(pickAlert({ ...all, tokens: 80_000 }, NOW)?.id).toBe('broken')
  expect(pickAlert({ ...all, tokens: 80_000, missCauses: [] }, NOW)?.id).toBe('week')
  expect(pickAlert(snap({ model: 'Opus 5.5' }), NOW)?.id).toBe('opus')
})

test('limites do plano: 55 min, 150k, 250k, 75%', () => {
  const idle = (minutes: number, tokens: number) =>
    pickAlert(snap({ tokens, lastRequestAt: NOW - minutes * MIN }), NOW)?.id
  expect(idle(55, 150_000)).toBe('cold')
  expect(idle(54, 150_000)).toBe(undefined)
  expect(idle(90, 149_000)).toBe(undefined)
  expect(pickAlert(snap({ tokens: 249_000 }), NOW)).toBe(undefined)
  expect(pickAlert(snap({ weekPercent: 74 }), NOW)).toBe(undefined)
  expect(pickAlert(snap({ weekPercent: 75 }), NOW)?.id).toBe('week')
})

test('vermelho só para memória expirada com conversa grande e semana a partir de 90%', () => {
  const cold = { tokens: 200_000, expiresAt: NOW - MIN, lastRequestAt: NOW - 61 * MIN }
  expect(pickAlert(snap(cold), NOW)?.level).toBe('action')
  expect(pickAlert(snap({ tokens: 200_000, lastRequestAt: NOW - 56 * MIN }), NOW)?.level).toBe('attention')
  expect(pickAlert(snap({ tokens: 300_000 }), NOW)?.level).toBe('attention')
  expect(pickAlert(snap({ tokens: 300_000, recommendation: '/clear' }), NOW)?.level).toBe('attention')
  expect(pickAlert(snap({ weekPercent: 89 }), NOW)?.level).toBe('attention')
  expect(pickAlert(snap({ tokens: 300_000, weekPercent: 90 }), NOW)?.id).toBe('week')
  expect(pickAlert(snap({ weekPercent: 90 }), NOW)?.level).toBe('action')
})

test('cor das barras e comando do Opus', () => {
  expect([0, 59, 60, 90, 91, 125].map(barColor))
    .toEqual(['success', 'success', 'warning', 'warning', 'error', 'error'])
  const opus = pickAlert(snap({ model: 'Opus 5.5' }), NOW)
  expect(opus?.command).toBe('/model sonnet')
  expect(opus?.note).toBe('use ao abrir a próxima conversa')
  expect(pickAlert(snap({ model: 'Opus 5.5', tokens: 20_000 }), NOW)?.note).toBe('pode usar agora')
})

test('o botão da faixa diz o que copia', () => {
  expect(copyLabel('/clear')).toBe('Copiar /clear')
  expect(copyLabel('/model sonnet')).toBe('Copiar /model sonnet')
  expect(copyLabel('/compact manter: X')).toBe('Copiar /compact…')
})

test('sugestão de modelo pela atividade recente', () => {
  const light = [false, false, false, false, false, false]
  expect(activity([])).toBe('unknown')
  expect(activity(light)).toBe('routine')
  expect(activity([true, ...light])).toBe('routine')
  expect(activity([...light, true])).toBe('heavy')
  expect(isHeavyTurn([{ tool: 'Read' }, { tool: 'Bash', command: 'git status' }], 500)).toBe(false)
  expect(isHeavyTurn([{ tool: 'Edit' }])).toBe(true)
  expect(isHeavyTurn([{ tool: 'Bash', command: "cat > a <<'EOF'" }])).toBe(true)
  expect(isHeavyTurn([], 9_000)).toBe(true)

  const opus = (over: Partial<Snapshot>) => pickAlert(snap({ model: 'Opus 5.5', ...over }), NOW)
  expect(opus({ turns: light })?.title).toBe('O Sonnet basta aqui')
  expect(opus({ turns: light, tokens: 30_000 })?.short).toBe('só mensagens e leituras: troque agora')
  expect(opus({ turns: light })?.why.includes('lê sozinha a nota de continuidade')).toBe(true)
  expect(opus({ turns: [true] })).toBe(undefined)
  // Depois de trocar com a conversa pequena, não reclama da memória refeita.
  expect(pickAlert(snap({ tokens: 30_000, missCauses: ['model_changed'] }), NOW)).toBe(undefined)
})

test('comando pronto vem da recomendação do Claude', () => {
  const big = { tokens: 260_000 }
  expect(pickAlert(snap(big), NOW)?.command).toBe(GENERIC_COMPACT)
  expect(pickAlert(snap({ ...big, recommendation: '/compact manter: bug Y' }), NOW)?.command)
    .toBe('/compact manter: bug Y')
  expect(pickAlert(snap({ ...big, recommendation: '/clear' }), NOW)?.id).toBe('topic')
  expect(parseRecommendation('feito.\n`/compact manter: X` porque continua')).toBe('/compact manter: X')
  expect(parseRecommendation('use `/clear` agora')).toBe('/clear')
  expect(parseRecommendation('`/clear` ou `/compact x`')).toBe(undefined)
  expect(parseRecommendation('sem crases: /clear')).toBe(undefined)
})

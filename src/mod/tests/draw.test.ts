import { expect, test } from 'claude-code/testing'

import { ART } from '../hooks/art'
import { snakeSvg } from '../hooks/draw'

const POSES = ['calm', 'work', 'wait', 'alert', 'read', 'edit', 'agent', 'think', 'done'] as const

test('a arte nova cobre todas as poses, menos esperando', () => {
  expect(Object.keys(ART).sort()).toEqual(['agent', 'alert', 'calm', 'done', 'edit', 'read', 'think', 'work'])
})

test('cada cobra cabe no limite do Svg (128 KB)', () => {
  for (const pose of POSES) {
    expect(snakeSvg({ pose, size: 54, animate: true }).length < 131072).toBe(true)
  }
})

test('esperando: sentinela com balão "?"; as outras poses sem balão', () => {
  const wait = snakeSvg({ pose: 'wait', size: 54, animate: true })
  expect(wait.includes('class="ask"')).toBe(true)
  expect(wait.includes(ART.calm![0])).toBe(true)
  expect(snakeSvg({ pose: 'calm', size: 54, animate: true }).includes('class="ask"')).toBe(false)
})

test('fumaça só onde há cachimbo aceso', () => {
  const puffs = (pose: (typeof POSES)[number]) => snakeSvg({ pose, size: 54, animate: true }).includes('class="puff')
  expect(puffs('read')).toBe(false)
  expect(puffs('done')).toBe(false)
  expect(puffs('wait')).toBe(false)
  expect(puffs('calm')).toBe(true)
  expect(puffs('edit')).toBe(true)
  expect(puffs('alert')).toBe(true)
})

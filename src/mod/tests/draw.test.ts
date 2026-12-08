import { expect, test } from 'claude-code/testing'

import { ART } from '../hooks/art'
import { gradeSvg, ringSvg, snakeSvg, statusSvg, THIN } from '../hooks/draw'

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
  expect(wait.includes(ART.calm!)).toBe(true)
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

// O app recusa (e não desenha) o Svg de mod que tenha qualquer um destes (filtro do motor, v2.1.335).
const REFUSED: [string, RegExp][] = [
  ['<image>, <img>, vídeo, script…', /<(image|img|video|audio|iframe|embed|object|script|meta|link)[\s/>]/i],
  ['data: URL', /data:/i], ['<feImage>', /<feimage/i], ['<foreignObject>', /<foreignobject/i],
  ['@font-face / @import', /@(font-face|import)/i], ['image-set() / src() / cross-fade()', /(image-set|src|cross-fade)\s*\(/i],
  ['href que não é #fragmento', /href(?!\s*=\s*["']#)/i], ['url() que não é #fragmento', /url\s*\((?!\s*["']?#)/i],
  ['atributo on…=', /[\s/"']on[a-z]+\s*=/i], ['referência de caractere', /&(?!(amp|lt|gt|quot|apos);)/],
  ['<! ou <?', /<[!?]/], ['barra invertida', /\\/],
]
test('nenhum SVG da faixa tem o que o app recusa', () => {
  const all = [
    ...POSES.flatMap(pose => [true, false].flatMap(animate => [false, true].map(small => snakeSvg({ pose, size: 54, animate, small })))),
    ringSvg(40, 'ok', true, 10), gradeSvg('B', 'ok', true, 'warn'),
    ...(['ok', 'ask', 'spin', 'hourglass', 'down', 'info'] as const).map(k => statusSvg(k, 'warn', true)),
    ...Object.values(THIN),
  ]
  for (const svg of all) {
    for (const [what, re] of REFUSED) {
      if (re.test(svg)) throw new Error(`SVG com ${what}: ${svg.slice(0, 80)}`)
    }
  }
})

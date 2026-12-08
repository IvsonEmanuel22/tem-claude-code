// Desenhos da faixa em SVG (texto puro: sem `$`, sem relógio).
// Animações só em laço (infinite): o app pode recriar a imagem quando o mouse se move, e uma
// animação de "uma vez só" repetiria a cada vez, parecendo defeito.
// "Reduzir movimento" do sistema e `/tem faixa animacoes off` desligam todas.
import { ART, ART_SIDE, SMALL, SMALL_SIDE } from './art'
import type { Pose, StatusIcon, Tone } from './rules'
import { poseArt } from './rules'

/** Cores médias que leem bem no tema claro e no escuro. */
export const HEX: Record<Tone, string> = { ok: '#3a9f62', warn: '#c9960c', orange: '#dd7424', crit: '#dc4d42' }
const TRACK = '#8a877f55'
const STILL = '@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}}'

const svg = (w: number, h: number, view: string, body: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${view}">${body}</svg>`

/** Nuvem de fumaça (cor e traço da arte). */
function cloud(cx: number, cy: number, r: number, cls: string, fill = '#d9d5ca'): string {
  const c = (x: number, y: number, k: number) => `<circle cx="${(cx + x * r).toFixed(1)}" cy="${(cy + y * r).toFixed(1)}" r="${(k * r).toFixed(1)}"/>`
  return `<g class="puff ${cls}" fill="${fill}" stroke="#151515" stroke-width="${(r * 0.22).toFixed(1)}">${c(-0.7, 0.25, 0.62)}${c(0.65, 0.3, 0.68)}${c(0, -0.2, 0.9)}<g stroke="none">${c(-0.7, 0.25, 0.5)}${c(0.65, 0.3, 0.56)}</g></g>`
}

export type SnakeOptions = {
  pose: Pose
  /** Pixels CSS do lado do quadrado (54 na normal, 40 estreita, 26 na mínima). */
  size: number
  animate: boolean
  /** Figura simples (faixa mínima, toast): legível em tamanho pequeno. */
  small?: boolean
  /** Há arte para esta pose? Padrão: o que art.ts tem. */
  has?: (p: Pose) => boolean
}

const hasArt = (p: Pose) => ART[p] !== undefined

/** Fornilho do cachimbo em cada figura detalhada (quadrado de 828); `read` (lupa) não tem cachimbo. */
const PIPE: Record<string, readonly [number, number]> = {
  calm: [172, 272], work: [164, 314], alert: [269, 279], edit: [227, 342],
  agent: [174, 337], think: [246, 247], done: [219, 240],
}

/** A Cobra Fumando, na pose pedida (ou na reserva dela), com fumaça por estado. */
export function snakeSvg(o: SnakeOptions): string {
  const art = poseArt(o.pose, o.has ?? hasArt)
  const busy = o.pose === 'work' || o.pose === 'edit' || o.pose === 'agent' || o.pose === 'think'
  // Sem cachimbo (lupa) e concluído (a arte já tem o anel de fumaça): sem fumaça animada.
  const smoke = o.pose === 'alert' ? 'dense' : busy ? 'busy' : o.pose === 'calm' || o.pose === 'wait' ? 'calm' : 'none'
  let images: string
  let puffs: number[][]
  if (o.small === true) {
    images = `<g transform="scale(${(828 / SMALL_SIDE).toFixed(4)})">${SMALL}</g>`
    puffs = o.pose === 'alert' ? [[150, 190, 70], [100, 120, 82], [190, 80, 76]] : [[150, 190, 58], [100, 125, 70], [180, 80, 64]]
  } else {
    // Vetor puro (o app recusa <image> e data: em SVG de mod): nítida em qualquer densidade de tela.
    images = `<g transform="scale(${(828 / ART_SIDE).toFixed(4)})">${ART[art] ?? ART.calm!}</g>`
    // Fumaça sai do fornilho do cachimbo de cada figura (quadrado de 828).
    const [px, py] = PIPE[art] ?? PIPE.calm!
    // Grande de propósito: 828 unidades viram 54 px na tela, então raio 60 são ~4 px.
    const r = o.pose === 'alert' ? 72 : 58
    puffs = [[px - 10, py - 60, r * 0.7], [px - 56, py - 130, r], [px - 16, py - 196, r * 0.85]]
  }
  const smokeSvg = smoke === 'none' ? '' : puffs.map(([x, y, r], i) => cloud(x!, y!, r!, `p${i + 1}`, o.small === true ? '#f2dfb1' : undefined)).join('')
  const dots = o.pose === 'think' ? [0, 1, 2].map(i => `<circle class="dot d${i}" cx="${600 + i * 80}" cy="96" r="30" fill="#8a877f"/>`).join('') : ''
  const sparks = o.pose === 'done' ? [[90, 300], [740, 240], [700, 650], [140, 700]].map(([x, y], i) =>
    `<path class="spark s${i}" d="M${x} ${y! - 60}L${x! + 16} ${y! - 16}L${x! + 60} ${y}L${x! + 16} ${y! + 16}L${x} ${y! + 60}L${x! - 16} ${y! + 16}L${x! - 60} ${y}L${x! - 16} ${y! - 16}Z" fill="#e6bb35"/>`).join('') : ''
  // Esperando seu OK: ainda sem arte própria; a sentinela ganha um balão com "?".
  const ask = o.pose === 'wait'
    ? '<g class="ask"><path d="M716 46a104 104 0 1 1-60 189l-62 22 30-56a104 104 0 0 1 92-155z" fill="#fff" stroke="#151515" stroke-width="16" stroke-linejoin="round"/>' +
      '<path d="M680 118a38 38 0 1 1 52 35c-10 4-16 12-16 22v10" fill="none" stroke="#151515" stroke-width="22" stroke-linecap="round"/><circle cx="716" cy="226" r="14" fill="#151515"/></g>'
    : ''
  const css = [
    // A fumaça e os pontos aparecem mesmo parados: com "reduzir movimento" a animação não roda.
    '.puff,.dot,.spark{transform-box:fill-box;transform-origin:center}.dot{opacity:.7}',
    '.ask{transform-box:fill-box;transform-origin:20% 100%}',
    '.b,.t{transform-origin:50% 100%;transform-box:view-box}',
  ]
  if (o.animate) {
    css.push(
      '@keyframes br{0%,100%{transform:scale(1)}50%{transform:scale(1.03)}}.b{animation:br 4s ease-in-out infinite}',
      '@keyframes pf{0%{opacity:0;transform:translate(0,35%) scale(.5)}20%{opacity:1}70%{opacity:.8}100%{opacity:0;transform:translate(-18%,-55%) scale(1.2)}}',
      smoke === 'calm' ? '.puff{animation:pf 4.5s ease-out infinite backwards}.p2{animation-delay:1.5s}.p3{animation-delay:3s}' : '',
      smoke === 'busy' ? '.puff{animation:pf 2.7s ease-out infinite backwards}.p2{animation-delay:.9s}.p3{animation-delay:1.8s}' : '',
      smoke === 'dense' ? '.puff{animation:pf 1.5s ease-out infinite backwards}.p2{animation-delay:.5s}.p3{animation-delay:1s}' : '',
      '@keyframes ak{0%,100%{transform:none}50%{transform:translateY(-4%) rotate(-4deg)}}.ask{animation:ak 2.4s ease-in-out infinite}',
      '@keyframes dt{0%,100%{opacity:.15;transform:translateY(0)}40%{opacity:1;transform:translateY(-25%)}}.dot{animation:dt 1.2s ease-in-out infinite}.d1{animation-delay:.2s}.d2{animation-delay:.4s}',
      STILL,
    )
  }
  const figure = `<g class="t"><g class="b">${images}${smokeSvg}</g></g>${dots}${sparks}${ask}`
  const draw = (style: string, content: string) => svg(o.size, o.size, '0 0 828 828', `<style>${style}</style>${content}`)
  return draw(css.join(''), figure)
}

/** Anel fino de 14 px: arco proporcional (pathLength=100). */
export function ringSvg(pct: number, tone: Tone): string {
  const f = Math.max(0, Math.min(100, pct))
  return svg(14, 14, '0 0 14 14',
    `<g transform="rotate(-90 7 7)"><circle cx="7" cy="7" r="6" fill="none" stroke="${TRACK}" stroke-width="2"/>` +
    `<circle cx="7" cy="7" r="6" fill="none" stroke="${HEX[tone]}" stroke-width="2" stroke-linecap="round" pathLength="100" stroke-dasharray="100" stroke-dashoffset="${(100 - f).toFixed(1)}"/></g>`)
}

/** Barra de um limite na faixa expandida. */
export function barSvg(pct: number, tone: Tone): string {
  const f = Math.max(0, Math.min(100, pct))
  const fill = f === 0 ? '' : `<rect width="${Math.max(6, (f * 96) / 100).toFixed(1)}" height="6" rx="3" fill="${HEX[tone]}"/>`
  return svg(96, 6, '0 0 96 6', `<rect width="96" height="6" rx="3" fill="${TRACK}"/>${fill}`)
}

/** Selo de eficiência: letra grande sobre a cor; a cor segue a nota. */
export function gradeSvg(letter: string, tone: Tone): string {
  return svg(18, 18, '0 0 18 18',
    `<rect width="18" height="18" rx="4" fill="${HEX[tone]}"/>` +
    `<text x="9" y="13.2" text-anchor="middle" font-family="system-ui,Segoe UI,sans-serif" font-size="12.5" font-weight="800" fill="#fff">${letter}</text>`)
}

/** Ícone de status antes da frase. */
export function statusSvg(kind: StatusIcon, tone: Tone, animate: boolean): string {
  const c = (fill: string, inner: string) => svg(16, 16, '0 0 16 16', `<circle cx="8" cy="8" r="8" fill="${fill}"/>${inner}`)
  const stroke = 'fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
  switch (kind) {
    case 'ok':
      return c(HEX.ok, `<path d="M4.6 8.3l2.2 2.2 4.6-4.8" ${stroke}/>`)
    case 'ask':
      return c(HEX.orange, `<path d="M6.2 6.1a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.4" ${stroke}/><circle cx="8" cy="11.6" r=".95" fill="#fff"/>`)
    case 'hourglass':
      return c(HEX.orange, `<path d="M5.3 4h5.4M5.3 12h5.4M5.8 4c0 2.3 4.4 2.3 4.4 4s-4.4 1.7-4.4 4M10.2 4c0 2.3-4.4 2.3-4.4 4s4.4 1.7 4.4 4" ${stroke} stroke-width="1.3"/>`)
    case 'down':
      return c(HEX.crit, `<path d="M8 4.2v7.4M4.9 8.6L8 11.7l3.1-3.1" ${stroke}/>`)
    case 'info':
      return c(HEX[tone], `<path d="M8 7.4v4" ${stroke}/><circle cx="8" cy="4.9" r=".95" fill="#fff"/>`)
    case 'spin':
      return svg(16, 16, '0 0 16 16',
        (animate ? `<style>@keyframes r{to{transform:rotate(360deg)}}.s{transform-origin:8px 8px;animation:r 1s linear infinite}${STILL}</style>` : '') +
        `<circle cx="8" cy="8" r="6.2" fill="none" stroke="${TRACK}" stroke-width="2.2"/><path class="s" d="M8 1.8a6.2 6.2 0 0 1 6.2 6.2" fill="none" stroke="#c96442" stroke-width="2.2" stroke-linecap="round"/>`)
  }
}

/** Ícones finos da faixa expandida (traço cinza, servem aos dois temas). */
const thin = (path: string) => svg(14, 14, '0 0 16 16', `<g fill="none" stroke="#8a877f" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">${path}</g>`)
export const THIN = {
  branch: thin('<circle cx="4.5" cy="3.5" r="1.6"/><circle cx="4.5" cy="12.5" r="1.6"/><circle cx="11.5" cy="5.5" r="1.6"/><path d="M4.5 5.1v5.8M11.5 7.1c0 2.6-7 1.6-7 3.8"/>'),
  time: thin('<circle cx="8" cy="9" r="5.5"/><path d="M8 6.2V9l1.8 1.3M6.5 2h3"/>'),
  tools: thin('<path d="M10.5 2.5a3 3 0 0 0-3.9 3.9L2.5 10.5l3 3 4.1-4.1a3 3 0 0 0 3.9-3.9l-1.9 1.9-1.8-.4-.4-1.8z"/>'),
  note: thin('<path d="M4 2.5h8v11L8 10.8 4 13.5z"/>'),
}

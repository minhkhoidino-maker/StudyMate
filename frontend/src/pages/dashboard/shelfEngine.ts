/**
 * The Dashboard's 3D study shelf: a 2D-canvas port of the design prototype's renderer
 * (studymate_ui_prototype.html v7, "init3DShelfEngine"). Five bays of five slots; each Book is a
 * hardcover lying on the deck. Hover lifts a book, click opens it, drag moves or swaps it, a
 * click on an empty slot asks to add a Book there. Pure drawing: the page owns the data.
 */

export type ShelfBook = {
  id: number
  title: string
  code: string
  stars: number
  status: 'active' | 'done' | 'late'
  theme: number
  bay: number
  slot: number
}

export type ShelfCallbacks = {
  books: () => ShelfBook[]
  hudOpen: () => boolean
  navCollapsed: () => boolean
  dark: () => boolean
  onOpen: (bookId: number) => void
  onEmptySlot: (bay: number, slot: number) => void
  onMove: (bookId: number, bay: number, slot: number, swappedId: number | null) => void
}

export const BOOK_PALETTES = [
  { top: '#F08234', mid: '#D45F1A', bot: '#AE470D', text: '#FFFDF9' },
  { top: '#8F5129', mid: '#703C1B', bot: '#542B11', text: '#FFF8F0' },
  { top: '#E5963E', mid: '#C67622', bot: '#A35B12', text: '#FFFDF9' },
  { top: '#4E7A5B', mid: '#3A6146', bot: '#284632', text: '#FFFDF9' },
  { top: '#D95B26', mid: '#B54315', bot: '#8F310C', text: '#FFF9F2' },
  { top: '#7D4030', mid: '#602D20', bot: '#461E14', text: '#FFFDF9' },
]

export const BAY_COUNT = 5
export const SLOTS = 5
const BAY_W = 114
const BAY_GAP = 10
const TOTAL_W = BAY_COUNT * BAY_W + (BAY_COUNT - 1) * BAY_GAP + 28
const HALF_W = TOTAL_W / 2
const HALF_D = 112
const Z_SLOTS = [76, 38, 0, -38, -76]
const BOOK_W = 92
const BOOK_H = 56
const BOOK_T = 16.5
const FONT = '"Be Vietnam Pro", "Segoe UI", system-ui, -apple-system, Roboto, Arial, sans-serif'

type Pt = { x: number; y: number; s: number; depth: number }
type Hit = { bay: number; slot: number; book: ShelfBook | null; polys: Pt[][] }

export type Shelf = { focusBay: (bay: number) => void; destroy: () => void }

export function createShelf(canvas: HTMLCanvasElement, cb: ShelfCallbacks): Shelf {
  const ctx = canvas.getContext('2d')!
  const host = canvas.parentElement!
  let viewW = 960
  let viewH = 740
  let dpr = Math.min(window.devicePixelRatio || 1, 2)
  let raf = 0
  let alive = true
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const ease = reduced ? 1 : 0.18

  function resize() {
    const rect = host.getBoundingClientRect()
    viewW = rect.width || 960
    viewH = rect.height || 740
    dpr = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = Math.round(viewW * dpr)
    canvas.height = Math.round(viewH * dpr)
    canvas.style.width = `${viewW}px`
    canvas.style.height = `${viewH}px`
  }
  resize()
  const ro = new ResizeObserver(resize)
  ro.observe(host)

  const slotAnim = Array.from({ length: BAY_COUNT }, () =>
    Array.from({ length: SLOTS }, () => ({ lift: 0, zPush: 0, glow: 0, drop: 0 })),
  )
  const slotCenters = Array.from({ length: BAY_COUNT }, () =>
    Array.from({ length: SLOTS }, () => ({ x: 0, y: 0 })),
  )
  const cam = {
    yaw: -0.14,
    pitch: 0.34,
    tYaw: -0.14,
    tPitch: 0.34,
    panX: 0,
    tPanX: 0,
    zoom: 1,
    tZoom: 1,
    lightX: 0.5,
    lightY: 0.45,
  }
  let focusedBay = -1
  let hovered: Hit | null = null
  let hits: Hit[] = []
  const drag = {
    pending: false,
    active: false,
    book: null as ShelfBook | null,
    fromBay: -1,
    fromSlot: -1,
    startX: 0,
    startY: 0,
    curX: 0,
    curY: 0,
    targetBay: -1,
    targetSlot: -1,
    justDragged: false,
  }

  function bounds() {
    if (viewW < 720) return { centerX: (48 + viewW - 16) * 0.5, width: Math.max(240, viewW - 64) }
    const left = cb.navCollapsed() ? 54 : 144
    const right = viewW - (cb.hudOpen() ? 296 : 20)
    const width = Math.max(280, right - left)
    return { centerX: left + width * 0.5, width }
  }
  const bayX = (b: number) => -HALF_W + 14 + BAY_W / 2 + b * (BAY_W + BAY_GAP)
  const bookAt = (b: number, s: number) =>
    cb.books().find((k) => k.bay === b && k.slot === s) ?? null
  const camWorldX = () => cam.panX + 940 * Math.cos(cam.pitch) * Math.sin(cam.yaw)

  function project(x: number, y: number, z: number): Pt {
    const bd = bounds()
    const px = x - cam.panX
    const py = y - 16
    const cy = Math.cos(cam.yaw)
    const sy = Math.sin(cam.yaw)
    const x1 = px * cy - z * sy
    const z1 = px * sy + z * cy
    const cp = Math.cos(cam.pitch)
    const sp = Math.sin(cam.pitch)
    const y2 = py * cp - z1 * sp
    const z2 = py * sp + z1 * cp
    const availH = Math.max(300, viewH - 124)
    const scale = Math.min(bd.width / 705, availH / 500, 1.06) * cam.zoom
    const s = (980 / (940 - z2)) * scale
    return { x: bd.centerX + x1 * s, y: viewH * 0.55 - y2 * s, s, depth: z2 }
  }

  function poly(pts: Pt[], fill: string | CanvasGradient | null, stroke: string | null, lw = 1) {
    ctx.beginPath()
    ctx.moveTo(pts[0].x, pts[0].y)
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y)
    ctx.closePath()
    if (fill) {
      ctx.fillStyle = fill
      ctx.fill()
    }
    if (stroke) {
      ctx.strokeStyle = stroke
      ctx.lineWidth = lw
      ctx.stroke()
    }
  }

  function inPoly(px: number, py: number, pts: Pt[]) {
    let inside = false
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const { x: xi, y: yi } = pts[i]
      const { x: xj, y: yj } = pts[j]
      if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi + 0.0001) + xi)
        inside = !inside
    }
    return inside
  }

  function grad(a: Pt, b: Pt, stops: [number, string][]) {
    const g = ctx.createLinearGradient(a.x, a.y, b.x, b.y)
    for (const [o, c] of stops) g.addColorStop(o, c)
    return g
  }

  function backdrop() {
    const dark = cb.dark()
    const bg = ctx.createRadialGradient(
      viewW * 0.45,
      viewH * 0.48,
      30,
      viewW * 0.48,
      viewH * 0.52,
      Math.max(viewW, viewH) * 0.72,
    )
    bg.addColorStop(0, dark ? '#2C2017' : '#F5EDE4')
    bg.addColorStop(0.6, dark ? '#21170F' : '#EAE0D3')
    bg.addColorStop(1, dark ? '#170F0A' : '#DFD2C2')
    ctx.fillStyle = bg
    ctx.fillRect(0, 0, viewW, viewH)
    const spot = ctx.createRadialGradient(
      viewW * cam.lightX,
      viewH * cam.lightY,
      10,
      viewW * cam.lightX,
      viewH * cam.lightY,
      340,
    )
    spot.addColorStop(0, dark ? 'rgba(255,170,90,0.10)' : 'rgba(255,214,162,0.16)')
    spot.addColorStop(1, 'rgba(255,186,102,0)')
    ctx.fillStyle = spot
    ctx.fillRect(0, 0, viewW, viewH)
    const c = project(0, -34, 4)
    const w = HALF_W * 1.14 * c.s
    const h = 62 * c.s
    ctx.save()
    ctx.translate(c.x, c.y)
    ctx.scale(1, h / w)
    const sg = ctx.createRadialGradient(0, 0, w * 0.14, 0, 0, w)
    sg.addColorStop(0, 'rgba(52,26,12,0.34)')
    sg.addColorStop(0.55, 'rgba(112,64,30,0.14)')
    sg.addColorStop(1, 'rgba(112,64,30,0)')
    ctx.fillStyle = sg
    ctx.beginPath()
    ctx.arc(0, 0, w, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()
  }

  function plinthAndDeck() {
    const pw = HALF_W - 36
    const pd = HALF_D - 28
    const pf = [
      project(-pw, -15, pd),
      project(pw, -15, pd),
      project(pw, -25, pd),
      project(-pw, -25, pd),
    ]
    poly(
      pf,
      grad(pf[0], pf[3], [
        [0, '#2E190E'],
        [1, '#1A0D07'],
      ]),
      'rgba(26,12,6,0.5)',
      0.8,
    )
    const farX = cam.yaw <= 0 ? HALF_W : -HALF_W
    poly(
      [
        project(farX, 0, -HALF_D),
        project(farX, 0, HALF_D),
        project(farX, -15, HALF_D),
        project(farX, -15, -HALF_D),
      ],
      '#3A2011',
      'rgba(40,20,10,0.4)',
      0.8,
    )
    const top = [
      project(-HALF_W, 0, -HALF_D),
      project(HALF_W, 0, -HALF_D),
      project(HALF_W, 0, HALF_D),
      project(-HALF_W, 0, HALF_D),
    ]
    poly(
      top,
      grad(top[0], top[3], [
        [0, '#59341D'],
        [1, '#3E2212'],
      ]),
      '#C9A57B',
      0.9,
    )
    const deck = [
      project(-HALF_W + 8, 0.3, -HALF_D + 7),
      project(HALF_W - 8, 0.3, -HALF_D + 7),
      project(HALF_W - 8, 0.3, HALF_D - 7),
      project(-HALF_W + 8, 0.3, HALF_D - 7),
    ]
    poly(
      deck,
      grad(deck[0], deck[3], [
        [0, '#F6EFE6'],
        [0.5, '#EFE4D6'],
        [1, '#E5D6C3'],
      ]),
      'rgba(182,146,108,0.45)',
      0.9,
    )
    for (let b = 0; b < BAY_COUNT; b++) {
      const cx = bayX(b)
      const mw = BAY_W / 2 - 4
      const md = HALF_D - 14
      const focus = focusedBay === b || (drag.active && drag.targetBay === b)
      poly(
        [
          project(cx - mw, 0.5, -md),
          project(cx + mw, 0.5, -md),
          project(cx + mw, 0.5, md),
          project(cx - mw, 0.5, md),
        ],
        focus ? 'rgba(232,118,43,0.09)' : 'rgba(214,192,168,0.22)',
        focus ? 'rgba(224,116,42,0.42)' : 'rgba(164,126,90,0.22)',
        0.9,
      )
    }
    const bf = [
      project(-HALF_W, 16, -HALF_D + 6),
      project(HALF_W, 16, -HALF_D + 6),
      project(HALF_W, 0, -HALF_D + 6),
      project(-HALF_W, 0, -HALF_D + 6),
    ]
    poly(
      bf,
      grad(bf[0], bf[3], [
        [0, '#512E19'],
        [1, '#331B0E'],
      ]),
      'rgba(38,18,8,0.4)',
      0.8,
    )
    const bt = [
      project(-HALF_W, 16, -HALF_D),
      project(HALF_W, 16, -HALF_D),
      project(HALF_W, 16, -HALF_D + 6),
      project(-HALF_W, 16, -HALF_D + 6),
    ]
    poly(
      bt,
      grad(bt[0], bt[1], [
        [0, '#D6B185'],
        [0.5, '#E8CAA2'],
        [1, '#C59C6D'],
      ]),
      'rgba(126,84,46,0.35)',
      0.7,
    )
    const barY = 38
    const barZ = -HALF_D + 3
    for (const sx of [-HALF_W + 42, 0, HALF_W - 42]) {
      const a = project(sx, 16, barZ)
      const b = project(sx, barY, barZ)
      ctx.save()
      ctx.strokeStyle = '#B89166'
      ctx.lineWidth = Math.max(1.4, 2.2 * b.s)
      ctx.beginPath()
      ctx.moveTo(a.x, a.y)
      ctx.lineTo(b.x, b.y)
      ctx.stroke()
      ctx.restore()
    }
    const l = project(-HALF_W + 18, barY, barZ)
    const r = project(HALF_W - 18, barY, barZ)
    ctx.save()
    ctx.strokeStyle = '#FFF7EA'
    ctx.lineWidth = Math.max(2.2, 3 * l.s)
    ctx.lineCap = 'round'
    ctx.shadowColor = 'rgba(255,190,108,0.92)'
    ctx.shadowBlur = 14
    ctx.beginPath()
    ctx.moveTo(l.x, l.y)
    ctx.lineTo(r.x, r.y)
    ctx.stroke()
    ctx.restore()
  }

  function sideWall(left: boolean) {
    const xo = left ? -HALF_W : HALF_W
    const xi = left ? -HALF_W + 5 : HALF_W - 5
    const zb = -HALF_D + 6
    const zf = HALF_D - 8
    poly(
      [
        project(xo, 0, -HALF_D),
        project(xo, 0, HALF_D),
        project(xo, -15, HALF_D),
        project(xo, -15, -HALF_D),
      ],
      '#3A2011',
      '#261308',
      0.8,
    )
    const face = [project(xo, 28, zb), project(xo, 28, zf), project(xo, 0, zf), project(xo, 0, zb)]
    poly(
      face,
      grad(face[0], face[3], [
        [0, left ? '#56321C' : '#4A2916'],
        [1, '#2F180B'],
      ]),
      '#2A1409',
      0.9,
    )
    poly(
      [project(xo, 28, zb), project(xi, 28, zb), project(xi, 28, zf), project(xo, 28, zf)],
      '#DFBF98',
      '#8A5E35',
      0.7,
    )
    poly(
      [project(xo, 28, zf), project(xi, 28, zf), project(xi, 0, zf), project(xo, 0, zf)],
      '#3D2111',
      '#B08960',
      0.7,
    )
  }

  function divider(divX: number, cwx: number) {
    const zB = -HALF_D + 12
    const zF = HALF_D - 10
    const xL = divX - 1.2
    const xR = divX + 1.2
    const face =
      cwx <= divX
        ? [project(xL, 14, zB), project(xL, 14, zF), project(xL, 0.5, zF), project(xL, 0.5, zB)]
        : [project(xR, 14, zF), project(xR, 14, zB), project(xR, 0.5, zB), project(xR, 0.5, zF)]
    poly(
      face,
      grad(face[0], face[3], [
        [0, '#59341D'],
        [1, '#331B0E'],
      ]),
      '#2B150A',
      0.75,
    )
    poly(
      [project(xL, 14, zB), project(xR, 14, zB), project(xR, 14, zF), project(xL, 14, zF)],
      '#DFBF98',
      '#8C633B',
      0.7,
    )
    poly(
      [project(xL, 14, zF), project(xR, 14, zF), project(xR, 0.5, zF), project(xL, 0.5, zF)],
      '#C89E6F',
      '#6B4524',
      0.7,
    )
  }

  function dropPad(b: number, s: number, origin: boolean) {
    const cx = bayX(b)
    const zc = Z_SLOTS[s]
    const hw = BOOK_W / 2 + 2
    const ht = BOOK_T / 2 + 3
    const pad = [
      project(cx - hw, 1.2, zc - ht),
      project(cx + hw, 1.2, zc - ht),
      project(cx + hw, 1.2, zc + ht),
      project(cx - hw, 1.2, zc + ht),
    ]
    ctx.save()
    if (origin) {
      ctx.setLineDash([4, 4])
      poly(pad, 'rgba(154,106,68,0.12)', 'rgba(154,106,68,0.48)', 1.2)
    } else {
      ctx.shadowColor = 'rgba(232,111,36,0.75)'
      ctx.shadowBlur = 16
      poly(pad, 'rgba(232,111,36,0.28)', '#E86F24', 2)
    }
    ctx.restore()
  }

  function book3D(b: number, s: number, book: ShelfBook, cwx: number) {
    if (drag.active && drag.book?.id === book.id) {
      dropPad(b, s, true)
      return
    }
    const a = slotAnim[b][s]
    const cx = bayX(b)
    const zc = Z_SLOTS[s] + a.zPush
    const yb = 1.6 + a.lift + a.drop
    const yt = yb + BOOK_H
    const hw = BOOK_W / 2
    const ht = BOOK_T / 2
    const pal = BOOK_PALETTES[book.theme % BOOK_PALETTES.length]
    const swapTarget = drag.active && drag.targetBay === b && drag.targetSlot === s

    poly(
      [
        project(cx - hw - 1, 0.8, zc - ht - 1),
        project(cx + hw + 2, 0.8, zc - ht - 1),
        project(cx + hw + 2, 0.8, zc + ht + 2.5),
        project(cx - hw - 1, 0.8, zc + ht + 2.5),
      ],
      `rgba(62,32,14,${Math.max(0.06, 0.22 - a.lift * 0.005).toFixed(2)})`,
      null,
    )

    if (cwx < cx - hw) {
      const side = [
        project(cx - hw, yt, zc - ht),
        project(cx - hw, yt, zc + ht),
        project(cx - hw, yb, zc + ht),
        project(cx - hw, yb, zc - ht),
      ]
      poly(
        side,
        grad(side[0], side[3], [
          [0, pal.mid],
          [1, pal.bot],
        ]),
        '#4A220C',
        0.9,
      )
    } else if (cwx > cx + hw) {
      poly(
        [
          project(cx + hw, yt, zc + ht),
          project(cx + hw, yt, zc - ht),
          project(cx + hw, yb, zc - ht),
          project(cx + hw, yb, zc + ht),
        ],
        pal.bot,
        '#4A220C',
        0.9,
      )
      const pages = [
        project(cx + hw + 0.15, yt - 1.4, zc + ht - 2.2),
        project(cx + hw + 0.15, yt - 1.4, zc - ht + 2.2),
        project(cx + hw + 0.15, yb + 1.4, zc - ht + 2.2),
        project(cx + hw + 0.15, yb + 1.4, zc + ht - 2.2),
      ]
      poly(
        pages,
        grad(pages[0], pages[1], [
          [0, '#FAF2E6'],
          [1, '#E7D7C2'],
        ]),
        '#B59573',
        0.7,
      )
    }

    const topPts = [
      project(cx - hw, yt, zc - ht),
      project(cx + hw, yt, zc - ht),
      project(cx + hw, yt, zc + ht),
      project(cx - hw, yt, zc + ht),
    ]
    poly(topPts, pal.top, '#5A280D', 1)
    poly(
      [
        project(cx - hw + 3.2, yt + 0.25, zc - ht + 2.4),
        project(cx + hw - 2.2, yt + 0.25, zc - ht + 2.4),
        project(cx + hw - 2.2, yt + 0.25, zc + ht - 2.4),
        project(cx - hw + 3.2, yt + 0.25, zc + ht - 2.4),
      ],
      '#FAF2E6',
      '#C8B196',
      0.6,
    )

    const front = [
      project(cx - hw, yt, zc + ht),
      project(cx + hw, yt, zc + ht),
      project(cx + hw, yb, zc + ht),
      project(cx - hw, yb, zc + ht),
    ]
    ctx.save()
    const lit = a.glow > 0.1 || swapTarget
    if (a.glow > 0.02 || swapTarget) {
      const g = swapTarget ? 1 : a.glow
      ctx.shadowColor = `rgba(255,154,54,${(0.88 * g).toFixed(2)})`
      ctx.shadowBlur = 22 * g
    }
    poly(
      front,
      grad(front[0], front[2], [
        [0, pal.top],
        [0.55, pal.mid],
        [1, pal.bot],
      ]),
      lit ? '#FFB464' : '#5A280D',
      lit ? 1.9 : 1.1,
    )
    ctx.restore()

    const rib = book.status === 'done' ? '#2E7D4F' : book.status === 'late' ? '#DC2626' : '#FFA947'
    poly(
      [
        project(cx + hw - 17, yt + 1, zc + ht + 0.5),
        project(cx + hw - 11, yt + 1, zc + ht + 0.5),
        project(cx + hw - 11, yt - 9, zc + ht + 0.5),
        project(cx + hw - 14, yt - 6.5, zc + ht + 0.5),
        project(cx + hw - 17, yt - 9, zc + ht + 0.5),
      ],
      rib,
      '#4A220C',
      0.65,
    )

    const tp = project(cx - hw + 12, yt - 11, zc + ht + 0.6)
    const fz = Math.max(8, Math.min(11.5, 10.2 * tp.s))
    ctx.save()
    ctx.fillStyle = pal.text
    ctx.font = `700 ${fz.toFixed(1)}px ${FONT}`
    ctx.textBaseline = 'middle'
    ctx.fillText(book.title.length > 13 ? `${book.title.slice(0, 12)}…` : book.title, tp.x, tp.y)

    const la = project(cx - hw + 8, yb + 14.5, zc + ht + 0.6)
    const ra = project(cx + hw - 8, yb + 14.5, zc + ht + 0.6)
    const pTop = project(cx - hw + 8, yb + 21, zc + ht + 0.6).y
    const pBot = project(cx - hw + 8, yb + 8, zc + ht + 0.6).y
    const pH = Math.max(11, pBot - pTop)
    const star = `★${Math.round(book.stars)}`
    const sFz = Math.max(7, Math.min(9.5, fz * 0.78))
    ctx.font = `700 ${sFz.toFixed(1)}px ${FONT}`
    const sW = ctx.measureText(star).width
    const avail = Math.max(26, ra.x - sW - 6 - la.x)
    const padX = Math.max(4, Math.round(4.5 * la.s))
    let cFz = Math.max(6.4, Math.min(8.8, fz * 0.72))
    ctx.font = `700 ${cFz.toFixed(1)}px ${FONT}`
    let cW = ctx.measureText(book.code).width
    if (cW + padX * 2 > avail) {
      cFz = Math.max(5.2, cFz * ((avail - padX * 2) / Math.max(1, cW)))
      ctx.font = `700 ${cFz.toFixed(1)}px ${FONT}`
      cW = ctx.measureText(book.code).width
    }
    const pW = Math.min(avail, Math.ceil(cW + padX * 2))
    ctx.fillStyle = '#FFFDF9'
    ctx.beginPath()
    ctx.roundRect(la.x, pTop, pW, pH, 3.5)
    ctx.fill()
    ctx.fillStyle = '#56280E'
    ctx.textAlign = 'center'
    ctx.fillText(book.code, la.x + pW / 2, pTop + pH * 0.53)
    ctx.fillStyle = pal.text
    ctx.font = `700 ${sFz.toFixed(1)}px ${FONT}`
    ctx.textAlign = 'right'
    ctx.fillText(star, ra.x, pTop + pH * 0.53)
    ctx.restore()

    hits.push({ bay: b, slot: s, book, polys: [front, topPts] })
  }

  function emptySlot(b: number, s: number) {
    const target = drag.active && drag.targetBay === b && drag.targetSlot === s
    if (target) dropPad(b, s, false)
    const a = slotAnim[b][s]
    const cx = bayX(b)
    const zc = Z_SLOTS[s] + a.zPush
    const yb = 4 + a.lift * 0.6
    const yt = yb + BOOK_H - 4
    const hw = BOOK_W / 2 - 2
    const pts = [
      project(cx - hw, yt, zc),
      project(cx + hw, yt, zc),
      project(cx + hw, yb, zc),
      project(cx - hw, yb, zc),
    ]
    ctx.save()
    ctx.setLineDash([4, 4])
    const lit = a.glow > 0.1 || target
    poly(
      pts,
      lit ? 'rgba(232,118,43,0.24)' : 'rgba(255,250,244,0.22)',
      lit ? '#E86F24' : 'rgba(154,114,78,0.38)',
      target ? 2 : 1.3,
    )
    ctx.setLineDash([])
    const p = project(cx, yt - 14, zc + 1)
    ctx.fillStyle = lit ? '#9A3D0E' : 'rgba(146,102,64,0.68)'
    ctx.font = `700 ${Math.max(12, 14 * p.s).toFixed(1)}px ${FONT}`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(target ? '↓' : '+', p.x, p.y)
    ctx.restore()
    hits.push({ bay: b, slot: s, book: null, polys: [pts] })
  }

  function floatingBook() {
    if (!drag.active || !drag.book) return
    const bk = drag.book
    const pal = BOOK_PALETTES[bk.theme % BOOK_PALETTES.length]
    const w = 104
    const h = 64
    ctx.save()
    ctx.translate(drag.curX, drag.curY - 12)
    ctx.rotate(-0.045)
    ctx.shadowColor = 'rgba(42,20,8,0.34)'
    ctx.shadowBlur = 24
    ctx.shadowOffsetY = 16
    const g = ctx.createLinearGradient(-w / 2, -h / 2, w / 2, h / 2)
    g.addColorStop(0, pal.top)
    g.addColorStop(0.55, pal.mid)
    g.addColorStop(1, pal.bot)
    ctx.fillStyle = g
    ctx.strokeStyle = '#FFB464'
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.roundRect(-w / 2, -h / 2, w, h, 4)
    ctx.fill()
    ctx.stroke()
    ctx.shadowColor = 'transparent'
    ctx.fillStyle = pal.text
    ctx.font = `700 11px ${FONT}`
    ctx.textBaseline = 'middle'
    ctx.fillText(
      bk.title.length > 13 ? `${bk.title.slice(0, 12)}…` : bk.title,
      -w / 2 + 10,
      -h / 2 + 16,
    )
    ctx.restore()
  }

  function apron() {
    const ff = [
      project(-HALF_W, 0, HALF_D),
      project(HALF_W, 0, HALF_D),
      project(HALF_W, -15, HALF_D),
      project(-HALF_W, -15, HALF_D),
    ]
    poly(
      ff,
      grad(ff[0], ff[3], [
        [0, '#59341D'],
        [0.55, '#3E2212'],
        [1, '#2A150A'],
      ]),
      'rgba(38,18,8,0.5)',
      0.9,
    )
    const lip = [
      project(-HALF_W, 0, HALF_D + 0.2),
      project(HALF_W, 0, HALF_D + 0.2),
      project(HALF_W, -2.6, HALF_D + 0.2),
      project(-HALF_W, -2.6, HALF_D + 0.2),
    ]
    poly(
      lip,
      grad(lip[0], lip[1], [
        [0, '#C89E6F'],
        [0.5, '#E8CBA6'],
        [1, '#BE9364'],
      ]),
      null,
    )
    const books = cb.books()
    for (let b = 0; b < BAY_COUNT; b++) {
      const filled = books.filter((k) => k.bay === b).length
      const pc = project(bayX(b), -8.8, HALF_D + 0.9)
      const active = focusedBay === b || (drag.active && drag.targetBay === b)
      ctx.save()
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.font = `700 ${Math.max(8.5, 9.8 * pc.s).toFixed(1)}px ${FONT}`
      ctx.fillStyle = active ? '#FFF7EA' : 'rgba(232,202,164,0.88)'
      ctx.fillText(`0${b + 1} · ${filled}/${SLOTS}`, pc.x, pc.y)
      ctx.restore()
    }
  }

  function frame() {
    if (!alive) return
    const k = reduced ? 1 : 0.1
    cam.yaw += (cam.tYaw - cam.yaw) * k
    cam.pitch += (cam.tPitch - cam.pitch) * k
    cam.panX += (cam.tPanX - cam.panX) * k
    cam.zoom += (cam.tZoom - cam.zoom) * k
    const aBay = drag.active ? drag.targetBay : (hovered?.bay ?? -1)
    const aSlot = drag.active ? drag.targetSlot : (hovered?.slot ?? -1)
    for (let b = 0; b < BAY_COUNT; b++) {
      for (let s = 0; s < SLOTS; s++) {
        const a = slotAnim[b][s]
        const isT = aBay === b && aSlot === s
        const tLift = drag.active ? (isT ? 10 : 0) : isT ? 26 : 0
        const tZ = isT ? (drag.active ? 0 : 6) : aBay === b ? (s < aSlot ? 9 : -8) : 0
        a.lift += (tLift - a.lift) * ease
        a.zPush += (tZ - a.zPush) * ease
        a.glow += ((isT ? 1 : 0) - a.glow) * (reduced ? 1 : 0.2)
        a.drop += (0 - a.drop) * (reduced ? 1 : 0.16)
        const c = project(bayX(b), 24, Z_SLOTS[s])
        slotCenters[b][s].x = c.x
        slotCenters[b][s].y = c.y
      }
    }
    ctx.save()
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.scale(dpr, dpr)
    hits = []
    const cwx = camWorldX()
    backdrop()
    plinthAndDeck()
    if (cwx > -HALF_W) sideWall(true)
    if (cwx < HALF_W) sideWall(false)
    for (let b = 0; b < BAY_COUNT; b++) {
      if (bayX(b) >= cwx) continue
      for (let s = SLOTS - 1; s >= 0; s--) {
        const bk = bookAt(b, s)
        if (bk) book3D(b, s, bk, cwx)
        else emptySlot(b, s)
      }
      const d = bayX(b) + BAY_W / 2 + BAY_GAP / 2
      if (b < BAY_COUNT - 1 && d < cwx) divider(d, cwx)
    }
    for (let b = BAY_COUNT - 1; b >= 0; b--) {
      if (bayX(b) < cwx) continue
      for (let s = SLOTS - 1; s >= 0; s--) {
        const bk = bookAt(b, s)
        if (bk) book3D(b, s, bk, cwx)
        else emptySlot(b, s)
      }
      const d = bayX(b) - BAY_W / 2 - BAY_GAP / 2
      if (b > 0 && d >= cwx) divider(d, cwx)
    }
    apron()
    floatingBook()
    ctx.restore()
    raf = requestAnimationFrame(frame)
  }

  function hitTest(clientX: number, clientY: number, exclude?: number): Hit | null {
    const r = canvas.getBoundingClientRect()
    const mx = clientX - r.left
    const my = clientY - r.top
    for (let i = hits.length - 1; i >= 0; i--) {
      const e = hits[i]
      if (exclude && e.book?.id === exclude) continue
      if (e.polys.some((p) => inPoly(mx, my, p))) return e
    }
    return null
  }

  function nearest(mx: number, my: number) {
    let best: { bay: number; slot: number } | null = null
    let bestD = 72
    for (let b = 0; b < BAY_COUNT; b++) {
      for (let s = 0; s < SLOTS; s++) {
        const d = Math.hypot(slotCenters[b][s].x - mx, slotCenters[b][s].y - my)
        if (d < bestD) {
          bestD = d
          best = { bay: b, slot: s }
        }
      }
    }
    return best
  }

  function onDown(e: PointerEvent) {
    if (e.button !== 0) return
    const hit = hitTest(e.clientX, e.clientY)
    if (!hit?.book) return
    const r = canvas.getBoundingClientRect()
    Object.assign(drag, {
      pending: true,
      active: false,
      book: hit.book,
      fromBay: hit.bay,
      fromSlot: hit.slot,
      startX: e.clientX,
      startY: e.clientY,
      curX: e.clientX - r.left,
      curY: e.clientY - r.top,
      targetBay: hit.bay,
      targetSlot: hit.slot,
    })
  }

  function onMoveWindow(e: PointerEvent) {
    if (!drag.pending && !drag.active) return
    const r = canvas.getBoundingClientRect()
    const mx = e.clientX - r.left
    const my = e.clientY - r.top
    if (!drag.active && Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) >= 6) {
      drag.active = true
      hovered = null
      canvas.style.cursor = 'grabbing'
    }
    if (drag.active) {
      drag.curX = mx
      drag.curY = my
      const direct = hitTest(e.clientX, e.clientY, drag.book?.id)
      const target = direct ?? nearest(mx, my)
      drag.targetBay = target ? target.bay : -1
      drag.targetSlot = target ? target.slot : -1
    }
  }

  function onUp() {
    if (!drag.pending && !drag.active) return
    const was = drag.active
    const bk = drag.book
    const { fromBay: fb, fromSlot: fs, targetBay: tb, targetSlot: ts } = drag
    Object.assign(drag, {
      pending: false,
      active: false,
      book: null,
      targetBay: -1,
      targetSlot: -1,
    })
    canvas.style.cursor = 'default'
    if (was && bk) {
      drag.justDragged = true
      window.setTimeout(() => (drag.justDragged = false), 160)
      if (tb >= 0 && ts >= 0 && (tb !== fb || ts !== fs)) {
        const occ = bookAt(tb, ts)
        slotAnim[tb][ts].drop = reduced ? 0 : 28
        if (occ && occ.id !== bk.id) slotAnim[fb][fs].drop = reduced ? 0 : 22
        cb.onMove(bk.id, tb, ts, occ && occ.id !== bk.id ? occ.id : null)
      }
    }
  }

  function onHover(e: MouseEvent) {
    if (drag.active) return
    const r = canvas.getBoundingClientRect()
    cam.lightX = (e.clientX - r.left) / r.width
    cam.lightY = (e.clientY - r.top) / r.height
    hovered = hitTest(e.clientX, e.clientY)
    canvas.style.cursor = hovered ? (hovered.book ? 'grab' : 'pointer') : 'default'
  }

  function onLeave() {
    if (!drag.active) {
      hovered = null
      canvas.style.cursor = 'default'
    }
  }

  function onClick(e: MouseEvent) {
    if (drag.justDragged) {
      drag.justDragged = false
      return
    }
    const hit = hitTest(e.clientX, e.clientY)
    if (!hit) return
    if (hit.book) cb.onOpen(hit.book.id)
    else cb.onEmptySlot(hit.bay, hit.slot)
  }

  canvas.addEventListener('pointerdown', onDown)
  window.addEventListener('pointermove', onMoveWindow)
  window.addEventListener('pointerup', onUp)
  canvas.addEventListener('mousemove', onHover)
  canvas.addEventListener('mouseleave', onLeave)
  canvas.addEventListener('click', onClick)
  raf = requestAnimationFrame(frame)

  return {
    focusBay(bay: number) {
      focusedBay = bay
      if (bay < 0) Object.assign(cam, { tPanX: 0, tZoom: 1, tPitch: 0.34, tYaw: -0.14 })
      else Object.assign(cam, { tPanX: bayX(bay) * 0.72, tZoom: 1.24, tPitch: 0.37, tYaw: -0.06 })
    },
    destroy() {
      alive = false
      cancelAnimationFrame(raf)
      ro.disconnect()
      canvas.removeEventListener('pointerdown', onDown)
      window.removeEventListener('pointermove', onMoveWindow)
      window.removeEventListener('pointerup', onUp)
      canvas.removeEventListener('mousemove', onHover)
      canvas.removeEventListener('mouseleave', onLeave)
      canvas.removeEventListener('click', onClick)
    },
  }
}

const PLACE_KEY = 'studymate.shelf'

/** Where each Book sits on the shelf. The API has no shelf position, so the arrangement is a
 *  per-device preference; new Books fill the first free slot, grouped by Course. */
export function placeBooks<T extends { id: number; courseId: number }>(
  books: T[],
): Map<number, { bay: number; slot: number }> {
  let saved: Record<string, { bay: number; slot: number }> = {}
  try {
    saved = JSON.parse(localStorage.getItem(PLACE_KEY) ?? '{}')
  } catch {
    saved = {}
  }
  const placed = new Map<number, { bay: number; slot: number }>()
  const taken = new Set<string>()
  for (const b of books) {
    const p = saved[b.id]
    if (p && p.bay < BAY_COUNT && p.slot < SLOTS && !taken.has(`${p.bay}:${p.slot}`)) {
      placed.set(b.id, p)
      taken.add(`${p.bay}:${p.slot}`)
    }
  }
  const courses = [...new Set(books.map((b) => b.courseId))]
  for (const b of books) {
    if (placed.has(b.id)) continue
    const home = courses.indexOf(b.courseId) % BAY_COUNT
    let spot: { bay: number; slot: number } | null = null
    for (let i = 0; i < BAY_COUNT * SLOTS && !spot; i++) {
      const bay = (home + Math.floor(i / SLOTS)) % BAY_COUNT
      const slot = i % SLOTS
      if (!taken.has(`${bay}:${slot}`)) spot = { bay, slot }
    }
    if (!spot) break
    placed.set(b.id, spot)
    taken.add(`${spot.bay}:${spot.slot}`)
  }
  return placed
}

/** Remember a move (and the swapped Book's new place). */
export function saveMove(
  placed: Map<number, { bay: number; slot: number }>,
  bookId: number,
  bay: number,
  slot: number,
  swappedId: number | null,
) {
  const from = placed.get(bookId)
  const next = new Map(placed)
  next.set(bookId, { bay, slot })
  if (swappedId !== null && from) next.set(swappedId, from)
  localStorage.setItem(PLACE_KEY, JSON.stringify(Object.fromEntries(next)))
  return next
}

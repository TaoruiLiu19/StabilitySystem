// Per-page parameter schematics for the input steps (right rail card).
// Each renderer returns an inline SVG string driven by the live model.
// Only pages 货物参数 / 挂车参数 / 挂车受力与变形 / 轮胎与储能器 are drawn here.

type SchModel = Record<string, any>;

const schR = (value: number): string => {
  if (!Number.isFinite(value)) return '0';
  return String(Math.round(value * 10) / 10);
};

function schEsc(value: any): string {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c] as string));
}

function schNum(model: SchModel, key: string): number | null {
  const raw = model?.[key];
  if (raw === undefined || raw === null || typeof raw === 'boolean') return null;
  const text = String(raw).replace(/[级\s]/g, '').replace(/，/g, '.');
  if (text === '') return null;
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
}

function schVal(model: SchModel, key: string, digits = 2, unit = ''): string {
  const value = schNum(model, key);
  return value === null ? '—' : `${value.toFixed(digits)}${unit}`;
}

function schBig(value: number | null): string {
  if (value === null) return '—';
  if (Math.abs(value) >= 1e5) return value.toExponential(2).replace('e+', 'e');
  return String(value);
}

function schCurve(text: any): number[][] {
  if (!text || typeof text !== 'string') return [];
  const points: number[][] = [];
  for (const chunk of text.split(/[;；\n]+/)) {
    for (const token of chunk.split(/[,，、\s]+/)) {
      if (!token) continue;
      const pair = token.split(/[:：]/);
      if (pair.length !== 2) continue;
      const x = Number(pair[0]), y = Number(pair[1]);
      if (Number.isFinite(x) && Number.isFinite(y) && x >= 0 && y >= 0) points.push([x, y]);
    }
  }
  return points.sort((a, b) => a[0] - b[0]);
}

// --- SVG building blocks -------------------------------------------------

function schTextWidth(text: string, fs: number): number {
  let width = 0;
  for (const ch of text) {
    const code = ch.codePointAt(0) ?? 0;
    if (code > 0x2e80) width += fs;
    else if (/[ilI.,:;'|]/.test(ch)) width += fs * 0.32;
    else if (/[A-ZmMwW@]/.test(ch)) width += fs * 0.72;
    else if (ch === ' ') width += fs * 0.34;
    else width += fs * 0.58;
  }
  return width;
}

function schPill(anchorX: number, cy: number, text: string, opts: {fs?: number; anchor?: 'start' | 'middle' | 'end'; cls?: string; h?: number} = {}): string {
  const fs = opts.fs ?? 10, h = opts.h ?? 18;
  const w = schTextWidth(text, fs) + 16;
  const anchor = opts.anchor ?? 'middle';
  const x = anchor === 'start' ? anchorX : anchor === 'end' ? anchorX - w : anchorX - w / 2;
  const tx = anchor === 'end' ? anchorX - 8 : anchor === 'start' ? anchorX + 8 : anchorX;
  const cls = opts.cls ? ` ${opts.cls}` : '';
  return `<g class="sch-pill${cls}">`
    + `<rect class="sch-pill-bg" x="${schR(x)}" y="${schR(cy - h / 2)}" width="${schR(w)}" height="${h}" rx="${h / 2}"/>`
    + `<text class="sch-pill-tx" x="${schR(tx)}" y="${schR(cy + fs * 0.35)}" font-size="${fs}" text-anchor="${anchor}">${text}</text></g>`;
}

function schLabel(x: number, y: number, text: string, cls = 'sch-txt', anchor = 'start'): string {
  return `<text class="${cls}" x="${schR(x)}" y="${schR(y)}" text-anchor="${anchor}">${text}</text>`;
}

function schPart(field: string, inner: string, problems?: Set<string>): string {
  const bad = problems?.has(field) ? ' sch-invalid' : '';
  return `<g class="sch-part${bad}" data-sch-field="${schEsc(field)}">${inner}</g>`;
}

// Line with ticks and arrows, no label.
function schHRange(x1: number, x2: number, y: number): string {
  const lo = Math.min(x1, x2), hi = Math.max(x1, x2);
  if (hi - lo < 8) return '';
  return `<path class="s-dim" d="M${schR(lo)} ${schR(y)}H${schR(hi)}M${schR(lo)} ${schR(y - 4)}V${schR(y + 4)}M${schR(hi)} ${schR(y - 4)}V${schR(y + 4)}"/>`
    + `<path class="s-arrow" d="M${schR(lo)} ${schR(y)}l5 -2.4v4.8zM${schR(hi)} ${schR(y)}l-5 -2.4v4.8z"/>`;
}

function schHDim(x1: number, x2: number, y: number, label: string, pillY?: number): string {
  const mid = (Math.min(x1, x2) + Math.max(x1, x2)) / 2;
  return schHRange(x1, x2, y) + schPill(mid, pillY === undefined ? y - 11 : pillY, label, {fs: 10});
}

function schCommonDefs(): string {
  return `<linearGradient id="schBg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fbfefe"/><stop offset="1" stop-color="#f1f9f8"/></linearGradient>`
    + `<linearGradient id="schDeck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9eef1"/><stop offset="1" stop-color="#b3d8df"/></linearGradient>`
    + `<linearGradient id="schCargo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ecf9fa"/><stop offset="0.55" stop-color="#d3eef2"/><stop offset="1" stop-color="#b9e0e7"/></linearGradient>`
    + `<linearGradient id="schCargo2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f0fbfb"/><stop offset="1" stop-color="#c6e7ec"/></linearGradient>`
    + `<linearGradient id="schTank" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e7f8f9"/><stop offset="0.5" stop-color="#c2e5eb"/><stop offset="1" stop-color="#a0d1db"/></linearGradient>`
    + `<linearGradient id="schTire" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6fcfd"/><stop offset="1" stop-color="#cbe2e7"/></linearGradient>`
    + `<linearGradient id="schArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2b9b93" stop-opacity=".28"/><stop offset="1" stop-color="#2b9b93" stop-opacity=".02"/></linearGradient>`
    + `<linearGradient id="schMetal" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#d9eef1"/><stop offset="0.5" stop-color="#f7fdfd"/><stop offset="1" stop-color="#c2dfe4"/></linearGradient>`
    + `<pattern id="schHatch" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0 6L6 0" stroke="#3b8b93" stroke-width="1" opacity=".5"/></pattern>`;
}

function schFrame(height: number, body: string, aria: string): string {
  return `<svg viewBox="0 0 360 ${height}" role="img" aria-label="${schEsc(aria)}" xmlns="http://www.w3.org/2000/svg">`
    + `<defs>${schCommonDefs()}</defs>`
    + `<rect x="1" y="1" width="358" height="${height - 2}" rx="14" fill="url(#schBg)" stroke="#d9eaea"/>${body}</svg>`;
}

// ---------------------------------------------------------------------
// ② 货物参数
// ---------------------------------------------------------------------
function renderCargoSchematic(m: SchModel, problems?: Set<string>): string {
  const shape = String(m.shape ?? '');
  const round = shape.includes('圆形');
  const L = schNum(m, 'cargo_L'), H = schNum(m, 'cargo_H'), W = schNum(m, 'cargo_W'), hg = schNum(m, 'hg_m');
  let s = '';
  s += schLabel(20, 29, '货物与车板', 'sch-title');
  s += schLabel(20, 44, '侧视 · 截面（示意不按比例）', 'sch-sub');
  s += schPart('m1_t', schPill(340, 26, `货物质量 ${schVal(m, 'm1_t', 2, ' t')}`, {anchor: 'end', cls: 'soft'}), problems);

  // ---- side view ----
  const deckY = 200;
  s += `<ellipse cx="180" cy="215" rx="148" ry="4" fill="#d9e9ec" opacity=".8"/>`;
  s += `<rect x="24" y="${deckY}" width="312" height="10" rx="5" fill="url(#schDeck)" class="s-shape"/>`;
  s += `<path class="s-dim" d="M40 216H320" opacity=".5"/>`;
  const l = L !== null && L > 0 ? L : 12, h = H !== null && H > 0 ? H : 4;
  const sc = Math.min(184 / l, 104 / h);
  const wPx = Math.max(28, l * sc), hPx = Math.max(22, h * sc);
  const cx = 180, x0 = cx - wPx / 2, top = deckY - hPx;
  let body = '';
  if (round) {
    const r = Math.min(hPx / 2, wPx / 2);
    body = `<rect x="${schR(x0)}" y="${schR(top)}" width="${schR(wPx)}" height="${schR(hPx)}" rx="${schR(r)}" fill="url(#schTank)" class="s-shape"/>`
      + `<path d="M${schR(x0 + r * 0.9)} ${schR(top + 6)}H${schR(x0 + wPx - r * 0.9)}" stroke="#fff" stroke-width="2.4" opacity=".55" fill="none" stroke-linecap="round"/>`
      + `<path d="M${schR(x0 + wPx * 0.2)} ${schR(top + 5)}V${schR(deckY - 5)}M${schR(x0 + wPx * 0.8)} ${schR(top + 5)}V${schR(deckY - 5)}" stroke="#4f8d9b" stroke-width="1.1" opacity=".4" fill="none"/>`;
  } else {
    body = `<rect x="${schR(x0)}" y="${schR(top)}" width="${schR(wPx)}" height="${schR(hPx)}" rx="7" fill="url(#schCargo)" class="s-shape"/>`
      + `<path d="M${schR(x0 + 10)} ${schR(top + 7)}H${schR(x0 + wPx - 10)}" stroke="#fff" stroke-width="2.4" opacity=".6" fill="none" stroke-linecap="round"/>`
      + `<path d="M${schR(x0 + wPx * 0.28)} ${schR(top + 3)}V${schR(deckY - 3)}M${schR(x0 + wPx * 0.72)} ${schR(top + 3)}V${schR(deckY - 3)}" stroke="#5b97a5" stroke-width="1" opacity=".3" fill="none"/>`;
  }
  s += schPart('cargo_L', body, problems);
  // cargo gravity height marker
  let cgY = hg !== null && hg >= 0 ? deckY - hg * sc : top + hPx * 0.55;
  if (!Number.isFinite(cgY)) cgY = top + hPx * 0.55;
  cgY = Math.max(70, Math.min(deckY - 6, cgY));
  s += schPart('hg_m',
    `<path d="M${cx} ${schR(cgY)}V${deckY}" stroke="#de9040" stroke-width="1.2" stroke-dasharray="4 3" opacity=".85"/>`
    + `<circle cx="${cx}" cy="${schR(cgY)}" r="9" fill="#f3c68c" opacity=".35"/>`
    + `<circle cx="${cx}" cy="${schR(cgY)}" r="4.5" fill="#e2903f" stroke="#fff" stroke-width="1.6"/>`
    + schPill(cx + 12, cgY - 12, `重心高出车板 ${schVal(m, 'hg_m', 2, ' m')}`, {anchor: 'start', cls: 'warm'}), problems);
  // dimensions
  const pillY = Math.max(66, top - 28);
  s += schPart('cargo_L', schHDim(x0, x0 + wPx, Math.max(74, top - 16), `货物长度 ${schVal(m, 'cargo_L', 2, ' m')}`, pillY), problems);
  const hx = x0 + wPx + 8;
  s += schPart('cargo_H',
    `<path class="s-dim" d="M${schR(hx)} ${schR(top)}V${deckY}M${schR(hx - 4)} ${schR(top)}H${schR(hx + 4)}M${schR(hx - 4)} ${deckY}H${schR(hx + 4)}"/>`
    + `<path class="s-arrow" d="M${schR(hx)} ${schR(top)}l-2.4 5h4.8zM${schR(hx)} ${deckY}l-2.4 -5h4.8z"/>`
    + schPill(hx + 6, (top + deckY) / 2, `${round ? '直径' : '高度'} ${schVal(m, 'cargo_H', 2, ' m')}`, {anchor: 'start'}), problems);

  // ---- section view ----
  s += `<path class="s-div" d="M20 228H340"/>`;
  s += schLabel(20, 250, '截面（从车后向前看）', 'sch-head');
  const shapeText = round ? '截面形状：圆形' : (shape ? '截面形状：矩形' : '截面形状：—');
  s += schPart('shape', schPill(340, 246, shapeText, {anchor: 'end', cls: 'soft'}), problems);
  const deck2 = 354, cx2 = 180;
  s += `<path class="s-dash" d="M${cx2} 268V366" opacity=".7"/>`;
  s += `<rect x="26" y="${deck2}" width="308" height="9" rx="4.5" fill="url(#schDeck)" class="s-shape"/>`;
  const w = W !== null && W > 0 ? W : 6, h2 = H !== null && H > 0 ? H : 4;
  const sc2 = Math.min(122 / w, 78 / h2);
  const w2 = Math.max(22, w * sc2), h2px = Math.max(20, h2 * sc2);
  const sx0 = cx2 - w2 / 2, sy0 = deck2 - h2px;
  let section = '';
  if (round) {
    section = `<ellipse cx="${cx2}" cy="${schR(deck2 - h2px / 2)}" rx="${schR(w2 / 2)}" ry="${schR(h2px / 2)}" fill="url(#schTank)" class="s-shape"/>`
      + `<ellipse cx="${cx2}" cy="${schR(deck2 - h2px / 2)}" rx="${schR(Math.max(5, w2 / 2 - 9))}" ry="${schR(Math.max(5, h2px / 2 - 9))}" fill="none" stroke="#5b9aa5" stroke-width="1" stroke-dasharray="4 3" opacity=".6"/>`
      + `<path d="M${schR(sx0 + w2 * 0.26)} ${schR(sy0 + h2px * 0.18)}A${schR(w2 / 2)} ${schR(h2px / 2)} 0 0 1 ${schR(sx0 + w2 * 0.74)} ${schR(sy0 + h2px * 0.18)}" fill="none" stroke="#fff" stroke-width="2.4" opacity=".55" stroke-linecap="round"/>`;
  } else {
    section = `<rect x="${schR(sx0)}" y="${schR(sy0)}" width="${schR(w2)}" height="${schR(h2px)}" rx="7" fill="url(#schCargo2)" class="s-shape"/>`
      + `<path d="M${schR(sx0 + 9)} ${schR(sy0 + 7)}H${schR(sx0 + w2 - 9)}" stroke="#fff" stroke-width="2.2" opacity=".6" fill="none" stroke-linecap="round"/>`;
  }
  s += schPart('shape', section, problems);
  s += schPart('cargo_W', schHDim(sx0, sx0 + w2, 382, `货物宽度 ${schVal(m, 'cargo_W', 2, ' m')}`, 376), problems);
  const hLabel = `${round ? '直径' : '高度'} ${schVal(m, 'cargo_H', 2, ' m')}`;
  s += schPart('cargo_H',
    `<path class="s-dim" d="M${schR(sx0 + w2 + 8)} ${schR(sy0)}V${deck2}M${schR(sx0 + w2 + 4)} ${schR(sy0)}H${schR(sx0 + w2 + 12)}M${schR(sx0 + w2 + 4)} ${deck2}H${schR(sx0 + w2 + 12)}"/>`
    + schPill(sx0 + w2 + 14, (sy0 + deck2) / 2, hLabel, {anchor: 'start'}), problems);

  const aria = `货物参数示意：长 ${schVal(m, 'cargo_L', 2, ' m')}，宽 ${schVal(m, 'cargo_W', 2, ' m')}，高 ${schVal(m, 'cargo_H', 2, ' m')}，重心高出车板 ${schVal(m, 'hg_m', 2, ' m')}`;
  return schFrame(396, s, aria);
}

// ---------------------------------------------------------------------
// ③ 挂车参数
// ---------------------------------------------------------------------
function renderTrailerSchematic(m: SchModel, problems?: Set<string>): string {
  const twin = m.twin_trailer_enabled === true;
  const countRaw = parseInt(String(m.column_count ?? '2').replace(/[^0-9]/g, ''), 10);
  const count = [2, 3, 4].includes(countRaw) ? countRaw : 2;
  const nRaw = schNum(m, 'n');
  const n = Math.max(1, Math.min(80, Math.round(nRaw ?? 4)));
  const d = schNum(m, 'd_m'), H0 = schNum(m, 'H0_m'), H2 = schNum(m, 'H2_m');
  let s = '';

  // ---- A: side view ----
  s += schLabel(20, 28, '侧视 · 轴列与高度', 'sch-head');
  let x = 20;
  const pillN = `轴数 ${schVal(m, 'n', 0, ' 轴')}`;
  s += schPart('n', schPill(x, 46, pillN, {anchor: 'start', cls: 'soft'}), problems);
  x += schTextWidth(pillN, 10) + 16 + 6;
  const pillA = `轴距 ${schVal(m, 'a_m', 2, ' m')}`;
  s += schPart('a_m', schPill(x, 46, pillA, {anchor: 'start', cls: 'soft'}), problems);
  x += schTextWidth(pillA, 10) + 16 + 6;
  s += schPart('m2_t', schPill(x, 46, `挂车质量 ${schVal(m, 'm2_t', 2, ' t')}`, {anchor: 'start', cls: 'soft'}), problems);

  const ground = 168, deckL = 84, deckR = 322;
  const yDeck = Math.max(88, Math.min(140, 168 - (d ?? 1.2) * 24));
  s += `<path class="s-dim" d="M18 ${ground}H342" opacity=".75"/>`;
  // height guides
  if (H0 !== null) {
    const y0 = Math.max(62, Math.min(ground - 4, 168 - H0 * 24));
    s += schPart('H0_m',
      `<path d="M80 ${schR(y0)}H328" stroke="#23948a" stroke-width="1" stroke-dasharray="4 3" opacity=".8" fill="none"/>`
      + `<text class="sch-tag" x="330" y="${schR(y0 + 3)}" fill="#1d857c">稳定面</text>`, problems);
  }
  if (H2 !== null) {
    const y2 = Math.max(62, Math.min(ground - 4, 168 - H2 * 24));
    s += schPart('H2_m',
      `<path d="M80 ${schR(y2)}H328" stroke="#59809a" stroke-width="1" stroke-dasharray="4 3" opacity=".75" fill="none"/>`
      + `<circle cx="300" cy="${schR(y2)}" r="4" fill="#e2903f" stroke="#fff" stroke-width="1.4"/>`
      + `<text class="sch-tag" x="330" y="${schR(y2 + 3)}" fill="#4c748d">重心</text>`, problems);
  }
  s += `<text class="sch-tag" x="330" y="${schR(yDeck + 3)}" fill="#557f8a">车板</text>`;
  s += `<rect x="${deckL}" y="${schR(yDeck)}" width="${deckR - deckL}" height="8" rx="4" fill="url(#schDeck)" class="s-shape"/>`;

  const wx0 = 96, wx1 = 310;
  const wells: number[] = [];
  for (let i = 0; i < n; i++) wells.push(n === 1 ? (wx0 + wx1) / 2 : wx0 + i * (wx1 - wx0) / (n - 1));
  const pitch = n > 1 ? (wx1 - wx0) / (n - 1) : 99;
  let wheelSvg = '';
  if (pitch >= 13) {
    // Side view: dual tyres overlap, so only one wheel is visible per axle.
    const r = Math.max(2.8, Math.min(7.2, pitch * 0.26));
    for (const wx of wells) {
      const cy = ground - r;
      wheelSvg += `<path class="s-dim" d="M${schR(wx)} ${schR(yDeck + 8)}V${schR(cy - r)}"/>`
        + `<circle cx="${schR(wx)}" cy="${schR(cy)}" r="${schR(r)}" fill="url(#schTire)" stroke="#2b7482" stroke-width="1.4"/>`
        + `<circle cx="${schR(wx)}" cy="${schR(cy)}" r="${schR(r * 0.48)}" fill="#fff" stroke="#9dc3ca" stroke-width="1"/>`
        + `<circle cx="${schR(wx)}" cy="${schR(cy)}" r="${schR(Math.max(1, r * 0.17))}" fill="#5d8f9a"/>`;
    }
  } else {
    for (const wx of wells) {
      wheelSvg += `<path class="s-dim" d="M${schR(wx)} ${schR(yDeck + 8)}V${schR(ground - 12)}"/>`
        + `<path class="s-line" d="M${schR(wx)} ${schR(ground - 12)}V${ground}"/>`;
    }
  }
  s += schPart('n', wheelSvg, problems);

  const legend: {field: string; text: string}[] = [
    {field: 'd_m', text: `车板高 ${schVal(m, 'd_m', 2, ' m')}`},
    {field: 'H0_m', text: `稳定面高 ${schVal(m, 'H0_m', 2, ' m')}`},
    {field: 'H2_m', text: `重心高 ${schVal(m, 'H2_m', 2, ' m')}`},
  ];
  let lx = 20;
  for (const item of legend) {
    s += schPart(item.field, schPill(lx, 190, item.text, {anchor: 'start'}), problems);
    lx += schTextWidth(item.text, 10) + 16 + 6;
  }
  s += `<path class="s-div" d="M20 204H340"/>`;

  // ---- B: rear view ----
  s += schLabel(20, 226, '后视 · 纵列与拼车', 'sch-head');
  const circuitCountN = parseInt(String(m.circuit_count ?? '3').replace(/[^0-9]/g, ''), 10) || 3;
  const explicitTwo = count === 2 && (m.explicit_layout === true || circuitCountN > 3);
  s += schLabel(342, 226, `${count} 纵列${twin ? ' · 横向拼车' : explicitTwo ? ' · 逐悬架编点' : ''}`, 'sch-sub', 'end');
  const cx = 180;
  let gapVals: number[] = [], gapFields: string[] = [];
  if (twin) {
    gapVals = [schNum(m, 'twin_left_track_m') ?? 1.8, schNum(m, 'twin_clear_gap_m') ?? 0.6, schNum(m, 'twin_right_track_m') ?? 1.8];
    gapFields = ['twin_left_track_m', 'twin_clear_gap_m', 'twin_right_track_m'];
  } else if (count === 2) {
    if (explicitTwo) {
      const rawGap = Number(String(m.column_gaps_m ?? '').split(/[,，\s]+/).filter(Boolean)[0]);
      gapVals = [Number.isFinite(rawGap) && rawGap > 0 ? rawGap : 2.0];
      gapFields = ['column_gaps_m'];
    } else {
      gapVals = [schNum(m, 'b_m') ?? 2.0];
      gapFields = ['b_m'];
    }
  } else {
    const raw = String(m.column_gaps_m ?? '').split(/[,，\s]+/).map(Number).filter(v => Number.isFinite(v) && v > 0);
    gapVals = raw.length === count - 1 ? raw : Array(count - 1).fill(1.8);
    gapFields = Array(count - 1).fill('column_gaps_m');
  }
  const total = gapVals.reduce((sum, v) => sum + v, 0);
  const px = twin ? Math.min(44, 196 / Math.max(total, 0.1)) : count === 2 ? Math.min(64, 170 / Math.max(total, 0.1)) : Math.min(44, 196 / Math.max(total, 0.1));
  const positions: number[] = [];
  let cursor = cx - total * px / 2;
  positions.push(cursor);
  for (const gap of gapVals) { cursor += gap * px; positions.push(cursor); }

  // gap dimension lines
  gapVals.forEach((gap, i) => {
    s += schHRange(positions[i], positions[i + 1], 300);
    const mid = (positions[i] + positions[i + 1]) / 2;
    if (twin) {
      const names = ['左车', '净距', '右车'];
      const cy = i === 1 ? 268 : 287;
      s += schPart(gapFields[i], schPill(mid, cy, `${names[i]} ${gap.toFixed(2)} m`, {fs: 10}), problems);
    } else if (count === 2) {
      if (gapFields[i] === 'column_gaps_m') {
        s += schPart('column_gaps_m', schPill(mid, 286, `纵列间距 ${gap.toFixed(2)} m`, {fs: 10}), problems);
      } else {
        s += schPart('b_m', schPill(mid, 286, `左右列距 ${schVal(m, 'b_m', 2, ' m')}`, {fs: 10}), problems);
      }
    } else {
      s += schPart('column_gaps_m', schPill(mid, 287, `${gap.toFixed(2)} m`, {fs: 10}), problems);
    }
  });

  // decks
  if (twin && positions.length === 4) {
    const deckSvg = (xa: number, xb: number) => `<rect x="${schR(xa - 9)}" y="310" width="${schR(xb - xa + 18)}" height="8" rx="4" fill="url(#schDeck)" class="s-shape"/>`;
    s += `<g class="s-decks">${deckSvg(positions[0], positions[1])}${deckSvg(positions[2], positions[3])}`
      + `<path d="M${schR(positions[1] + 9)} 314H${schR(positions[2] - 9)}" stroke="#de9040" stroke-width="1.4" stroke-dasharray="3 2.5" fill="none"/>`
      + `<circle cx="${schR((positions[1] + positions[2]) / 2)}" cy="314" r="2.6" fill="#e2903f" stroke="#fff" stroke-width="1"/></g>`;
  } else {
    const xa = positions[0] - 16, xb = positions[positions.length - 1] + 16;
    s += schPart('column_count', `<rect x="${schR(xa)}" y="310" width="${schR(xb - xa)}" height="8" rx="4" fill="url(#schDeck)" class="s-shape"/>`, problems);
  }
  s += `<path class="s-dim" d="M26 348H334" opacity=".8"/>`;
  // suspension columns with dual tires
  let columnSvg = '';
  for (const col of positions) {
    columnSvg += `<path d="M${schR(col - 9)} 318H${schR(col + 9)}L${schR(col + 5)} 326H${schR(col - 5)}Z" fill="#aad6d1" stroke="#2b7482" stroke-width="1.1" stroke-linejoin="round"/>`
      + `<rect x="${schR(col - 9)}" y="326" width="8" height="20" rx="3.5" fill="url(#schTire)" stroke="#2b7482" stroke-width="1.3"/>`
      + `<rect x="${schR(col + 1)}" y="326" width="9" height="20" rx="3.5" fill="url(#schTire)" stroke="#2b7482" stroke-width="1.3"/>`
      + `<path class="s-dim" d="M${schR(col - 5)} 331V341M${schR(col + 5.5)} 331V341" opacity=".65"/>`;
  }
  s += schPart('column_count', columnSvg, problems);

  // bottom stats
  const stats: {field: string; text: string}[] = [
    {field: 'suspension_limit_kN', text: `单悬架额定 ${schVal(m, 'suspension_limit_kN', 0, ' kN')}`},
    {field: 'Nmax_kN', text: `最大轴载 ${schVal(m, 'Nmax_kN', 0, ' kN')}`},
  ];
  if (m.trailer_outline_enabled === true) stats.push({field: 'trailer_outline_width_m', text: `外廓 ${schVal(m, 'trailer_outline_width_m', 2, ' m')}`});
  let sx = 20;
  for (const item of stats) {
    s += schPart(item.field, schPill(sx, 367, item.text, {anchor: 'start'}), problems);
    sx += schTextWidth(item.text, 10) + 16 + 6;
  }
  const aria = `挂车参数示意：${n} 轴，轴距 ${schVal(m, 'a_m', 2, ' m')}，${count} 纵列${twin ? '，两台车横向拼车' : ''}，每纵列双胎一组`;
  return schFrame(388, s, aria);
}

// ---------------------------------------------------------------------
// ⑤ 挂车受力与变形
// ---------------------------------------------------------------------
function renderBeamSchematic(m: SchModel, problems?: Set<string>): string {
  const enabled = m.beam_enabled === true;
  const n = schNum(m, 'n'), a = schNum(m, 'a_m');
  const L = n && a && n * a > 0 ? n * a : 6;
  const x0 = 30, x1 = 330, yB = 142;
  const sx = (x1 - x0) / L;

  if (!enabled) {
    let s = schLabel(20, 29, '纵梁侧视示意', 'sch-title');
    s += schPart('beam_enabled',
      `<path class="s-dash" d="M${x0} 118H${x1}"/>`
      + `<path d="M${x0} 116H${x1}" stroke="#c7dde1" stroke-width="4" fill="none" stroke-linecap="round"/>`
      + [95, 180, 265].map(x => `<path d="M${x} 120l-7 11h14z" fill="#e7f1f2" stroke="#a9c6cc" stroke-width="1"/>`).join('')
      + `<rect x="96" y="140" width="168" height="44" rx="12" fill="#fff" stroke="#b6d8d5" stroke-width="1.2"/>`
      + `<circle cx="116" cy="162" r="6" fill="#e8f5f4" stroke="#2b7d84" stroke-width="1.3"/>`
      + `<path d="M113 162l2.4 2.4 4.2 -4.8" stroke="#0d7f78" stroke-width="1.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`
      + `<text class="sch-pill-tx" x="128" y="166" font-size="10.5">点击开启挂车受力与变形</text>`, problems);
    s += schLabel(180, 204, '开启后显示纵梁、支点、预拱与分载梁', 'sch-sub', 'middle');
    return schFrame(226, s, '挂车受力与变形示意：尚未启用');
  }

  let s = schLabel(20, 29, '纵梁侧视示意', 'sch-title');
  const camber = schNum(m, 'beam_camber_mm') ?? 0;
  s += schPart('beam_camber_mm',
    schPill(342, 24, `跨中预拱 ${schVal(m, 'beam_camber_mm', 2, ' mm')}${camber ? '（放大）' : ''}`, {anchor: 'end', cls: 'warm'}), problems);
  const amp = Math.max(-14, Math.min(14, camber * 1.8));
  const pts: [number, number][] = [];
  for (let i = 0; i <= 24; i++) {
    const t = i / 24;
    pts.push([x0 + (x1 - x0) * t, yB - amp * 4 * t * (1 - t)]);
  }
  const beamPath = pts.map((p, i) => `${i ? 'L' : 'M'}${schR(p[0])} ${schR(p[1])}`).join('');

  const front = schNum(m, 'beam_front_m'), rear = schNum(m, 'beam_rear_m');
  const validSupports = front !== null && rear !== null && front >= 0 && rear > front && rear <= L + 1e-9;
  if (validSupports) {
    const xF = x0 + front * sx, xR = x0 + rear * sx;
    const bx = xF + 6, bw = Math.max(12, xR - xF - 12);
    s += `<rect x="${schR(bx)}" y="54" width="${schR(bw)}" height="58" rx="8" fill="url(#schCargo)" opacity=".78" stroke="#7aa9b3" stroke-width="1" stroke-dasharray="4 3"/>`;
    s += schLabel(bx + 10, 68, '货物', 'sch-sub');
    const cargoXg = schNum(m, 'beam_cargo_xg_mm');
    if (cargoXg !== null) {
      const cxg = Math.max(x0 + 6, Math.min(x1 - 6, x0 + (L / 2 - cargoXg / 1000) * sx));
      const px = cxg > 210 ? cxg - 10 : cxg + 10;
      s += schPart('beam_cargo_xg_mm',
        `<path d="M${schR(cxg)} 82V${yB}" stroke="#de9040" stroke-width="1.2" stroke-dasharray="4 3" opacity=".85"/>`
        + `<circle cx="${schR(cxg)}" cy="82" r="9" fill="#f3c68c" opacity=".35"/>`
        + `<circle cx="${schR(cxg)}" cy="82" r="4.5" fill="#e2903f" stroke="#fff" stroke-width="1.6"/>`
        + schPill(px, 82, `货物重心偏移 ${schVal(m, 'beam_cargo_xg_mm', 0, ' mm')}`, {anchor: cxg > 210 ? 'end' : 'start', cls: 'warm'}), problems);
    }
    const extraText = String(m.beam_extra_supports ?? '').trim();
    if (extraText) {
      let brackets = '';
      for (const token of extraText.split(/[,，;；\n]+/)) {
        const pos = Number(token.trim().split(/[:：]/)[0]);
        if (!Number.isFinite(pos) || pos < 0 || pos > L) continue;
        const bxPos = x0 + pos * sx;
        brackets += `<path d="M${schR(bxPos - 6)} ${yB - 3}L${schR(bxPos)} ${yB - 13}L${schR(bxPos + 6)} ${yB - 3}Z" fill="#fff" stroke="#2b7482" stroke-width="1.1" stroke-linejoin="round"/>`;
      }
      if (brackets) s += schPart('beam_extra_supports', brackets, problems);
    }
    const frontAnchor = xF < 86 ? 'start' : xF > 274 ? 'end' : 'middle';
    const frontX = frontAnchor === 'start' ? 20 : frontAnchor === 'end' ? 340 : xF;
    const rearAnchor = xR < 86 ? 'start' : xR > 274 ? 'end' : 'middle';
    const rearX = rearAnchor === 'start' ? 20 : rearAnchor === 'end' ? 340 : xR;
    s += schPart('beam_front_m',
      `<path d="M${schR(xF - 9)} ${yB - 3}L${schR(xF)} ${yB - 17}L${schR(xF + 9)} ${yB - 3}Z" fill="#b9e0dc" stroke="#2b7482" stroke-width="1.2" stroke-linejoin="round"/>`
      + schPill(frontX, 179, `前货物支点 ${schVal(m, 'beam_front_m', 2, ' m')}`, {fs: 10, anchor: frontAnchor}), problems);
    s += schPart('beam_rear_m',
      `<path d="M${schR(xR - 9)} ${yB - 3}L${schR(xR)} ${yB - 17}L${schR(xR + 9)} ${yB - 3}Z" fill="#b9e0dc" stroke="#2b7482" stroke-width="1.2" stroke-linejoin="round"/>`
      + schPill(rearX, 179, `后货物支点 ${schVal(m, 'beam_rear_m', 2, ' m')}`, {fs: 10, anchor: rearAnchor}), problems);
  } else {
    s += schPart('beam_front_m',
      `<rect x="112" y="58" width="136" height="46" rx="10" fill="#fff" fill-opacity=".6" stroke="#a9c9cf" stroke-width="1" stroke-dasharray="4 3"/>`
      + schLabel(180, 86, '填写前、后货物支点后显示荷载', 'sch-sub', 'middle'), problems);
  }

  const zones = Array.isArray(m.beam_reinforcements) ? m.beam_reinforcements : [];
  let zoneSvg = '';
  for (const zone of zones) {
    if (!zone || typeof zone !== 'object') continue;
    const start = Number(zone.start_m), end = Number(zone.end_m);
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start || end > L + 1e-9) continue;
    const zx = x0 + start * sx, zw = (end - start) * sx;
    zoneSvg += `<rect x="${schR(zx)}" y="${yB - 5}" width="${schR(Math.max(3, zw))}" height="10" rx="4" fill="#d2ece8" stroke="#1f7a75" stroke-width="1.2"/>`
      + `<rect x="${schR(zx)}" y="${yB - 5}" width="${schR(Math.max(3, zw))}" height="10" rx="4" fill="url(#schHatch)"/>`;
    if (zw > 78) zoneSvg += `<text class="sch-halo" x="${schR(zx + zw / 2)}" y="${yB - 10}" text-anchor="middle">分载梁加强段</text>`;
    else if (zw > 38) zoneSvg += `<text class="sch-halo" x="${schR(zx + zw / 2)}" y="${yB - 10}" text-anchor="middle">分载梁</text>`;
  }
  if (zoneSvg) s += schPart('beam_reinforcements', zoneSvg, problems);

  s += `<path class="s-dash" d="M${x0} ${yB}H${x1}"/>`;
  s += schPart('beam_camber_mm',
    `<path d="${beamPath}" fill="none" stroke="#d5eef1" stroke-width="9" stroke-linecap="round"/>`
    + `<path d="${beamPath}" fill="none" stroke="#256d7e" stroke-width="5" stroke-linecap="round"/>`, problems);
  s += schHDim(x0, x1, 207, `纵梁全长 ${L.toFixed(2)} m`, 197);

  // limit cards 2 x 2
  const limitDefs: [string, string, string][] = [
    ['beam_positive_limit', '允许正弯矩', ' kN·m'],
    ['beam_negative_limit', '允许负弯矩', ' kN·m'],
    ['beam_shear_limit', '允许剪力', ' kN'],
    ['beam_deflection_limit', '允许变形', ' mm'],
  ];
  limitDefs.forEach(([field, label, unit], i) => {
    const cardX = i % 2 === 0 ? 20 : 186;
    const cardY = i < 2 ? 222 : 256;
    const value = schNum(m, field);
    const text = value === null ? '未填' : `${value}${unit}`;
    s += schPart(field,
      `<rect x="${cardX}" y="${cardY}" width="154" height="28" rx="8" fill="#fff" stroke="#d5e7e8"/>`
      + `<text class="sch-sub" x="${cardX + 11}" y="${cardY + 11}">${label}</text>`
      + `<text class="sch-cardval" x="${cardX + 11}" y="${cardY + 23}">${text}</text>`, problems);
  });
  // section properties strip
  s += `<rect x="20" y="292" width="320" height="28" rx="8" fill="#f3fbfa" stroke="#d5e7e8"/>`;
  s += schPart('beam_e_mpa',
    `<path d="M31 298h13v3.4h-4.6v9.2H44v3.4H31v-3.4h4.6v-9.2H31z" fill="#bfe2de" stroke="#2b7482" stroke-width="1"/>`
    + schLabel(54, 310, `弹性模量 ${schVal(m, 'beam_e_mpa', 0, ' MPa')}`, 'sch-cardval'), problems);
  s += schPart('beam_i_mm4', schLabel(182, 310, `惯性矩 ${schBig(schNum(m, 'beam_i_mm4'))} mm⁴`, 'sch-cardval'), problems);

  const aria = `挂车受力与变形示意：梁长 ${L.toFixed(2)} m，前货物支点 ${schVal(m, 'beam_front_m', 2, ' m')}，后货物支点 ${schVal(m, 'beam_rear_m', 2, ' m')}，跨中预拱 ${schVal(m, 'beam_camber_mm', 2, ' mm')}`;
  return schFrame(334, s, aria);
}

// ---------------------------------------------------------------------
// ⑥ 轮胎与储能器（正立横断面 + 两个小坐标图）
// ---------------------------------------------------------------------
function renderTireSchematic(m: SchModel, problems?: Set<string>): string {
  const accOn = m.acc_on === true;
  let s = '';
  s += schLabel(20, 29, '轮胎与储能器', 'sch-title');
  s += schLabel(20, 46, '横断面 · 正立示意（不按比例）', 'sch-sub');
  s += schPart('acc_on', schPill(342, 24, accOn ? '储能器 开启' : '储能器 关闭（β2 = 0）', {anchor: 'end', cls: accOn ? 'soft' : 'warm'}), problems);

  // ---- upright cross-section: ground / deck / dual tires / rocker + cylinder / accumulator ----
  const groundY = 236, deckY = 90;
  s += `<ellipse cx="180" cy="${groundY + 3}" rx="152" ry="4" fill="#d9e9ec" opacity=".7"/>`;
  let hatch = `M20 ${groundY}H340`;
  for (let hx = 26; hx <= 334; hx += 12) hatch += `M${hx} ${groundY}l-4 6`;
  s += `<path d="${hatch}" fill="none" stroke="#6f939f" stroke-width="1.1" stroke-linecap="round" opacity=".8"/>`;

  s += `<rect x="24" y="${deckY}" width="312" height="10" rx="3" fill="url(#schDeck)" stroke="#2c7682" stroke-width="1.4"/>`
    + `<path d="M34 ${deckY + 3}H326" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity=".55" fill="none"/>`;
  s += `<text class="sch-sub" x="330" y="${deckY - 5}" text-anchor="end">车板</text>`;

  // dual tires: two columns on each side, each drawn as one visible tyre (dual tyres overlap in side view)
  let tires = `<path class="s-dim" d="M52 169L70 180" stroke-dasharray="3 3"/>`;
  for (const tx of [60, 81, 260, 281]) {
    const ty = 182, th = groundY - ty;
    tires += `<rect x="${tx}" y="${ty}" width="19" height="${th}" rx="8.5" fill="url(#schTire)" stroke="#236a78" stroke-width="1.4"/>`
      + `<rect x="${tx + 4.5}" y="${ty + 10}" width="10" height="${th - 22}" rx="4" fill="#fff" opacity=".55" stroke="#9dc3ca" stroke-width="1"/>`
      + `<path d="M${tx + 9.5} ${ty + 16}V${groundY - 16}" stroke="#9dc3ca" stroke-width="1" opacity=".8"/>`;
  }
  tires += schPill(20, 160, `每悬架轮胎数 ${schVal(m, 'q_tyre', 0, ' 个')}`, {anchor: 'start'});
  s += schPart('q_tyre', tires, problems);

  // rocker beam resting on the two tyre groups
  s += `<rect x="68" y="176" width="224" height="6" rx="3" fill="url(#schMetal)" stroke="#2b7482" stroke-width="1.2"/>`;

  // central cylinder + rod + rocker pivot
  let cyl = `<rect x="162" y="98" width="36" height="7" rx="2" fill="url(#schMetal)" stroke="#2b7482" stroke-width="1.2"/>`
    + `<rect x="169" y="104" width="22" height="52" rx="4" fill="url(#schMetal)" stroke="#236a78" stroke-width="1.4"/>`
    + `<path class="s-dim" d="M180 108V152" stroke-dasharray="3 2" opacity=".8"/>`
    + `<rect x="176" y="156" width="8" height="21" fill="#d3e9ec" stroke="#236a78" stroke-width="1.1"/>`
    + `<circle cx="180" cy="179" r="5.2" fill="#fff" stroke="#236a78" stroke-width="1.3"/>`
    + `<circle cx="180" cy="179" r="1.7" fill="#236a78"/>`
    + schPill(164, 136, `油缸直径 ${schVal(m, 'D_mm', 0, ' mm')}`, {anchor: 'end'});
  s += schPart('D_mm', cyl, problems);

  // hose + accumulator sphere
  let acc = `<path d="M191 116C216 108 240 130 288 130" fill="none" stroke="#3b8b93" stroke-width="2" stroke-linecap="round"/>`
    + `<rect x="287" y="125" width="8" height="10" rx="2" fill="url(#schMetal)" stroke="#236a78" stroke-width="1.2"/>`
    + `<circle cx="309" cy="130" r="15.5" fill="url(#schTank)" stroke="#236a78" stroke-width="1.5"/>`
    + `<path d="M295 135H323" stroke="#6f9ea9" stroke-width="1" opacity=".65" fill="none"/>`
    + `<path d="M298 121a14 14 0 0 1 12-4" fill="none" stroke="#fff" stroke-width="1.6" opacity=".7" stroke-linecap="round"/>`
    + `<rect x="306" y="111" width="6" height="4" rx="1" fill="url(#schMetal)" stroke="#236a78" stroke-width="1"/>`
    + `<text class="sch-sub" x="342" y="112" text-anchor="end">储能器</text>`
    + schPill(342, 160, `气囊初内压 ${schVal(m, 'p0_MPa', 2, ' MPa')}`, {anchor: 'end'});
  s += schPart('p0_MPa', acc, problems);

  // ---- left mini chart: tyre load vs sinkage (Q–s) ----
  const xL = 38, xR = 162, yT = 286, yB = 338;
  const kp = schNum(m, 'Kp_mm_per_kN');
  const rated = schNum(m, 'tyre_rated_kN');
  const tyreCurve = schCurve(m.tyre_curve);
  const curveQ = tyreCurve.length ? Math.max(...tyreCurve.map(pt => pt[0])) : 0;
  const qBase = Math.max(rated && rated > 0 ? rated : 0, curveQ, 1);
  const qMax = qBase * 1.15;
  let sMax = 1;
  if (tyreCurve.length) sMax = Math.max(1, ...tyreCurve.map(pt => pt[1])) * 1.15;
  else if (kp && kp > 0) sMax = Math.max(1e-6, kp * qMax * 1.06);
  const qx = (q: number) => xL + Math.max(0, Math.min(1, q / qMax)) * (xR - xL);
  const sy = (sv: number) => yB - Math.max(0, Math.min(1, sv / sMax)) * (yB - yT);
  let plot1 = '';
  if (tyreCurve.length) {
    const pts = tyreCurve.map(pt => `${schR(qx(pt[0]))},${schR(sy(pt[1]))}`);
    plot1 += `<polygon points="${xL},${yB} ${pts.join(' ')} ${xL},${yB}" fill="url(#schArea)" stroke="none"/>`
      + `<polyline points="${pts.join(' ')}" fill="none" stroke="#0d847b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`
      + tyreCurve.map(pt => `<circle cx="${schR(qx(pt[0]))}" cy="${schR(sy(pt[1]))}" r="1.9" fill="#0d847b"/>`).join('');
  } else if (kp && kp > 0) {
    const ex = qx(qMax), ey = sy(kp * qMax);
    plot1 += `<polygon points="${xL},${yB} ${schR(ex)},${schR(ey)} ${schR(ex)},${yB}" fill="url(#schArea)" stroke="none"/>`
      + `<path d="M${xL} ${yB}L${schR(ex)} ${schR(ey)}" stroke="#0d847b" stroke-width="1.8" stroke-linecap="round" fill="none"/>`;
  } else {
    plot1 += `<text class="sch-sub" x="${(xL + xR) / 2}" y="${(yT + yB) / 2 + 3}" text-anchor="middle">待填写</text>`;
  }
  if (rated && rated > 0 && rated < qMax) {
    const xr = qx(rated);
    plot1 += `<path d="M${schR(xr)} ${yT}V${yB}" stroke="#d98a3c" stroke-width="1" stroke-dasharray="3 3" fill="none"/>`
      + `<text class="sch-tag" x="${schR(xr - 3)}" y="${yT + 9}" text-anchor="end" fill="#b3641f">额定</text>`;
  }
  let left = `<rect x="20" y="250" width="152" height="104" rx="9" fill="#fff" stroke="#d7e7e8"/>`
    + schLabel(30, 266, '轮胎荷载—下沉', 'sch-head')
    + `<text class="sch-tag" x="164" y="266" text-anchor="end" fill="${tyreCurve.length ? '#0d7b73' : '#8298a3'}">${tyreCurve.length ? '实测曲线' : '线性模型'}</text>`
    + `<path class="s-line" d="M${xL} ${yT}V${yB}H${xR}" stroke-width="1" opacity=".65"/>`
    + plot1
    + `<text class="sch-sub" x="${xL - 2}" y="${yT - 5}">s/mm</text>`
    + `<text class="sch-sub" x="${xR}" y="350" text-anchor="end">Q/kN</text>`;
  s += schPart('Kp_mm_per_kN', left, problems);

  // ---- right mini chart: accumulator p–V ----
  const px0 = 204, px1 = 330, pyT = 286, pyB = 338;
  const p0 = schNum(m, 'p0_MPa');
  const V0 = schNum(m, 'V0_L');
  const pvCurve = schCurve(m.accumulator_pv_curve);
  let right = `<rect x="188" y="250" width="152" height="104" rx="9" fill="${accOn ? '#fff' : '#f4f8f8'}" stroke="#d7e7e8"/>`
    + schLabel(198, 266, '储能器 p–V', 'sch-head')
    + `<text class="sch-tag" x="330" y="266" text-anchor="end" fill="${accOn ? (pvCurve.length ? '#0d7b73' : '#8298a3') : '#a98c6a'}">${accOn ? (pvCurve.length ? '实测曲线' : '双曲线模型') : '已关闭'}</text>`;
  if (accOn) {
    const pMax = Math.max(p0 && p0 > 0 ? p0 * 2.4 : 10, ...pvCurve.map(pt => pt[0]), 1) * 1.08;
    const vMax = Math.max(V0 && V0 > 0 ? V0 : 1, ...pvCurve.map(pt => pt[1]), 1) * 1.12;
    const vx = (p: number) => px0 + Math.max(0, Math.min(1, p / pMax)) * (px1 - px0);
    const vy = (v: number) => pyB - Math.max(0, Math.min(1, v / vMax)) * (pyB - pyT);
    let plot2 = '';
    if (pvCurve.length) {
      const pts = pvCurve.map(pt => `${schR(vx(pt[0]))},${schR(vy(pt[1]))}`);
      plot2 += `<polygon points="${px0},${pyB} ${pts.join(' ')} ${px0},${pyB}" fill="url(#schArea)" stroke="none"/>`
        + `<polyline points="${pts.join(' ')}" fill="none" stroke="#0d847b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`
        + pvCurve.map(pt => `<circle cx="${schR(vx(pt[0]))}" cy="${schR(vy(pt[1]))}" r="1.9" fill="#0d847b"/>`).join('');
    } else if (p0 && p0 > 0 && V0 && V0 > 0) {
      const pts: string[] = [];
      for (let i = 0; i <= 40; i++) {
        const p = pMax * i / 40;
        const v = p <= p0 ? V0 : p0 * V0 / p;
        pts.push(`${schR(vx(p))},${schR(vy(v))}`);
      }
      plot2 += `<polygon points="${px0},${pyB} ${pts.join(' ')} ${px0},${pyB}" fill="url(#schArea)" stroke="none"/>`
        + `<polyline points="${pts.join(' ')}" fill="none" stroke="#0d847b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`;
      const xp0 = vx(p0);
      plot2 += `<path d="M${schR(xp0)} ${pyT}V${pyB}" stroke="#d98a3c" stroke-width="1" stroke-dasharray="3 3" fill="none"/>`
        + `<text class="sch-tag" x="${schR(xp0 + 3)}" y="${pyT + 9}" fill="#b3641f">p0</text>`;
    } else {
      plot2 += `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 + 3}" text-anchor="middle">待填写</text>`;
    }
    right += `<path class="s-line" d="M${px0} ${pyT}V${pyB}H${px1}" stroke-width="1" opacity=".65"/>`
      + plot2
      + `<text class="sch-sub" x="${px0}" y="${pyT - 5}">V/L</text>`
      + `<text class="sch-sub" x="${px1}" y="350" text-anchor="end">p/MPa</text>`;
  } else {
    right += `<path class="s-line" d="M${px0} ${pyT}V${pyB}H${px1}" stroke-width="1" opacity=".35"/>`
      + `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 - 4}" text-anchor="middle">未启用储能器</text>`
      + `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 + 12}" text-anchor="middle">β2 = 0</text>`;
  }
  s += schPart(accOn ? 'p0_MPa' : 'acc_on', right, problems);

  // ---- Chinese live value pills ----
  let py = 378;
  const row = (items: [string, string][]) => {
    let x = 20;
    for (const [field, text] of items) {
      s += schPart(field, schPill(x, py, text, {anchor: 'start'}), problems);
      x += schTextWidth(text, 10) + 16 + 6;
    }
    py += 26;
  };
  row([['Kp_mm_per_kN', `轮胎下沉斜率 ${schVal(m, 'Kp_mm_per_kN', 2, ' mm/kN')}`],
       ['tyre_rated_kN', `轮胎额定 ${schVal(m, 'tyre_rated_kN', 0, ' kN')}`]]);
  row([['i_acc', `共用悬架数 ${schVal(m, 'i_acc', 0, ' 架')}`],
       ['V0_L', `储能器容积 ${schVal(m, 'V0_L', 2, ' L')}`]]);
  if (accOn) {
    row([['hyd_c', `油压常数项 ${schVal(m, 'hyd_c', 2, ' MPa')}`],
         ['hyd_lambda', `油压系数 ${schVal(m, 'hyd_lambda', 2, ' kN/MPa')}`]]);
  }

  const aria = '轮胎与储能器横断面示意：水平车板、左右两组双胎、中间摇臂油缸与储能器，附轮胎荷载—下沉曲线与储能器 p–V 曲线';
  return schFrame(accOn ? 456 : 430, s, aria);
}

function renderSchematic(page: number, model: SchModel, problems?: Set<string>): string {
  if (page === 1) return renderCargoSchematic(model, problems);
  if (page === 2) return renderTrailerSchematic(model, problems);
  if (page === 4) return renderBeamSchematic(model, problems);
  if (page === 5) return renderTireSchematic(model, problems);
  return '';
}

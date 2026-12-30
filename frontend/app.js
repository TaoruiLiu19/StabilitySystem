var WorkbenchApi;
(function (WorkbenchApi) {
    // JSON.stringify silently turns Infinity and NaN into null (inheritance).
    function checkNumbers(value) {
        if (typeof value === 'number' && !Number.isFinite(value))
            throw Error('模型中存在超出范围的数值');
        if (typeof value === 'number' && Number.isInteger(value) && !Number.isSafeInteger(value))
            throw Error('模型中的数值超出编辑器安全整数范围，请将大整数标识保存为文本');
        if (value && typeof value === 'object')
            Object.values(value).forEach(checkNumbers);
    }
    WorkbenchApi.checkNumbers = checkNumbers;
    async function readProject(file) {
        const bytes = await file.arrayBuffer();
        let text;
        try {
            text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
        }
        catch {
            throw Error('文件无法读取为 UTF-8 JSON 模型');
        }
        const model = JSON.parse(text);
        checkNumbers(model);
        // Parse the validated JSON a second time only if a strict count is numeric.
        // Skip quoted strings (including escapes) and quote each number verbatim.
        // This works without reviver context and keeps large files local.
        let tokens;
        function checkInteger(row, key, message, index) {
            if (typeof row?.[key] !== 'number')
                return;
            tokens ?? (tokens = JSON.parse(text.replace(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g, token => token.startsWith('"') ? token : '"' + token + '"')));
            const source = index === undefined ? tokens : tokens.collapse_stop_properties[index];
            if (/[.eE]/.test(source[key])) {
                if (message)
                    throw Error(message);
                // An inactive count must remain invalid when the user enables it later.
                row[key] = source[key];
            }
        }
        checkInteger(model, 'column_count', '悬架纵列数须为 2、3 或 4');
        checkInteger(model, 'circuit_count', '液压回路数须为 3、4 或 6');
        if (model) {
            const explicit = !standardInput(model);
            const wind = explicit && model.route_loads_enabled && model.route_wind_mode === windMethods[2];
            checkInteger(model, 'route_wind_level', wind ? '坡面侧风的风力等级须为整数' : '');
            if (Array.isArray(model.collapse_stop_properties))
                for (const [i, row] of model.collapse_stop_properties.entries())
                    for (const key of ['axle', 'column'])
                        checkInteger(row, key, explicit && model.collapse_enabled ? '分位置限位参数须选择整数轴线和纵列' : '', i);
        }
        return model;
    }
    WorkbenchApi.readProject = readProject;
    function post(path, payload) {
        return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    }
    WorkbenchApi.post = post;
})(WorkbenchApi || (WorkbenchApi = {}));
// Per-page parameter schematics for the input steps (right rail card).
// Each renderer returns an inline SVG string driven by the live model.
// Only pages 货物参数 / 挂车参数 / 挂车受力与变形 / 轮胎与储能器 are drawn here.
const schR = (value) => {
    if (!Number.isFinite(value))
        return '0';
    return String(Math.round(value * 10) / 10);
};
function schEsc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function schNum(model, key) {
    const raw = model?.[key];
    if (raw === undefined || raw === null || typeof raw === 'boolean')
        return null;
    const text = String(raw).replace(/[级\s]/g, '').replace(/，/g, '.');
    if (text === '')
        return null;
    const value = Number(text);
    return Number.isFinite(value) ? value : null;
}
function schVal(model, key, digits = 2, unit = '') {
    const value = schNum(model, key);
    return value === null ? '—' : `${value.toFixed(digits)}${unit}`;
}
function schBig(value) {
    if (value === null)
        return '—';
    if (Math.abs(value) >= 1e5)
        return value.toExponential(2).replace('e+', 'e');
    return String(value);
}
function schCurve(text) {
    if (!text || typeof text !== 'string')
        return [];
    const points = [];
    for (const chunk of text.split(/[;；\n]+/)) {
        for (const token of chunk.split(/[,，、\s]+/)) {
            if (!token)
                continue;
            const pair = token.split(/[:：]/);
            if (pair.length !== 2)
                continue;
            const x = Number(pair[0]), y = Number(pair[1]);
            if (Number.isFinite(x) && Number.isFinite(y) && x >= 0 && y >= 0)
                points.push([x, y]);
        }
    }
    return points.sort((a, b) => a[0] - b[0]);
}
// --- SVG building blocks -------------------------------------------------
function schTextWidth(text, fs) {
    let width = 0;
    for (const ch of text) {
        const code = ch.codePointAt(0) ?? 0;
        if (code > 0x2e80)
            width += fs;
        else if (/[ilI.,:;'|]/.test(ch))
            width += fs * 0.32;
        else if (/[A-ZmMwW@]/.test(ch))
            width += fs * 0.72;
        else if (ch === ' ')
            width += fs * 0.34;
        else
            width += fs * 0.58;
    }
    return width;
}
function schPill(anchorX, cy, text, opts = {}) {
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
function schLabel(x, y, text, cls = 'sch-txt', anchor = 'start') {
    return `<text class="${cls}" x="${schR(x)}" y="${schR(y)}" text-anchor="${anchor}">${text}</text>`;
}
function schPart(field, inner, problems) {
    const bad = problems?.has(field) ? ' sch-invalid' : '';
    return `<g class="sch-part${bad}" data-sch-field="${schEsc(field)}">${inner}</g>`;
}
// Line with ticks and arrows, no label.
function schHRange(x1, x2, y) {
    const lo = Math.min(x1, x2), hi = Math.max(x1, x2);
    if (hi - lo < 8)
        return '';
    return `<path class="s-dim" d="M${schR(lo)} ${schR(y)}H${schR(hi)}M${schR(lo)} ${schR(y - 4)}V${schR(y + 4)}M${schR(hi)} ${schR(y - 4)}V${schR(y + 4)}"/>`
        + `<path class="s-arrow" d="M${schR(lo)} ${schR(y)}l5 -2.4v4.8zM${schR(hi)} ${schR(y)}l-5 -2.4v4.8z"/>`;
}
function schHDim(x1, x2, y, label, pillY) {
    const mid = (Math.min(x1, x2) + Math.max(x1, x2)) / 2;
    return schHRange(x1, x2, y) + schPill(mid, pillY === undefined ? y - 11 : pillY, label, { fs: 10 });
}
function schCommonDefs() {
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
function schFrame(height, body, aria) {
    return `<svg viewBox="0 0 360 ${height}" role="img" aria-label="${schEsc(aria)}" xmlns="http://www.w3.org/2000/svg">`
        + `<defs>${schCommonDefs()}</defs>`
        + `<rect x="1" y="1" width="358" height="${height - 2}" rx="14" fill="url(#schBg)" stroke="#d9eaea"/>${body}</svg>`;
}
// ---------------------------------------------------------------------
// ② 货物参数
// ---------------------------------------------------------------------
function renderCargoSchematic(m, problems) {
    const shape = String(m.shape ?? '');
    const round = shape.includes('圆形');
    const L = schNum(m, 'cargo_L'), H = schNum(m, 'cargo_H'), W = schNum(m, 'cargo_W'), hg = schNum(m, 'hg_m');
    let s = '';
    s += schLabel(20, 29, '货物与车板', 'sch-title');
    s += schLabel(20, 44, '侧视 · 截面（示意不按比例）', 'sch-sub');
    s += schPart('m1_t', schPill(340, 26, `货物质量 ${schVal(m, 'm1_t', 2, ' t')}`, { anchor: 'end', cls: 'soft' }), problems);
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
    }
    else {
        body = `<rect x="${schR(x0)}" y="${schR(top)}" width="${schR(wPx)}" height="${schR(hPx)}" rx="7" fill="url(#schCargo)" class="s-shape"/>`
            + `<path d="M${schR(x0 + 10)} ${schR(top + 7)}H${schR(x0 + wPx - 10)}" stroke="#fff" stroke-width="2.4" opacity=".6" fill="none" stroke-linecap="round"/>`
            + `<path d="M${schR(x0 + wPx * 0.28)} ${schR(top + 3)}V${schR(deckY - 3)}M${schR(x0 + wPx * 0.72)} ${schR(top + 3)}V${schR(deckY - 3)}" stroke="#5b97a5" stroke-width="1" opacity=".3" fill="none"/>`;
    }
    s += schPart('cargo_L', body, problems);
    // cargo gravity height marker
    let cgY = hg !== null && hg >= 0 ? deckY - hg * sc : top + hPx * 0.55;
    if (!Number.isFinite(cgY))
        cgY = top + hPx * 0.55;
    cgY = Math.max(70, Math.min(deckY - 6, cgY));
    s += schPart('hg_m', `<path d="M${cx} ${schR(cgY)}V${deckY}" stroke="#de9040" stroke-width="1.2" stroke-dasharray="4 3" opacity=".85"/>`
        + `<circle cx="${cx}" cy="${schR(cgY)}" r="9" fill="#f3c68c" opacity=".35"/>`
        + `<circle cx="${cx}" cy="${schR(cgY)}" r="4.5" fill="#e2903f" stroke="#fff" stroke-width="1.6"/>`
        + schPill(cx + 12, cgY - 12, `重心高出车板 ${schVal(m, 'hg_m', 2, ' m')}`, { anchor: 'start', cls: 'warm' }), problems);
    // dimensions
    const pillY = Math.max(66, top - 28);
    s += schPart('cargo_L', schHDim(x0, x0 + wPx, Math.max(74, top - 16), `货物长度 ${schVal(m, 'cargo_L', 2, ' m')}`, pillY), problems);
    const hx = x0 + wPx + 8;
    s += schPart('cargo_H', `<path class="s-dim" d="M${schR(hx)} ${schR(top)}V${deckY}M${schR(hx - 4)} ${schR(top)}H${schR(hx + 4)}M${schR(hx - 4)} ${deckY}H${schR(hx + 4)}"/>`
        + `<path class="s-arrow" d="M${schR(hx)} ${schR(top)}l-2.4 5h4.8zM${schR(hx)} ${deckY}l-2.4 -5h4.8z"/>`
        + schPill(hx + 6, (top + deckY) / 2, `${round ? '直径' : '高度'} ${schVal(m, 'cargo_H', 2, ' m')}`, { anchor: 'start' }), problems);
    // ---- section view ----
    s += `<path class="s-div" d="M20 228H340"/>`;
    s += schLabel(20, 250, '截面（从车后向前看）', 'sch-head');
    const shapeText = round ? '截面形状：圆形' : (shape ? '截面形状：矩形' : '截面形状：—');
    s += schPart('shape', schPill(340, 246, shapeText, { anchor: 'end', cls: 'soft' }), problems);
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
    }
    else {
        section = `<rect x="${schR(sx0)}" y="${schR(sy0)}" width="${schR(w2)}" height="${schR(h2px)}" rx="7" fill="url(#schCargo2)" class="s-shape"/>`
            + `<path d="M${schR(sx0 + 9)} ${schR(sy0 + 7)}H${schR(sx0 + w2 - 9)}" stroke="#fff" stroke-width="2.2" opacity=".6" fill="none" stroke-linecap="round"/>`;
    }
    s += schPart('shape', section, problems);
    s += schPart('cargo_W', schHDim(sx0, sx0 + w2, 382, `货物宽度 ${schVal(m, 'cargo_W', 2, ' m')}`, 376), problems);
    const hLabel = `${round ? '直径' : '高度'} ${schVal(m, 'cargo_H', 2, ' m')}`;
    s += schPart('cargo_H', `<path class="s-dim" d="M${schR(sx0 + w2 + 8)} ${schR(sy0)}V${deck2}M${schR(sx0 + w2 + 4)} ${schR(sy0)}H${schR(sx0 + w2 + 12)}M${schR(sx0 + w2 + 4)} ${deck2}H${schR(sx0 + w2 + 12)}"/>`
        + schPill(sx0 + w2 + 14, (sy0 + deck2) / 2, hLabel, { anchor: 'start' }), problems);
    const aria = `货物参数示意：长 ${schVal(m, 'cargo_L', 2, ' m')}，宽 ${schVal(m, 'cargo_W', 2, ' m')}，高 ${schVal(m, 'cargo_H', 2, ' m')}，重心高出车板 ${schVal(m, 'hg_m', 2, ' m')}`;
    return schFrame(396, s, aria);
}
// ---------------------------------------------------------------------
// ③ 挂车参数
// ---------------------------------------------------------------------
function renderTrailerSchematic(m, problems) {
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
    s += schPart('n', schPill(x, 46, pillN, { anchor: 'start', cls: 'soft' }), problems);
    x += schTextWidth(pillN, 10) + 16 + 6;
    const pillA = `轴距 ${schVal(m, 'a_m', 2, ' m')}`;
    s += schPart('a_m', schPill(x, 46, pillA, { anchor: 'start', cls: 'soft' }), problems);
    x += schTextWidth(pillA, 10) + 16 + 6;
    s += schPart('m2_t', schPill(x, 46, `挂车质量 ${schVal(m, 'm2_t', 2, ' t')}`, { anchor: 'start', cls: 'soft' }), problems);
    const ground = 168, deckL = 84, deckR = 322;
    const yDeck = Math.max(88, Math.min(140, 168 - (d ?? 1.2) * 24));
    s += `<path class="s-dim" d="M18 ${ground}H342" opacity=".75"/>`;
    // height guides
    if (H0 !== null) {
        const y0 = Math.max(62, Math.min(ground - 4, 168 - H0 * 24));
        s += schPart('H0_m', `<path d="M80 ${schR(y0)}H328" stroke="#23948a" stroke-width="1" stroke-dasharray="4 3" opacity=".8" fill="none"/>`
            + `<text class="sch-tag" x="330" y="${schR(y0 + 3)}" fill="#1d857c">稳定面</text>`, problems);
    }
    if (H2 !== null) {
        const y2 = Math.max(62, Math.min(ground - 4, 168 - H2 * 24));
        s += schPart('H2_m', `<path d="M80 ${schR(y2)}H328" stroke="#59809a" stroke-width="1" stroke-dasharray="4 3" opacity=".75" fill="none"/>`
            + `<circle cx="300" cy="${schR(y2)}" r="4" fill="#e2903f" stroke="#fff" stroke-width="1.4"/>`
            + `<text class="sch-tag" x="330" y="${schR(y2 + 3)}" fill="#4c748d">重心</text>`, problems);
    }
    s += `<text class="sch-tag" x="330" y="${schR(yDeck + 3)}" fill="#557f8a">车板</text>`;
    s += `<rect x="${deckL}" y="${schR(yDeck)}" width="${deckR - deckL}" height="8" rx="4" fill="url(#schDeck)" class="s-shape"/>`;
    const wx0 = 96, wx1 = 310;
    const wells = [];
    for (let i = 0; i < n; i++)
        wells.push(n === 1 ? (wx0 + wx1) / 2 : wx0 + i * (wx1 - wx0) / (n - 1));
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
    }
    else {
        for (const wx of wells) {
            wheelSvg += `<path class="s-dim" d="M${schR(wx)} ${schR(yDeck + 8)}V${schR(ground - 12)}"/>`
                + `<path class="s-line" d="M${schR(wx)} ${schR(ground - 12)}V${ground}"/>`;
        }
    }
    s += schPart('n', wheelSvg, problems);
    const legend = [
        { field: 'd_m', text: `车板高 ${schVal(m, 'd_m', 2, ' m')}` },
        { field: 'H0_m', text: `稳定面高 ${schVal(m, 'H0_m', 2, ' m')}` },
        { field: 'H2_m', text: `重心高 ${schVal(m, 'H2_m', 2, ' m')}` },
    ];
    let lx = 20;
    for (const item of legend) {
        s += schPart(item.field, schPill(lx, 190, item.text, { anchor: 'start' }), problems);
        lx += schTextWidth(item.text, 10) + 16 + 6;
    }
    s += `<path class="s-div" d="M20 204H340"/>`;
    // ---- B: rear view ----
    s += schLabel(20, 226, '后视 · 纵列与拼车', 'sch-head');
    const circuitCountN = parseInt(String(m.circuit_count ?? '3').replace(/[^0-9]/g, ''), 10) || 3;
    const explicitTwo = count === 2 && (m.explicit_layout === true || circuitCountN > 3);
    s += schLabel(342, 226, `${count} 纵列${twin ? ' · 横向拼车' : explicitTwo ? ' · 逐悬架编点' : ''}`, 'sch-sub', 'end');
    const cx = 180;
    let gapVals = [], gapFields = [];
    if (twin) {
        gapVals = [schNum(m, 'twin_left_track_m') ?? 1.8, schNum(m, 'twin_clear_gap_m') ?? 0.6, schNum(m, 'twin_right_track_m') ?? 1.8];
        gapFields = ['twin_left_track_m', 'twin_clear_gap_m', 'twin_right_track_m'];
    }
    else if (count === 2) {
        if (explicitTwo) {
            const rawGap = columnGaps(m.column_gaps_m)[0];
            gapVals = [Number.isFinite(rawGap) && rawGap > 0 ? rawGap : 2.0];
            gapFields = ['column_gaps_m'];
        }
        else {
            gapVals = [schNum(m, 'b_m') ?? 2.0];
            gapFields = ['b_m'];
        }
    }
    else {
        const raw = columnGaps(m.column_gaps_m).filter(v => Number.isFinite(v) && v > 0);
        gapVals = raw.length === count - 1 ? raw : Array(count - 1).fill(1.8);
        gapFields = Array(count - 1).fill('column_gaps_m');
    }
    const total = gapVals.reduce((sum, v) => sum + v, 0);
    const px = twin ? Math.min(44, 196 / Math.max(total, 0.1)) : count === 2 ? Math.min(64, 170 / Math.max(total, 0.1)) : Math.min(44, 196 / Math.max(total, 0.1));
    const positions = [];
    let cursor = cx - total * px / 2;
    positions.push(cursor);
    for (const gap of gapVals) {
        cursor += gap * px;
        positions.push(cursor);
    }
    // gap dimension lines
    gapVals.forEach((gap, i) => {
        s += schHRange(positions[i], positions[i + 1], 300);
        const mid = (positions[i] + positions[i + 1]) / 2;
        if (twin) {
            const names = ['左车', '净距', '右车'];
            const cy = i === 1 ? 268 : 287;
            s += schPart(gapFields[i], schPill(mid, cy, `${names[i]} ${gap.toFixed(2)} m`, { fs: 10 }), problems);
        }
        else if (count === 2) {
            if (gapFields[i] === 'column_gaps_m') {
                s += schPart('column_gaps_m', schPill(mid, 286, `纵列间距 ${gap.toFixed(2)} m`, { fs: 10 }), problems);
            }
            else {
                s += schPart('b_m', schPill(mid, 286, `左右列距 ${schVal(m, 'b_m', 2, ' m')}`, { fs: 10 }), problems);
            }
        }
        else {
            s += schPart('column_gaps_m', schPill(mid, 287, `${gap.toFixed(2)} m`, { fs: 10 }), problems);
        }
    });
    // decks
    if (twin && positions.length === 4) {
        const deckSvg = (xa, xb) => `<rect x="${schR(xa - 9)}" y="310" width="${schR(xb - xa + 18)}" height="8" rx="4" fill="url(#schDeck)" class="s-shape"/>`;
        s += `<g class="s-decks">${deckSvg(positions[0], positions[1])}${deckSvg(positions[2], positions[3])}`
            + `<path d="M${schR(positions[1] + 9)} 314H${schR(positions[2] - 9)}" stroke="#de9040" stroke-width="1.4" stroke-dasharray="3 2.5" fill="none"/>`
            + `<circle cx="${schR((positions[1] + positions[2]) / 2)}" cy="314" r="2.6" fill="#e2903f" stroke="#fff" stroke-width="1"/></g>`;
    }
    else {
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
    const stats = [
        { field: 'suspension_limit_kN', text: `单悬架额定 ${schVal(m, 'suspension_limit_kN', 0, ' kN')}` },
        { field: 'Nmax_kN', text: `最大轴载 ${schVal(m, 'Nmax_kN', 0, ' kN')}` },
    ];
    if (m.trailer_outline_enabled === true)
        stats.push({ field: 'trailer_outline_width_m', text: `外廓 ${schVal(m, 'trailer_outline_width_m', 2, ' m')}` });
    let sx = 20;
    for (const item of stats) {
        s += schPart(item.field, schPill(sx, 367, item.text, { anchor: 'start' }), problems);
        sx += schTextWidth(item.text, 10) + 16 + 6;
    }
    const aria = `挂车参数示意：${n} 轴，轴距 ${schVal(m, 'a_m', 2, ' m')}，${count} 纵列${twin ? '，两台车横向拼车' : ''}，每纵列双胎一组`;
    return schFrame(388, s, aria);
}
// ---------------------------------------------------------------------
// ⑤ 挂车受力与变形
// ---------------------------------------------------------------------
function renderBeamSchematic(m, problems) {
    const enabled = m.beam_enabled === true;
    const n = schNum(m, 'n'), a = schNum(m, 'a_m');
    const L = n && a && n * a > 0 ? n * a : 6;
    const x0 = 30, x1 = 330, yB = 142;
    const sx = (x1 - x0) / L;
    if (!enabled) {
        let s = schLabel(20, 29, '纵梁侧视示意', 'sch-title');
        s += schPart('beam_enabled', `<path class="s-dash" d="M${x0} 118H${x1}"/>`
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
    s += schPart('beam_camber_mm', schPill(342, 24, `跨中预拱 ${schVal(m, 'beam_camber_mm', 2, ' mm')}${camber ? '（放大）' : ''}`, { anchor: 'end', cls: 'warm' }), problems);
    const amp = Math.max(-14, Math.min(14, camber * 1.8));
    const pts = [];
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
            s += schPart('beam_cargo_xg_mm', `<path d="M${schR(cxg)} 82V${yB}" stroke="#de9040" stroke-width="1.2" stroke-dasharray="4 3" opacity=".85"/>`
                + `<circle cx="${schR(cxg)}" cy="82" r="9" fill="#f3c68c" opacity=".35"/>`
                + `<circle cx="${schR(cxg)}" cy="82" r="4.5" fill="#e2903f" stroke="#fff" stroke-width="1.6"/>`
                + schPill(px, 82, `货物重心偏移 ${schVal(m, 'beam_cargo_xg_mm', 0, ' mm')}`, { anchor: cxg > 210 ? 'end' : 'start', cls: 'warm' }), problems);
        }
        const extraText = String(m.beam_extra_supports ?? '').trim();
        if (extraText) {
            let brackets = '';
            for (const token of extraText.split(/[,，;；\n]+/)) {
                const pos = compositeNumber(token.split(/[:：]/)[0]);
                if (!Number.isFinite(pos) || pos < 0 || pos > L)
                    continue;
                const bxPos = x0 + pos * sx;
                brackets += `<path d="M${schR(bxPos - 6)} ${yB - 3}L${schR(bxPos)} ${yB - 13}L${schR(bxPos + 6)} ${yB - 3}Z" fill="#fff" stroke="#2b7482" stroke-width="1.1" stroke-linejoin="round"/>`;
            }
            if (brackets)
                s += schPart('beam_extra_supports', brackets, problems);
        }
        const frontAnchor = xF < 86 ? 'start' : xF > 274 ? 'end' : 'middle';
        const frontX = frontAnchor === 'start' ? 20 : frontAnchor === 'end' ? 340 : xF;
        const rearAnchor = xR < 86 ? 'start' : xR > 274 ? 'end' : 'middle';
        const rearX = rearAnchor === 'start' ? 20 : rearAnchor === 'end' ? 340 : xR;
        s += schPart('beam_front_m', `<path d="M${schR(xF - 9)} ${yB - 3}L${schR(xF)} ${yB - 17}L${schR(xF + 9)} ${yB - 3}Z" fill="#b9e0dc" stroke="#2b7482" stroke-width="1.2" stroke-linejoin="round"/>`
            + schPill(frontX, 179, `前货物支点 ${schVal(m, 'beam_front_m', 2, ' m')}`, { fs: 10, anchor: frontAnchor }), problems);
        s += schPart('beam_rear_m', `<path d="M${schR(xR - 9)} ${yB - 3}L${schR(xR)} ${yB - 17}L${schR(xR + 9)} ${yB - 3}Z" fill="#b9e0dc" stroke="#2b7482" stroke-width="1.2" stroke-linejoin="round"/>`
            + schPill(rearX, 179, `后货物支点 ${schVal(m, 'beam_rear_m', 2, ' m')}`, { fs: 10, anchor: rearAnchor }), problems);
    }
    else {
        s += schPart('beam_front_m', `<rect x="112" y="58" width="136" height="46" rx="10" fill="#fff" fill-opacity=".6" stroke="#a9c9cf" stroke-width="1" stroke-dasharray="4 3"/>`
            + schLabel(180, 86, '填写前、后货物支点后显示荷载', 'sch-sub', 'middle'), problems);
    }
    const zones = Array.isArray(m.beam_reinforcements) ? m.beam_reinforcements : [];
    let zoneSvg = '';
    for (const zone of zones) {
        if (!zone || typeof zone !== 'object')
            continue;
        const start = Number(zone.start_m), end = Number(zone.end_m);
        if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start || end > L + 1e-9)
            continue;
        const zx = x0 + start * sx, zw = (end - start) * sx;
        zoneSvg += `<rect x="${schR(zx)}" y="${yB - 5}" width="${schR(Math.max(3, zw))}" height="10" rx="4" fill="#d2ece8" stroke="#1f7a75" stroke-width="1.2"/>`
            + `<rect x="${schR(zx)}" y="${yB - 5}" width="${schR(Math.max(3, zw))}" height="10" rx="4" fill="url(#schHatch)"/>`;
        if (zw > 78)
            zoneSvg += `<text class="sch-halo" x="${schR(zx + zw / 2)}" y="${yB - 10}" text-anchor="middle">分载梁加强段</text>`;
        else if (zw > 38)
            zoneSvg += `<text class="sch-halo" x="${schR(zx + zw / 2)}" y="${yB - 10}" text-anchor="middle">分载梁</text>`;
    }
    if (zoneSvg)
        s += schPart('beam_reinforcements', zoneSvg, problems);
    s += `<path class="s-dash" d="M${x0} ${yB}H${x1}"/>`;
    s += schPart('beam_camber_mm', `<path d="${beamPath}" fill="none" stroke="#d5eef1" stroke-width="9" stroke-linecap="round"/>`
        + `<path d="${beamPath}" fill="none" stroke="#256d7e" stroke-width="5" stroke-linecap="round"/>`, problems);
    s += schHDim(x0, x1, 207, `纵梁全长 ${L.toFixed(2)} m`, 197);
    // limit cards 2 x 2
    const limitDefs = [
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
        s += schPart(field, `<rect x="${cardX}" y="${cardY}" width="154" height="28" rx="8" fill="#fff" stroke="#d5e7e8"/>`
            + `<text class="sch-sub" x="${cardX + 11}" y="${cardY + 11}">${label}</text>`
            + `<text class="sch-cardval" x="${cardX + 11}" y="${cardY + 23}">${text}</text>`, problems);
    });
    // section properties strip
    s += `<rect x="20" y="292" width="320" height="28" rx="8" fill="#f3fbfa" stroke="#d5e7e8"/>`;
    s += schPart('beam_e_mpa', `<path d="M31 298h13v3.4h-4.6v9.2H44v3.4H31v-3.4h4.6v-9.2H31z" fill="#bfe2de" stroke="#2b7482" stroke-width="1"/>`
        + schLabel(54, 310, `弹性模量 ${schVal(m, 'beam_e_mpa', 0, ' MPa')}`, 'sch-cardval'), problems);
    s += schPart('beam_i_mm4', schLabel(182, 310, `惯性矩 ${schBig(schNum(m, 'beam_i_mm4'))} mm⁴`, 'sch-cardval'), problems);
    const aria = `挂车受力与变形示意：梁长 ${L.toFixed(2)} m，前货物支点 ${schVal(m, 'beam_front_m', 2, ' m')}，后货物支点 ${schVal(m, 'beam_rear_m', 2, ' m')}，跨中预拱 ${schVal(m, 'beam_camber_mm', 2, ' mm')}`;
    return schFrame(334, s, aria);
}
// ---------------------------------------------------------------------
// ⑥ 轮胎与储能器（正立横断面 + 两个小坐标图）
// ---------------------------------------------------------------------
function renderTireSchematic(m, problems) {
    const accOn = m.acc_on === true;
    let s = '';
    s += schLabel(20, 29, '轮胎与储能器', 'sch-title');
    s += schLabel(20, 46, '横断面 · 正立示意（不按比例）', 'sch-sub');
    s += schPart('acc_on', schPill(342, 24, accOn ? '储能器 开启' : '储能器 关闭（β2 = 0）', { anchor: 'end', cls: accOn ? 'soft' : 'warm' }), problems);
    // ---- upright cross-section: ground / deck / dual tires / rocker + cylinder / accumulator ----
    const groundY = 236, deckY = 90;
    s += `<ellipse cx="180" cy="${groundY + 3}" rx="152" ry="4" fill="#d9e9ec" opacity=".7"/>`;
    let hatch = `M20 ${groundY}H340`;
    for (let hx = 26; hx <= 334; hx += 12)
        hatch += `M${hx} ${groundY}l-4 6`;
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
    tires += schPill(20, 160, `每悬架轮胎数 ${schVal(m, 'q_tyre', 0, ' 个')}`, { anchor: 'start' });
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
        + schPill(164, 136, `油缸直径 ${schVal(m, 'D_mm', 0, ' mm')}`, { anchor: 'end' });
    s += schPart('D_mm', cyl, problems);
    // hose + accumulator sphere
    let acc = `<path d="M191 116C216 108 240 130 288 130" fill="none" stroke="#3b8b93" stroke-width="2" stroke-linecap="round"/>`
        + `<rect x="287" y="125" width="8" height="10" rx="2" fill="url(#schMetal)" stroke="#236a78" stroke-width="1.2"/>`
        + `<circle cx="309" cy="130" r="15.5" fill="url(#schTank)" stroke="#236a78" stroke-width="1.5"/>`
        + `<path d="M295 135H323" stroke="#6f9ea9" stroke-width="1" opacity=".65" fill="none"/>`
        + `<path d="M298 121a14 14 0 0 1 12-4" fill="none" stroke="#fff" stroke-width="1.6" opacity=".7" stroke-linecap="round"/>`
        + `<rect x="306" y="111" width="6" height="4" rx="1" fill="url(#schMetal)" stroke="#236a78" stroke-width="1"/>`
        + `<text class="sch-sub" x="342" y="112" text-anchor="end">储能器</text>`
        + schPill(342, 160, `气囊初内压 ${schVal(m, 'p0_MPa', 2, ' MPa')}`, { anchor: 'end' });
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
    if (tyreCurve.length)
        sMax = Math.max(1, ...tyreCurve.map(pt => pt[1])) * 1.15;
    else if (kp && kp > 0)
        sMax = Math.max(1e-6, kp * qMax * 1.06);
    const qx = (q) => xL + Math.max(0, Math.min(1, q / qMax)) * (xR - xL);
    const sy = (sv) => yB - Math.max(0, Math.min(1, sv / sMax)) * (yB - yT);
    let plot1 = '';
    if (tyreCurve.length) {
        const pts = tyreCurve.map(pt => `${schR(qx(pt[0]))},${schR(sy(pt[1]))}`);
        plot1 += `<polygon points="${xL},${yB} ${pts.join(' ')} ${xL},${yB}" fill="url(#schArea)" stroke="none"/>`
            + `<polyline points="${pts.join(' ')}" fill="none" stroke="#0d847b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`
            + tyreCurve.map(pt => `<circle cx="${schR(qx(pt[0]))}" cy="${schR(sy(pt[1]))}" r="1.9" fill="#0d847b"/>`).join('');
    }
    else if (kp && kp > 0) {
        const ex = qx(qMax), ey = sy(kp * qMax);
        plot1 += `<polygon points="${xL},${yB} ${schR(ex)},${schR(ey)} ${schR(ex)},${yB}" fill="url(#schArea)" stroke="none"/>`
            + `<path d="M${xL} ${yB}L${schR(ex)} ${schR(ey)}" stroke="#0d847b" stroke-width="1.8" stroke-linecap="round" fill="none"/>`;
    }
    else {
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
        const vx = (p) => px0 + Math.max(0, Math.min(1, p / pMax)) * (px1 - px0);
        const vy = (v) => pyB - Math.max(0, Math.min(1, v / vMax)) * (pyB - pyT);
        let plot2 = '';
        if (pvCurve.length) {
            const pts = pvCurve.map(pt => `${schR(vx(pt[0]))},${schR(vy(pt[1]))}`);
            plot2 += `<polygon points="${px0},${pyB} ${pts.join(' ')} ${px0},${pyB}" fill="url(#schArea)" stroke="none"/>`
                + `<polyline points="${pts.join(' ')}" fill="none" stroke="#0d847b" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>`
                + pvCurve.map(pt => `<circle cx="${schR(vx(pt[0]))}" cy="${schR(vy(pt[1]))}" r="1.9" fill="#0d847b"/>`).join('');
        }
        else if (p0 && p0 > 0 && V0 && V0 > 0) {
            const pts = [];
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
        }
        else {
            plot2 += `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 + 3}" text-anchor="middle">待填写</text>`;
        }
        right += `<path class="s-line" d="M${px0} ${pyT}V${pyB}H${px1}" stroke-width="1" opacity=".65"/>`
            + plot2
            + `<text class="sch-sub" x="${px0}" y="${pyT - 5}">V/L</text>`
            + `<text class="sch-sub" x="${px1}" y="350" text-anchor="end">p/MPa</text>`;
    }
    else {
        right += `<path class="s-line" d="M${px0} ${pyT}V${pyB}H${px1}" stroke-width="1" opacity=".35"/>`
            + `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 - 4}" text-anchor="middle">未启用储能器</text>`
            + `<text class="sch-sub" x="${(px0 + px1) / 2}" y="${(pyT + pyB) / 2 + 12}" text-anchor="middle">β2 = 0</text>`;
    }
    s += schPart(accOn ? 'p0_MPa' : 'acc_on', right, problems);
    // ---- Chinese live value pills ----
    let py = 378;
    const row = (items) => {
        let x = 20;
        for (const [field, text] of items) {
            s += schPart(field, schPill(x, py, text, { anchor: 'start' }), problems);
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
function renderSchematic(page, model, problems) {
    if (page === 1)
        return renderCargoSchematic(model, problems);
    if (page === 2)
        return renderTrailerSchematic(model, problems);
    if (page === 4)
        return renderBeamSchematic(model, problems);
    if (page === 5)
        return renderTireSchematic(model, problems);
    return '';
}
const comparisonChoose = document.querySelector('#comparison-choose');
const comparisonExample = document.querySelector('#comparison-example');
const comparisonFile = document.querySelector('#comparison-file');
const comparisonExport = document.querySelector('#comparison-export');
const comparisonContent = document.querySelector('#comparison-content');
const comparisonStatus = document.querySelector('#comparison-status');
let comparisonRequest = 0;
let comparisonResult = null;
let comparisonLabels = { baseline: '', current: '' };
function setComparisonStatus(message = '', error = false) {
    comparisonStatus.textContent = message;
    comparisonStatus.classList.toggle('error', error);
}
function setComparisonBusy(busy) {
    comparisonChoose.disabled = comparisonExample.disabled = comparisonExport.disabled = busy;
}
function clearComparison() {
    comparisonRequest++;
    comparisonResult = null;
    comparisonContent.replaceChildren();
    comparisonExample.value = '';
    comparisonExport.hidden = true;
    setComparisonBusy(false);
    setComparisonStatus();
}
function comparisonRating(value) {
    return value === '不满足' ? '不合格' : value === '待核' ? '待核定' : value === '满足' ? '合格' : value;
}
function comparisonLabel(row) {
    return row.key === 'failed' ? '不合格项目' : row.key === 'pending' ? '待核定项目' : row.label;
}
function formatComparison(value, digits, signed = false) {
    if (value === null)
        return '—';
    if (typeof value === 'string')
        return esc(professionalText(value));
    const rounded = Number(value.toFixed(digits));
    return (signed && rounded > 0 ? '+' : '') + rounded.toFixed(digits);
}
function exampleProjectName(value) {
    return value === '教材例4-1 · 四托架与纵梁加强' ? '算例 4-1 · 四托架与纵梁加强' : value;
}
function comparisonPracticeTitle(input) {
    return examples.find(example => example.name === input.training_case)?.lesson?.title || '';
}
function renderComparison(data, labels) {
    const plan = (side, heading) => {
        const name = side === 'baseline' ? data.baseline_name : data.current_name;
        const label = labels[side];
        return `<div><small>${heading}</small><strong>${esc(name)}</strong>${label && label !== name ? `<small>${esc(label)}</small>` : ''}</div>`;
    };
    const groups = data.groups.map(group => {
        const rows = group.rows.map(row => {
            const cell = (side) => {
                const value = row[side];
                const fail = value === '不满足' || value === '支承范围外' || value === '超过额定载荷' || value === '回路卸载并超载';
                return `<td${fail ? ' class="comparison-failure"' : ''}>${formatComparison(row.key === 'verdict' ? comparisonRating(value) : value, row.digits)}${row[`${side}_note`] ? `<small class="comparison-cell-note">${esc(row[`${side}_note`])}</small>` : ''}</td>`;
            };
            return `<tr data-comparison-metric="${esc(row.key)}"><th scope="row">${esc(comparisonLabel(row))}${row.unit ? ` / ${esc(row.unit)}` : ''}</th>${cell('baseline')}${cell('current')}<td>${formatComparison(row.delta, row.digits, true)}</td></tr>`;
        });
        return `<div class="comparison-table-wrap"><table class="comparison-table"><caption>${esc(group.title)}</caption><thead><tr><th scope="col">项目</th><th scope="col">基准</th><th scope="col">当前</th><th scope="col">变化</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
    });
    comparisonContent.innerHTML = `<div class="comparison-plans">${plan('baseline', '基准方案')}${plan('current', '当前方案')}</div>
  <p class="comparison-explanation">变化量为当前值减基准值，百分数之差按百分点读取。横线表示该项无有效结果或无可比差值。</p>
  ${data.notices.map(message => `<p class="comparison-notice">${esc(message)}</p>`).join('')}${groups.join('')}`;
}
async function chooseComparison(load) {
    if (!editor.resultModel || comparisonChoose.disabled)
        return;
    const snapshot = editor.resultModel, calculation = editor.revision, request = ++comparisonRequest;
    const active = () => request === comparisonRequest && editor.revision === calculation;
    const source = comparisonPracticeTitle(snapshot) || editor.projectLocation?.name || '';
    const label = [source, editor.changed ? '含未保存修改' : ''].filter(Boolean).join(' · ');
    setComparisonBusy(true);
    setComparisonStatus();
    try {
        const reference = await load();
        if (!reference || !active())
            return;
        setComparisonStatus('正在复算基准方案…');
        const response = await fetch('/api/compare', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ baseline: reference.model, current: snapshot }) });
        const data = await response.json();
        if (!active())
            return;
        if (!response.ok)
            throw Error(friendlyError(data.error || '无法比较这两份方案。'));
        const displayName = (name, input) => name === '示例' ? comparisonPracticeTitle(input) || name : name;
        comparisonResult = { ...data, baseline_name: displayName(data.baseline_name, reference.model),
            current_name: displayName(data.current_name, snapshot) };
        comparisonLabels = { baseline: reference.name, current: label };
        renderComparison(comparisonResult, comparisonLabels);
        comparisonExport.hidden = false;
        setComparisonStatus();
    }
    catch (error) {
        if (active())
            setComparisonStatus(error instanceof TypeError ? '无法连接计算服务，请重试。' : String(error.message || error), true);
    }
    finally {
        if (active())
            setComparisonBusy(false);
    }
}
comparisonChoose.onclick = () => {
    const api = desktopProjects();
    if (!api?.choose_reference_model) {
        comparisonFile.click();
        return;
    }
    void chooseComparison(async () => {
        const selected = await api.choose_reference_model();
        if (selected && 'error' in selected)
            throw Error(selected.error);
        return selected;
    });
};
comparisonFile.onchange = () => {
    const file = comparisonFile.files?.[0];
    comparisonFile.value = '';
    if (file)
        void chooseComparison(async () => ({ name: file.name, model: await WorkbenchApi.readProject(file) }));
};
comparisonExample.onchange = () => {
    const example = examples.find(item => item.name === comparisonExample.value);
    comparisonExample.value = '';
    if (example)
        void chooseComparison(async () => ({ name: example.lesson?.title || example.name, model: example.model }));
};
comparisonExport.onclick = async () => {
    if (!comparisonResult || comparisonExport.disabled)
        return;
    const compared = comparisonResult, request = comparisonRequest;
    const csvValue = (value) => {
        if (value === null)
            return '';
        if (typeof value === 'number')
            return String(value);
        const literal = /^[\s\u0000-\u001f]*[=+\-@＝＋－＠]/.test(value) || /^[\t\r\n]/.test(value) ? "'" + value : value;
        return '"' + literal.replace(/"/g, '""') + '"';
    };
    const rows = [['基准方案', compared.baseline_name, comparisonLabels.baseline],
        ['当前方案', compared.current_name, comparisonLabels.current], ['变化量为当前值减基准值，百分数之差按百分点读取。'],
        ...compared.notices.map(message => [message]), ['分组', '项目', '单位', '基准', '基准工况', '当前', '当前工况', '变化']];
    for (const group of compared.groups)
        for (const row of group.rows)
            rows.push([group.title, comparisonLabel(row), row.unit, row.key === 'verdict' ? comparisonRating(row.baseline) : row.baseline, row.baseline_note, row.key === 'verdict' ? comparisonRating(row.current) : row.current, row.current_note, row.delta]);
    setComparisonBusy(true);
    try {
        const blob = new Blob(['\ufeff', rows.map(row => row.map(csvValue).join(',')).join('\r\n') + '\r\n'], { type: 'text/csv;charset=utf-8' });
        const status = await saveExport(blob, projectFileStem(editor.resultModel) + '-方案对比.csv');
        if (request === comparisonRequest)
            setComparisonStatus(status);
    }
    catch (error) {
        if (request === comparisonRequest)
            setComparisonStatus('导出失败，' + String(error.message || error), true);
    }
    finally {
        if (request === comparisonRequest)
            setComparisonBusy(false);
    }
};
function calculationBasisHTML(basis) {
    if (!basis)
        return '';
    const values = { ...basis.parameters, beta1_mode: basis.beta1_mode, eval_boundary: basis.eval_boundary };
    const lines = [
        [basis.layout, '求解器 ' + basis.solver_version, '横坡分级 ' + basis.beta1_mode, '评价边界 ' + basis.eval_boundary].join(' · '),
        ['k1', 'k2', 'kc'].map(key => key + '=' + values[key]).join('，')
    ];
    if (basis.original_k1 != null)
        lines.push('原模型 k1=' + basis.original_k1 + '，本次按 k1=' + values['k1'] + ' 复算。');
    if (basis.defaults.length)
        lines.push('采用缺省值　' + basis.defaults.map(key => key + '=' + values[key]).join('，'));
    if (Object.keys(basis.curves).length)
        lines.push('实测曲线替代　' + Object.entries(basis.curves).map(([k, v]) => k + ' → ' + v).join('，'));
    return '<div class="process-step" data-calculation-basis><strong>计算版本与参数来源</strong>' +
        lines.map(line => '<div>' + esc(professionalText(line)) + '</div>').join('') + '</div>';
}
function renderProcess(steps, basis) {
    const groups = {};
    for (const step of steps) {
        const name = step.block || '其他';
        (groups[name] || (groups[name] = [])).push(step);
    }
    $('#process-content').innerHTML = calculationBasisHTML(basis) + Object.entries(groups).map(([name, items], i) => `<details class="process-group" ${i === 0 ? 'open' : ''}><summary>${esc(professionalText(name))} <span>（${items.length} 项）</span></summary><div class="process-list">${items.map(s => `<div class="process-step"><strong>${esc(professionalText(plainTitle(s.title)))}</strong>${s.formula ? `<div class="process-row"><span>计算公式</span><span>${esc(professionalText(s.formula))}</span></div>` : ''}${s.substituted ? `<div class="process-row"><span>数值代入</span><span>${esc(professionalText(s.substituted))}</span></div>` : ''}${s.value !== null ? `<div class="process-row value"><span>计算结果</span><span>${esc(s.value)} ${esc(s.unit)}</span></div>` : ''}${s.note ? `<div class="process-row"><span>说明</span><span>${esc(professionalText(s.note))}</span></div>` : ''}</div>`).join('')}</div></details>`).join('');
}
const $ = (s) => document.querySelector(s);
// Presentation aliases only: historical model enum values and calculation data stay unchanged.
function professionalText(value) {
    let display = String(value ?? '');
    for (const [previous, current] of [["风力作用高度超过教材查表范围，估算沿用最高档，请复核输入风力。", "侧风作用点高度超出历史参考系数表范围。估算沿用表内最高一档，请另行核实设计侧风。"], ["两方案的支承求解方法或教材计算口径不同，结果分别列示。", "两方案的支承求解方法或计算口径不同，结果分别列示。"], ["按教材风级估算", "按风级系数估算"], ["教材标准三点", "标准三点支承"], ["教材稳定性等级", "参考横向稳定性等级"], ["教材几何稳定角", "参考方法几何稳定角"], ["教材塌点校核", "参考方法塌点校核"], ["教材线性模型", "参考线性模型"], ["教材横向分级", "参考方法的横向分级"], ["教材横向指标", "参考方法的横向分级指标"], ["教材分级下限", "参考方法的横向分级下限"], ["教材计算口径", "参考计算口径"], ["原书口径", "历史参考口径"], ["原书表", "参考资料表"], ["教材表", "参考资料表"], ["原程序", "历史软件"], ["旧软件", "历史软件"], ["原书", "参考资料"], ["教材", "参考资料"]])
        display = display.split(previous).join(current);
    return display;
}
const FIXED_K1 = Number(document.documentElement.dataset.k1);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fields = [
    { title: '工程信息', desc: '填写项目名称和编制信息。', fields: [['case_name', '项目名称', 'text'], ['case_section', '运输路段', 'text'], ['case_date', '编制日期', 'date'], ['case_author', '编制人', 'text']] },
    { title: '货物参数', desc: '按货物资料填写尺寸、质量和重心。', fields: [['m1_t', '货物质量', 't'], ['cargo_L', '货物长度', 'm'], ['cargo_W', '货物宽度', 'm'], ['cargo_H', '货物高度 / 直径', 'm'], ['hg_m', '货物重心高出车板', 'm', '从车板上表面到货物重心的垂直距离'], ['shape', '货物截面形状', 'select', ['矩形（箱体、变压器等）', '圆形截面（化工反应器、油罐等）']]] },
    { title: '挂车参数', desc: '按车辆说明书填写；不确定时联系车辆提供方。', fields: [['column_count', '悬架纵列数', 'select', ['2纵列', '3纵列', '4纵列'], '三、四纵列自动逐悬架编点；二纵列可在「支承与编点」开启逐悬架自选编点。'], ['m2_t', '挂车质量', 't'], ['d_m', '车板上表面离地高度', 'm'], ['H2_m', '挂车重心离地高度', 'm'], ['H0_m', '稳定面离地高度', 'm'], ['n', '挂车轴数', '轴'], ['a_m', '相邻轴距', 'm'], ['b_m', '左右纵列距', 'm'], ['column_gaps_m', '相邻纵列间距', 'text', '从左到右逐段填写，单位 m，用逗号隔开。'], ['suspension_limit_kN', '单悬架额定载荷', 'kN', '采用该布置和工况下厂家给出的单悬架允许载荷。'], ['Nmax_kN', '允许最大轴载', 'kN'], ['D_mm', '液压缸柱塞直径', 'mm'], ['hyd_c', '油压与支承力关系：常数项', 'kN'], ['hyd_lambda', '油压与支承力关系：系数', 'kN/MPa'], ['dmin_m', '无负荷时挂车最低高度', 'm'], ['s_tyre_m', '轮胎最大下沉量', 'm']] },
    { title: '支承与编点', desc: '按实际油路选择编点；两组轴数之和应等于总轴数。', fields: [['explicit_layout', '逐悬架自选编点', 'bool', '与三、四纵列相同：开启后逐格选择 A/B/C 回路或停用悬架（四回路为 A–D）；关闭时按一点组/两点组轴数计算。'], ['mode', '编点方式', 'select', ['三点·一点在前两点在后', '三点·两点在前一点在后']], ['n1', '一点组轴数', '轴'], ['n2', '两点组轴数', '轴'], ['xg_mm', '重心纵向偏移', 'mm', '以挂车轴线中点为零，向前为正。'], ['yg_mm', '重心横向偏移', 'mm', '当前计算方法仅支持重心位于横向中心，请填写 0。'], ['suspension_grid', '悬架布置', 'grid'], ['manual', '手工输入合力位置', 'bool'], ...['xA', 'yA', 'xB', 'yB', 'xC', 'yC'].map(x => ['mp_' + x, '合力位置 ' + ({ 'xA': 'A点纵向', 'yA': 'A点横向', 'xB': 'B点纵向', 'yB': 'B点横向', 'xC': 'C点纵向', 'yC': 'C点横向' }[x]), 'mm', '以挂车轴线中点为原点；纵向向前、横向向右为正。'])] },
    { title: '挂车受力与变形', desc: '填写最前和最后的货物支点。中间托架、预拱和加强段可选。', fields: [['beam_enabled', '挂车受力与变形计算', 'bool'], ['beam_front_m', '前货物支点位置', 'm', '从前端横梁向后测量；车架计算长度为轴数乘轴距。'], ['beam_rear_m', '后货物支点位置', 'm', '从前端横梁向后测量。'], ['beam_cargo_xg_mm', '货物重心纵向偏移', 'mm', '以挂车轴线中点为零，向前为正；请单独核对货物重心。'], ['beam_e_mpa', '弹性模量', 'MPa'], ['beam_i_mm4', '整车纵梁总惯性矩', 'mm⁴', '填写参与共同受力纵梁的总惯性矩，不能直接填单根梁数据。'], ['beam_extra_supports', '中间托架', 'text', '填距前端的距离，单位 m。若有底面高差，格式为 位置:高差（mm），如 13:0，17:5。正高差增大间隙。'], ['beam_camber_mm', '跨中预拱', 'mm', '选填。两端为零，向上为正，沿梁长按抛物线分布。'], ['beam_reinforcements', '纵梁加强区', 'beam-zones'], ['beam_positive_limit', '允许正弯矩', 'kN·m', '可留空；留空时只计算，不作限值判定。'], ['beam_negative_limit', '允许负弯矩', 'kN·m', '填写允许负弯矩的绝对值；可留空。'], ['beam_shear_limit', '允许剪力', 'kN', '可留空。'], ['beam_deflection_limit', '允许变形', 'mm', '可留空。']] },
    { title: '轮胎与储能器', desc: '按实际轮胎和储能器参数填写。', fields: [['q_tyre', '单个悬架轮胎数', '个'], ['Kp_mm_per_kN', '轮胎荷载与下沉量的斜率', 'mm/kN'], ['tyre_rated_kN', '轮胎额定荷载', 'kN'], ['acc_on', '液压储能器', 'bool'], ['p0_MPa', '气囊初内压', 'MPa'], ['V0_L', '储能器容积', 'L'], ['i_acc', '共用储能器的悬架数', '个']] },
    { title: '制动与风载', desc: '按车辆和线路条件填写。', fields: [['Mj_kNm', '车轮制动力矩', 'kN·m'], ['mu_road', '道路附着系数', ''], ['r_m', '车轮动力半径', 'm'], ['wind_level', '风力等级', 'select', Array.from({ length: 10 }, (_, i) => (i + 3) + '级')], ['terrain', '地面粗糙度类别', 'select', ['A', 'B', 'C', 'D'], 'A：海岸、沙漠；B：乡村、郊区；C：密集建筑市区；D：高层密集市区']] },
    { title: '道路与计算口径', desc: '填写路线坡度和安全系数，选择计算口径。', fields: [['tan_gamma_pct', '道路纵坡', '%'], ['tan_alpha_pct', '道路横坡', '%'], ['eps_pct', '两侧装载压力误差', '%'], ['k1', '倾覆安全系数', ''], ['k2', '悬架超载安全系数', ''], ['kc', '车辆荷载系数', ''], ['beta1_mode', '轮胎变形角取值口径', 'select', ['原书口径', '严格口径']], ['eval_boundary', '评价边界口径', 'select', ['原书口径', '严格口径']], ['route_sections', '路段工况', 'route-section-list']] }
];
const guidance = [
    ['建立项目记录', '填写项目名称，便于保存和查找。', ['项目名称会用于模型和导出文件命名。', '路段、日期和编制人可帮助查找与复核。']],
    ['核对货物资料', '数据可从设备图纸或货主处取得。', ['货物质量不包含挂车质量。', '重心高度从车板上表面向上测量。']],
    ['核对车辆资料', '数据以车辆说明书为准。', ['轴数指轴线数；轴距指相邻轴线的距离。', '单位已标在每个输入项旁。']],
    ['确定液压编点', '向车辆操作人员确认实际油路连接。', ['一点组和两点组的轴数之和应等于总轴数。', '纵向偏移以车组中点为零，向前为正。']],
    ['计算车架受力', '有车架刚度和支点资料时启用。', ['两个支点位置从前端横梁向后测量。', '允许值留空时，软件只计算，不判定是否满足。']],
    ['填写轮胎和储能器', '轮胎和储能器参数影响车体倾斜。', ['请按车辆的实际配置选择是否启用储能器。', '有关轮胎和储能器的数据可向车辆提供方索取。']],
    ['确认运输环境', '根据线路和车辆资料填写。', ['风力等级按本次校核条件选择。', '地面类别说明可在选项下方查看。']],
    ['检查路线与口径', '按勘测资料和运输方案填写。', ['坡度按百分数填写，例如 5% 填 5。', '所有参数确认后，点击“开始计算。']]
];
const explicitOnly = new Set(['column_gaps_m', 'suspension_limit_kN', 'suspension_grid', 'circuit_count', 'circuit_suspension_limits_kN']);
const mechanicalStopFields = new Set(['collapse_gap_mm', 'collapse_stop_limit_kN', 'collapse_stop_grid', 'collapse_stop_properties']);
const caseDocumentFields = [
    ['case_revision', '方案编号与版次', 'text', '如 WY-024 Rev.2'],
    ['case_cargo_source', '货物资料', 'text', '填写图号、版次或称重单编号。'],
    ['vehicle_name', '挂车型号与配置', 'text', '填写车型或在车辆参数库套用配置。'],
    ['case_vehicle_source', '车辆与限值资料', 'text', '填写车型、厂家限载表或实测记录编号。'],
    ['case_road_source', '道路勘测资料', 'text', '填写勘测记录名称、编号或日期。'],
];
const caseDocumentKeys = new Set(caseDocumentFields.map(([key]) => key));
const caseDocumentLength = 160;
fields[0].fields.push(...caseDocumentFields);
const trailerOutlineFields = [
    ['trailer_front_overhang_m', '首轴至车头外缘', 'm'],
    ['trailer_rear_overhang_m', '末轴至车尾外缘', 'm'],
    ['trailer_outline_width_m', '挂车外廓宽度', 'm', '外框按纵列中线左右对称绘制。'],
];
const trailerOutlineKeys = new Set(trailerOutlineFields.map(field => field[0]));
fields[2].fields.push(['trailer_outline_enabled', '实测挂车外廓', 'bool', '选填。用于编点和失压图纸。'], ...trailerOutlineFields);
const twinFields = [
    ['twin_left_track_m', '左车纵列距', 'm', '左侧两纵列的中心距。'],
    ['twin_right_track_m', '右车纵列距', 'm', '右侧两纵列的中心距。'],
    ['twin_clear_gap_m', '两车之间净距', 'm', '第 2 纵列与第 3 纵列中心线之间的净距。'],
    ['twin_coupling_vertical_kN_mm', '车组连接竖向刚度', 'kN/mm', '两台车连接梁/销轴的等效竖向剪切刚度。'],
    ['twin_coupling_roll_kNm_per_deg', '车组连接相对扭转刚度', 'kN·m/°', '约束两车相对扭转的等效刚度。'],
    ['twin_deck_height_mm', '两车车板高差', 'mm', '右车高于左车填正值；按连接预变形处理。'],
    ['twin_load_share_left', '左车荷载分配比例', '', '0~1，留空按 0.5。'],
    ['twin_traction_force_kN', '牵引连接力', 'kN', '仅记录；当前横坡分级不计入其横向倾覆矩。'],
    ['hydraulic_interconnects', '阀组互联 / 交叉接管', 'text', '选填；同压力组回路用逗号或短横线连接，多组用分号，如 A-D;B-E。留空为各自独立。'],
];
const twinFieldKeys = new Set(twinFields.map(f => f[0]));
fields[2].fields.push(['twin_trailer_enabled', '两台两纵列横向拼车', 'bool', '启用后按 4 纵列、每台车 3 个独立回路（共 6 回路）建模。'], ...twinFields.filter(f => f[0] !== 'hydraulic_interconnects'));
const suspensionField = fields[3].fields.findIndex(f => f[0] === 'suspension_grid');
fields[3].fields.splice(suspensionField, 0, ['circuit_count', '独立液压回路数', 'select', ['3回路', '4回路', '6回路'],
    '按油路是否独立确定回路数。横向拼车选 6 回路（每台两纵列车 3 个独立回路）。']);
fields[3].fields.push(['circuit_springs', '多回路刚度与支承高度', 'springs'], ['circuit_suspension_limits_kN', '分回路填写额定载荷', 'circuit-ratings'], ['hydraulic_interconnects', '阀组互联 / 交叉接管', 'text', '选填；同压力组回路用逗号或短横线连接，多组用分号，如 A-D;B-E。留空为各自独立。'], ['collapse_enabled', '塌点机械限位', 'bool', '取得失压后机械限位下沉量时启用。'], ['collapse_gap_mm', '统一限位下沉量', 'mm', '仅当各启用悬架的下沉量相同，或已在下表逐一标出例外时填写。'], ['collapse_stop_limit_kN', '默认限位允许载荷', 'kN', '填写厂家给出的单处限位承载值。不同位置的值可在下方单独填写。'], ['collapse_stop_stiffness_kN_mm', '默认限位等效刚度', 'kN/mm', '用于完全失压后的计算。不同位置的刚度可在下方单独填写。'], ['collapse_stop_grid', '逐悬架限位下沉量', 'stop-grid'], ['collapse_stop_properties', '分位置填写限位参数', 'stop-properties']);
const accumulatorKeys = new Set(['D_mm', 'hyd_c', 'hyd_lambda', 'p0_MPa', 'V0_L', 'i_acc']);
const cylinderFields = fields[2].fields.filter(f => accumulatorKeys.has(f[0]));
fields[2].fields = fields[2].fields.filter(f => !accumulatorKeys.has(f[0]));
fields[5].fields.push(...cylinderFields);
fields[5].fields.push(['tyre_curve', '实测轮胎负荷—下沉曲线', 'text', '选填；按“负荷kN:下沉量mm”填写，逗号分隔，如 0:0,10:14,20:27。填写后替代线性 Kp。'], ['hydraulic_pressure_curve', '实测悬架荷载—油压曲线', 'text', '选填；按“单悬架荷载kN:油压MPa”填写，如 0:0,50:10。填写后替代 Q=c+λp。'], ['accumulator_pv_curve', '实测储能器 p-V 曲线', 'text', '选填；按“油压MPa:容积L”填写，如 3:1.0,10:0.3。填写后替代 p0·V0/p。']);
const calibrationKeys = new Set(['tyre_curve', 'hydraulic_pressure_curve', 'accumulator_pv_curve']);
const conventionalOnly = new Set(['cargo_L', 'cargo_W', 'cargo_H', 'shape', 'b_m', 'Nmax_kN', 'D_mm', 'hyd_c', 'hyd_lambda', 'dmin_m', 's_tyre_m',
    'mode', 'n1', 'n2', 'manual', 'eps_pct', 'k1', 'k2', 'kc', 'beta1_mode', 'eval_boundary',
    ...fields[5].fields.map(f => f[0]), ...fields[6].fields.map(f => f[0])]);
const explicitGradingKeys = new Set(['cargo_L', 'cargo_W', 'cargo_H', 'shape', 'eps_pct', 'k1', 'k2', 'kc', 'beta1_mode', 'eval_boundary',
    'q_tyre', 'Kp_mm_per_kN', 'tyre_rated_kN', 'acc_on', 'p0_MPa', 'V0_L', 'i_acc', 'D_mm', 'hyd_c', 'hyd_lambda',
    'tyre_curve', 'hydraulic_pressure_curve', 'accumulator_pv_curve', 'twin_trailer_enabled', ...twinFieldKeys]);
const windMethods = ['无侧风', '输入侧向合力', '按教材风级估算'];
const routeFields = [
    ['route_loads_enabled', '坡面力学校核', 'bool', '按当前道路坡度计算制动和两侧来风。'],
    ['route_brake_mps2', '制动减速度', 'm/s²', '按已知工况填值。惯性力指向车头填正值，指向车尾填负值，未制动填 0。'],
    ['route_adhesion', '道路附着系数', '', '按路面与轮胎条件填写。留空时显示附着需求。'],
    ['route_wind_mode', '侧风取值方式', 'select', windMethods],
    ['route_wind_kN', '侧风合力', 'kN', '填写坡面横向的设计风力大小，软件分别核算两个方向。'],
    ['route_wind_height_m', '风力作用点高出稳定面', 'm', '从稳定面量到侧向风力作用中心。'],
    ['route_wind_area_m2', '侧向迎风面积', 'm²'],
    ['route_wind_shape', '迎风截面形状', 'select', fields[1].fields.find(f => f[0] === 'shape')[3]],
    ['route_wind_level', '风力等级', 'select', Array.from({ length: 10 }, (_, i) => (i + 3) + '级')],
    ['route_wind_terrain', '风载地面类别', 'select', ['A', 'B', 'C', 'D'], 'A 海岸、沙漠 · B 乡村、郊区 · C 密集建筑市区 · D 高层密集市区'],
];
fields[6].fields.push(...routeFields);
const routeKeys = new Set(routeFields.map(f => f[0]));
const windTableKeys = new Set(['route_wind_area_m2', 'route_wind_shape', 'route_wind_level', 'route_wind_terrain']);
// No DOM, dialog or transport access. Each window owns one independent session.
class WorkbenchSession {
    constructor() {
        this.input = Object.freeze({});
        this.documentStart = 0;
        this.calculation = null;
        this.generation = 0;
        this.edits = 0;
        this.navigation = 0;
        this.dirty = false;
        this.location = null;
        this.busy = false;
        this.axleCountPending = false;
    }
    get model() { return this.input; }
    get result() { return this.calculation?.response ?? null; }
    get resultModel() { return this.calculation?.snapshot ?? null; }
    get revision() { return this.generation; }
    get editVersion() { return this.edits; }
    get navigationId() { return this.navigation; }
    get changed() { return this.dirty; }
    get projectLocation() { return this.location; }
    get projectBusy() { return this.busy; }
    own(input) {
        function freeze(value) {
            if (value && typeof value === 'object' && !Object.isFrozen(value)) {
                Object.freeze(value);
                Object.values(value).forEach(freeze);
            }
        }
        const copy = structuredClone(input);
        freeze(copy);
        return copy;
    }
    replaceModel(input, location = null, edited = false) {
        this.input = this.own(input);
        this.location = location && Object.freeze({ ...location });
        this.axleCountPending = false;
        this.invalidate(edited);
        if (this.documentStart || this.navigation)
            this.navigation++;
        this.documentStart = this.edits;
    }
    edit(input) {
        this.input = this.own(input);
        this.invalidate(true);
    }
    nextNavigation() { return ++this.navigation; }
    beginCalculation() { return ++this.generation; }
    acceptCalculation(revision, snapshot, response) {
        if (revision !== this.generation)
            return false;
        this.calculation = { snapshot, response };
        return true;
    }
    invalidate(edited) {
        this.generation++;
        this.edits++;
        this.dirty = edited;
        this.calculation = null;
        this.onChange?.();
    }
    saved(location, observed, coefficient) {
        if (observed < this.documentStart)
            return;
        this.location = Object.freeze({ ...location });
        if (observed === this.edits) {
            this.input = Object.freeze({ ...this.input, k1: coefficient });
            this.dirty = false;
        }
    }
    async projectAction(work) {
        if (this.busy)
            return;
        this.busy = true;
        try {
            await work();
        }
        finally {
            this.busy = false;
        }
    }
}
class DrawingCache {
    constructor(objects) {
        this.objects = objects;
        this.generation = 0;
        this.urls = new Map();
        this.pending = new Map();
    }
    get token() { return this.generation; }
    get pendingCount() { return this.pending.size; }
    get(key) { return this.urls.get(key); }
    clear() {
        this.generation++;
        this.urls.forEach(url => this.objects.revokeObjectURL(url));
        this.urls.clear();
        this.pending.clear();
    }
    async load(key, token, request) {
        if (token !== this.generation)
            return;
        const cached = this.get(key);
        if (cached)
            return cached;
        const promise = this.pending.get(key) ?? request();
        this.pending.set(key, promise);
        try {
            const blob = await promise;
            if (token !== this.generation)
                return;
            const url = this.get(key) ?? this.objects.createObjectURL(blob);
            this.urls.set(key, url);
            return url;
        }
        finally {
            if (this.pending.get(key) === promise)
                this.pending.delete(key);
        }
    }
}
const editor = new WorkbenchSession();
const drawingCache = new DrawingCache(URL);
let examples = [], page = 0;
let invalidKeys = new Set();
let inputIssuesRequested = false;
let overviewMode = false;
let checkTimer;
let checkRequest = 0;
function applyEdit(next) {
    editor.edit(next);
    refreshModelView();
}
function refreshModelView() {
    clearDrawings();
    if (inputIssuesRequested)
        paintInputIssues(collectInputIssues());
    $('#input-error').hidden = true;
    $('#status').textContent = '参数已修改';
    $('#status').className = 'status';
    $('#result').innerHTML = '<div class="empty-icon">↗</div><h3>参数已修改</h3><p>请重新计算，以查看与当前参数对应的结果。</p>';
    paintProjectState();
    if (editor.changed)
        scheduleRecovery();
    updateStepStates();
    scheduleCheck();
}
function routeFieldVisible(key) {
    if (!explicitLayout())
        return false;
    if (key === 'route_loads_enabled')
        return true;
    if (!editor.model.route_loads_enabled)
        return false;
    if (key === 'route_wind_kN')
        return editor.model.route_wind_mode === windMethods[1];
    if (key === 'route_wind_height_m')
        return windMethods.slice(1).includes(editor.model.route_wind_mode);
    if (windTableKeys.has(key))
        return editor.model.route_wind_mode === windMethods[2];
    return true;
}
function columnCount() { return Number(String(editor.model.column_count ?? '2').replace('纵列', '')); }
function fourCircuits() { return editor.model.circuit_count === '4回路'; }
function sixCircuits() { return editor.model.circuit_count === '6回路' || editor.model.twin_trailer_enabled === true; }
function usableCircuits() { return sixCircuits() ? 'ABCDEF' : fourCircuits() ? 'ABCD' : 'ABC'; }
function explicitLayout() { return columnCount() > 2 || editor.model.explicit_layout === true || fourCircuits() || sixCircuits() || editor.model.twin_trailer_enabled === true; }
function availablePages() { return fields.map((_, i) => i).filter(i => visibleFields(fields[i]).length > 0); }
function layoutSize(input = editor.model) {
    const axles = Number(input.n), columns = Number(String(input.column_count ?? '2').replace('纵列', ''));
    if (Number.isInteger(axles) && axles >= 2 && axles <= 80 && [2, 3, 4].includes(columns))
        return { axles, columns };
}
function alignLayoutRows(input) {
    const size = layoutSize(input);
    if (!size)
        return;
    const { axles, columns } = size;
    const grid = input.suspension_grid, stops = input.collapse_stop_grid;
    if (Array.isArray(grid))
        input.suspension_grid = Array.from({ length: axles }, (_, i) => (typeof grid[i] === 'string' ? grid[i].slice(0, columns) : '').padEnd(columns, '?'));
    if (Array.isArray(stops) && stops.length)
        input.collapse_stop_grid = Array.from({ length: axles }, (_, i) => Array.from({ length: columns }, (_, j) => stops[i]?.[j] ?? null));
    if (Array.isArray(input.collapse_stop_properties))
        input.collapse_stop_properties = input.collapse_stop_properties.filter(row => row?.axle === undefined || row?.column === undefined || row.axle <= axles && row.column <= columns);
}
function commitAxleCount() {
    if (!editor.axleCountPending)
        return;
    editor.axleCountPending = false;
    const next = { ...editor.model };
    alignLayoutRows(next);
    applyEdit(next);
}
function firstUnassignedSuspension() {
    const size = layoutSize(), allowed = usableCircuits() + '-';
    if (!size)
        return;
    for (let axle = 0; axle < size.axles; axle++)
        for (let column = 0; column < size.columns; column++) {
            const circuit = editor.model.suspension_grid?.[axle]?.[column];
            if (typeof circuit !== 'string' || circuit.length !== 1 || !allowed.includes(circuit))
                return { axle, column };
        }
}
const MODEL_FORMAT = 'wenxing-stability-model', MODEL_VERSION = 6;
const legacyProjectKeys = ['case_name', 'case_section', 'case_date', 'case_author', 'm1_t', 'm2_t', 'n', 'column_count'];
function todayISO() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }
// 新建模型只预置"结构性"选项，工程数值一律留空，避免误用示例数值直接计算。
const gradingDisplayDefaults = {
    acc_on: false, beta1_mode: '严格口径', eval_boundary: '原书口径'
};
function fieldValue(key) {
    if (key === 'yg_mm' && standardInput(editor.model))
        return standardOffset(editor.model.yg_mm);
    if (key === 'acc_on' && standardInput(editor.model))
        return editor.model.acc_on;
    return key in editor.model ? editor.model[key] : gradingDisplayDefaults[key];
}
function blankModel() {
    return { format: MODEL_FORMAT, schema_version: MODEL_VERSION, case_date: todayISO(), k1: FIXED_K1,
        column_count: '2纵列', mode: '三点·一点在前两点在后', shape: '矩形（箱体、变压器等）',
        manual: false, beam_enabled: false, ...gradingDisplayDefaults };
}
// Python float accepts Unicode White_Space (including NEL), but not a BOM.
function trimDecimal(value) {
    return value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, '');
}
const decimalZeros = document.documentElement.dataset.decimalZeros.split(',').map(Number);
// Match finite decimal inputs accepted by Python float(), excluding JS radix literals.
function importedDecimal(value) {
    if (typeof value === 'number')
        return Number.isFinite(value) ? value : undefined;
    if (typeof value !== 'string')
        return;
    const decimal = trimDecimal(value).replace(/[^\x00-\x7f]/gu, digit => {
        const code = digit.codePointAt(0);
        const zero = decimalZeros.find(start => code >= start && code < start + 10);
        return zero === undefined ? digit : String(code - zero);
    }).replace(/(?<=\d)_(?=\d)/g, '');
    if (/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(decimal) && Number.isFinite(Number(decimal)))
        return decimal.replace(/^\+/, '').replace(/\.(?=e|$)/i, '');
}
// Only transform declared numeric cells. Preserve names, curve text, inherited
// values and application-specific markers such as "-" in the stop grid.
const nonNumericControls = new Set(['text', 'date', 'bool', 'select', 'grid', 'stop-grid', 'stop-properties',
    'springs', 'circuit-ratings', 'route-section-list', 'beam-zones']);
const scalarFields = fields.flatMap(group => group.fields.filter(([, , type]) => !nonNumericControls.has(type)));
function prepareCells(row, keys) {
    if (!row || typeof row !== 'object')
        return;
    for (const key of keys) {
        if (typeof row[key] === 'string')
            row[key] = importedDecimal(row[key]) ?? row[key];
    }
}
function prepareNumericFields(m) {
    prepareCells(m, scalarFields.map(([key]) => key));
    prepareCells(m, ['beam_reinforcement_front_m', 'beam_reinforcement_rear_m', 'beam_reinforcement_ei']);
    prepareCells(m.circuit_suspension_limits_kN, [...'ABCDEF']);
    for (const group of 'ABCDEF')
        prepareCells(m.circuit_springs?.[group], ['stiffness_kN_mm', 'rest_offset_mm']);
    if (Array.isArray(m.collapse_stop_grid)) {
        for (const row of m.collapse_stop_grid)
            if (Array.isArray(row))
                prepareCells(row, Object.keys(row));
    }
    if (Array.isArray(m.collapse_stop_properties)) {
        for (const row of m.collapse_stop_properties)
            prepareCells(row, ['limit_kN', 'stiffness_kN_mm']);
    }
    if (Array.isArray(m.beam_reinforcements)) {
        for (const row of m.beam_reinforcements)
            prepareCells(row, beamZoneFields.map(([key]) => key));
    }
    if (Array.isArray(m.route_sections)) {
        for (const row of m.route_sections)
            prepareCells(row, routeSectionFields.map(([key]) => key));
    }
    for (const key of ['wind_level', 'route_wind_level']) {
        const value = m[key];
        if (typeof value !== 'string' && typeof value !== 'number')
            continue;
        // Route loads only accept one or two ASCII digits, unlike the main wind table.
        const level = key === 'wind_level' ? importedDecimal(trimDecimal(String(value)).replace(/级$/, '')) :
            /^(?:\d{1,2})级?$/.test(String(value)) ? String(value).replace(/级$/, '') : undefined;
        if (level !== undefined && Number.isInteger(Number(level)))
            m[key] = Number(level) + '级';
    }
}
// A saved, incomplete selection must remain editable and fail calculation.
const pendingWind = '待选择';
const twinLayout = { column_count: '4纵列', circuit_count: '6回路' };
function normalizeModel(input) {
    const m = structuredClone(input);
    prepareNumericFields(m);
    // Leave missing values on the wire so the solver records their source.
    if (m.k1 != null && m.k1 !== '') {
        const decimal = importedDecimal(m.k1);
        if (decimal === undefined || Number(decimal) < 1)
            throw new Error('原模型的 k1 无效，请检查模型文件。');
        m.k1 = decimal;
    }
    for (const key of ['beta1_mode', 'eval_boundary']) {
        if (key in m && !['严格口径', '原书口径'].includes(m[key]))
            throw Error('计算口径无效');
    }
    // Match the column parser and circuit_groups before selecting the layout.
    const columns = 'column_count' in m ? m.column_count : 2;
    const circuits = 'circuit_count' in m ? m.circuit_count : 3;
    const count = String(columns).replace(/纵列$/, '');
    const groups = trimDecimal(String(circuits).replace(/回路$/, ''));
    if (!['string', 'number'].includes(typeof columns) || !['2', '3', '4'].includes(count))
        throw Error('悬架纵列数须为 2、3 或 4');
    if (!['string', 'number'].includes(typeof circuits) || !['3', '4', '6'].includes(groups))
        throw Error('液压回路数须为 3、4 或 6');
    m.column_count = count + '纵列';
    m.circuit_count = groups + '回路';
    // Older forms also wrote placeholders for controls outside the selected layout.
    // Six-circuit coupling uses Python truthiness. A nonempty string there
    // cannot safely be interpreted as the boolean false.
    if ([null, '', 0].includes(m.twin_trailer_enabled) ||
        (groups !== '6' && ['0', 'false'].includes(m.twin_trailer_enabled)))
        m.twin_trailer_enabled = false;
    const standard = standardInput(m);
    if (!standard) {
        for (const key of ['shape', 'terrain']) {
            if (typeof m[key] === 'string' && trimDecimal(m[key]))
                m[key] = trimDecimal(m[key]);
        }
    }
    for (const key of standard ? ['n', 'n1'] : ['n']) {
        if (m[key] == null || m[key] === '')
            continue;
        // Some older files kept the inactive axle group's label after switching.
        if (key === 'n1' && typeof m[key] === 'string' && ['不用', '未填'].includes(trimDecimal(m[key]))) {
            m[key] = '';
            continue;
        }
        const decimal = importedDecimal(m[key]);
        if (decimal === undefined)
            throw Error(key + ' 请填写有效数字');
        m[key] = decimal;
    }
    // Only the solver branch that ignores a switch may read its legacy placeholders.
    const inactive = standard ? ['route_loads_enabled', 'collapse_enabled'] : ['manual'];
    for (const key of inactive) {
        if ([null, '', 0, 1, '0', '1', 'false', 'true'].includes(m[key]))
            m[key] = m[key] === 'true';
    }
    for (const key of ['manual', 'beam_enabled', 'acc_on', 'collapse_enabled', 'route_loads_enabled',
        'trailer_outline_enabled', 'explicit_layout', 'twin_trailer_enabled']) {
        if (!(key in m)) {
            if (key !== 'acc_on')
                m[key] = false;
        }
        else if (typeof m[key] !== 'boolean')
            throw new Error((fieldNames[key] || key) + '必须为布尔值');
    }
    if (!('route_wind_mode' in m))
        m.route_wind_mode = windMethods[0];
    else if (!standard && m.route_loads_enabled && m.route_wind_mode !== pendingWind && !windMethods.includes(m.route_wind_mode))
        throw Error('侧风取值方式无效');
    if (m.twin_trailer_enabled) {
        if (m.column_count !== twinLayout.column_count || m.circuit_count !== twinLayout.circuit_count)
            throw Error('横向拼车须采用 4 纵列、6 回路');
        m.explicit_layout = true;
    }
    // Only blankModel supplies initial choices. An imported shape can enable wind loading.
    syncDerivedStandard(m);
    return m;
}
// ---- 各页可自由编辑；开始计算前集中校验。 ----
function standardInput(input) {
    return !input.explicit_layout && !input.twin_trailer_enabled && String(input.column_count ?? '2').replace('纵列', '') === '2'
        && !['4', '6'].includes(trimDecimal(String(input.circuit_count ?? '3').replace(/回路$/, '')));
}
function syncDerivedStandard(input) {
    if (!standardInput(input))
        return;
    const n = Number(input.n), n1 = Number(input.n1);
    if (Number.isInteger(n) && Number.isInteger(n1) && n1 > 0 && n > n1)
        input.n2 = n - n1;
    else
        delete input.n2;
}
function standardOffset(raw) {
    if (raw == null || (typeof raw === 'string' && raw.trim() === ''))
        return '0';
    return importedDecimal(raw) ?? raw;
}
function calculationInput(input = editor.model) {
    const snapshot = { ...input };
    syncDerivedStandard(snapshot);
    if (standardInput(snapshot))
        snapshot.yg_mm = standardOffset(snapshot.yg_mm);
    return snapshot;
}
const OPTIONAL_KEYS = new Set(['case_section', 'case_author', ...caseDocumentKeys, 'beam_extra_supports', 'beam_camber_mm', 'beam_reinforcements', 'beam_positive_limit', 'beam_negative_limit', 'beam_shear_limit', 'beam_deflection_limit', 'collapse_gap_mm', 'collapse_stop_limit_kN', 'collapse_stop_stiffness_kN_mm', 'collapse_stop_properties', 'route_adhesion', 'route_sections', 'circuit_suspension_limits_kN', 'tyre_curve', 'hydraulic_pressure_curve', 'accumulator_pv_curve', 'hydraulic_interconnects', 'twin_load_share_left', 'twin_traction_force_kN']);
function visibleFields(group) {
    const explicit = explicitLayout();
    return group.fields.filter(([key]) => {
        if (accumulatorKeys.has(key) && editor.model.acc_on !== true)
            return false;
        if (calibrationKeys.has(key) && key === 'accumulator_pv_curve' && editor.model.acc_on !== true)
            return false;
        if (trailerOutlineKeys.has(key))
            return editor.model.trailer_outline_enabled === true;
        if (twinFieldKeys.has(key) && key !== 'hydraulic_interconnects')
            return editor.model.twin_trailer_enabled === true;
        if (key === 'hydraulic_interconnects')
            return explicit && (fourCircuits() || sixCircuits());
        if (key === 'column_gaps_m' && editor.model.twin_trailer_enabled === true)
            return false;
        if (key === 'explicit_layout')
            return columnCount() === 2 && !fourCircuits() && !sixCircuits();
        if (key === 'route_sections')
            return explicit && editor.model.route_loads_enabled === true;
        if (routeKeys.has(key))
            return routeFieldVisible(key);
        if (explicitOnly.has(key))
            return explicit;
        if (key === 'circuit_springs')
            return explicit && (fourCircuits() || sixCircuits());
        if (key === 'collapse_enabled')
            return explicit && !sixCircuits();
        if (key === 'collapse_stop_stiffness_kN_mm')
            return explicit && fourCircuits() && editor.model.collapse_enabled === true;
        if (mechanicalStopFields.has(key))
            return explicit && editor.model.collapse_enabled === true;
        if (explicit && (conventionalOnly.has(key) || key.startsWith('mp_')) && !explicitGradingKeys.has(key))
            return false;
        return (!key.startsWith('mp_') || editor.model.manual === true) && (!key.startsWith('beam_') || key === 'beam_enabled' || editor.model.beam_enabled === true);
    });
}
function isRequired(field) {
    const key = field[0];
    if (key === 'k1')
        return false;
    if (OPTIONAL_KEYS.has(key) || (!explicitLayout() && (key === 'n2' || key === 'yg_mm')))
        return false;
    if ((key === 'Kp_mm_per_kN' && String(editor.model.tyre_curve ?? '').trim()) ||
        ((key === 'hyd_c' || key === 'hyd_lambda') && String(editor.model.hydraulic_pressure_curve ?? '').trim()) ||
        (key === 'p0_MPa' && String(editor.model.accumulator_pv_curve ?? '').trim()))
        return false;
    if (explicitLayout() && ['eps_pct', 'k1', 'k2', 'kc', 'beta1_mode', 'eval_boundary', 'q_tyre', 'Kp_mm_per_kN', 'tyre_rated_kN', 'cargo_L', 'cargo_W', 'cargo_H', 'shape'].includes(key))
        return false;
    return true;
}
const signedKeys = new Set(['tan_gamma_pct', 'tan_alpha_pct', 'xg_mm', 'yg_mm', 'beam_cargo_xg_mm', 'beam_camber_mm', 'route_brake_mps2', 'twin_deck_height_mm', 'twin_traction_force_kN', ...['xA', 'yA', 'xB', 'yB', 'xC', 'yC'].map(x => 'mp_' + x)]);
const zeroKeys = new Set(['H0_m', 'hyd_c', 's_tyre_m', 'eps_pct', 'beam_front_m', 'collapse_gap_mm', 'route_wind_height_m',
    'trailer_front_overhang_m', 'trailer_rear_overhang_m', 'twin_coupling_vertical_kN_mm', 'twin_coupling_roll_kNm_per_deg']);
const integerKeys = new Set(['n', 'n1', 'n2', 'q_tyre', 'i_acc']);
function enteredNumber(key) {
    const value = editor.model[key];
    return String(value ?? '').trim() === '' ? NaN : Number(value);
}
function compositeNumber(text) {
    return Number(importedDecimal(text));
}
function columnGaps(value) {
    return trimDecimal(String(value ?? '')).split(/[,，\p{White_Space}]+/u).map(compositeNumber);
}
function fieldProblem(field) {
    const [key, , type] = field, value = fieldValue(key);
    if (type === 'stop-properties')
        return stopPropertiesProblem(value);
    if (type === 'circuit-ratings') {
        if (value !== undefined && value !== null && (typeof value !== 'object' || Array.isArray(value) || Object.keys(value).some(group => !['A', 'B', 'C', 'D', 'E', 'F'].includes(group))))
            return '回路须对应 A 至 ' + usableCircuits().slice(-1) + '，可恢复默认额定值';
        for (const group of usableCircuits()) {
            const input = value?.[group];
            if (input === undefined || input === null || String(input).trim() === '')
                continue;
            if (!['string', 'number'].includes(typeof input) || !Number.isFinite(Number(input)) || Number(input) <= 0)
                return `${group} 回路须填写大于零的有效数值`;
        }
        return '';
    }
    if (caseDocumentKeys.has(key) && value !== undefined && value !== null) {
        if (typeof value !== 'string' || /[\x00-\x1f\ud800-\udfff\ufffe\uffff]/u.test(value))
            return '请填写一行文字';
        if ([...value.trim()].length > caseDocumentLength)
            return `最多 ${caseDocumentLength} 个字`;
    }
    if (type === 'route-section-list')
        return routeSectionProblem()?.message ?? '';
    if (type === 'beam-zones')
        return beamZoneProblem()?.message ?? '';
    if (key === 'column_gaps_m') {
        if (editor.model.twin_trailer_enabled === true)
            return '';
        const gaps = columnGaps(value);
        return gaps.length === columnCount() - 1 && gaps.every(gap => Number.isFinite(gap) && gap > 0) && gaps.reduce((sum, gap) => sum + gap, 0) <= 200 ? '' : '请填写每对相邻纵列的间距';
    }
    if (editor.model.twin_trailer_enabled === true && ['twin_left_track_m', 'twin_right_track_m', 'twin_clear_gap_m'].includes(key)) {
        const number = Number(value);
        return String(value ?? '').trim() !== '' && Number.isFinite(number) && number > 0 ? '' : '请填写大于零的纵列距或净距';
    }
    if (key === 'twin_load_share_left' && String(value ?? '').trim() !== '') {
        const number = Number(value);
        if (!Number.isFinite(number) || number <= 0 || number >= 1)
            return '左车荷载分配比例须在 0 与 1 之间';
    }
    if (type === 'grid') {
        const size = layoutSize(), first = firstUnassignedSuspension();
        if (!size)
            return '请先填写轴线数和纵列数';
        if (first)
            return `第 ${first.axle + 1} 轴线第 ${first.column + 1} 纵列待编点`;
        if (!Array.isArray(value) || value.length !== size.axles || value.some(row => typeof row !== 'string' || row.length !== size.columns))
            return '悬架布置与轴线、纵列数不一致';
        const empty = [...usableCircuits()].filter(group => !value.some(row => row.includes(group)));
        return empty.length ? `${empty.join('、')} 回路未分配悬架` : '';
    }
    if (type === 'springs') {
        for (const group of usableCircuits()) {
            const spring = value?.[group];
            const k = Number(spring?.stiffness_kN_mm ?? '');
            if (!Number.isFinite(k) || k <= 0)
                return `${group} 回路须填写大于零的整组刚度`;
            if (!Number.isFinite(Number(spring?.rest_offset_mm ?? '')))
                return `${group} 回路高度差须为有效数字`;
        }
        return '';
    }
    if (type === 'stop-grid') {
        const rows = Array.isArray(value) ? value : [];
        const size = layoutSize();
        if (!size)
            return '请先填写有效的轴线数和纵列数';
        const { axles: n, columns } = size;
        if (rows.length && (rows.length !== n || rows.some(row => !Array.isArray(row) || row.length !== columns)))
            return '限位表与悬架布置不一致';
        const inherited = String(editor.model.collapse_gap_mm ?? '').trim() !== '';
        let hasStop = false;
        for (let i = 0; i < n; i++)
            for (let j = 0; j < columns; j++) {
                if (!usableCircuits().includes(editor.model.suspension_grid?.[i]?.[j] || '—'))
                    continue;
                const cell = String(rows[i]?.[j] ?? '').trim();
                if (cell === '-')
                    continue;
                if (cell !== '' && (!Number.isFinite(Number(cell)) || Number(cell) < 0))
                    return `第 ${i + 1} 轴线第 ${j + 1} 纵列填写非负数或「-」`;
                if (cell !== '' || inherited)
                    hasStop = true;
            }
        return hasStop ? '' : '至少填写一处限位下沉量';
    }
    if (key === 'beam_extra_supports' && String(value ?? '').trim()) {
        const entries = String(value).trim().split(/[,，;；\n]/);
        const seen = new Set();
        if (entries.length > 6)
            return '最多填写 6 个中间托架';
        for (const entry of entries) {
            const parts = entry.split(/[:：]/).map(compositeNumber);
            const x = parts[0];
            if (parts.length > 2 || !parts.every(Number.isFinite) || x <= Number(editor.model.beam_front_m) || x >= Number(editor.model.beam_rear_m) || seen.has(x))
                return '请检查托架格式、位置和重复项';
            seen.add(x);
        }
    }
    if (type === 'bool')
        return typeof value === 'boolean' ? '' : '请选择';
    if (key === 'shape' && explicitLayout() && (value == null || value === ''))
        return '';
    if (type === 'select') {
        return field[3].includes(String(value)) ? '' : '请选择';
    }
    if (type === 'text' || type === 'date')
        return String(value ?? '').trim() || !isRequired(field) ? '' : '请填写';
    if (value === undefined || value === null || String(value).trim() === '')
        return isRequired(field) ? '请填写' : '';
    const number = Number(value);
    if (typeof value === 'boolean' || !Number.isFinite(number))
        return '请输入有效数字';
    if ((key === 'k1' || key === 'k2') && number < 1)
        return '安全系数不得小于 1';
    if (key === 'mp_xC' && enteredNumber('mp_xA') !== number && editor.model.mode && Number.isFinite(enteredNumber('mp_xA')) &&
        (enteredNumber('mp_xA') > number) !== (editor.model.mode === '三点·一点在前两点在后'))
        return '前后方向与编点方式不一致';
    if (integerKeys.has(key) && !Number.isInteger(number))
        return '请输入整数';
    if (!signedKeys.has(key) && (zeroKeys.has(key) ? number < 0 : number <= 0))
        return zeroKeys.has(key) ? '不能小于零' : '必须大于零';
    if (trailerOutlineKeys.has(key) && !Number.isFinite(number * 1000))
        return '尺寸超出可绘图范围';
    if (key === 'trailer_outline_width_m') {
        const twinTrack = Number(editor.model.twin_left_track_m) + Number(editor.model.twin_clear_gap_m) + Number(editor.model.twin_right_track_m);
        const track = editor.model.twin_trailer_enabled === true && Number.isFinite(twinTrack) ? twinTrack :
            (explicitLayout() ? columnGaps(editor.model.column_gaps_m).reduce((sum, gap) => sum + gap, 0) : enteredNumber('b_m'));
        if (number < track - 1e-9)
            return '不得小于最外两纵列中心距';
    }
    if (key === 'H0_m') {
        const [cargo, trailer, deck, cargoHeight, trailerHeight] = ['m1_t', 'm2_t', 'd_m', 'hg_m', 'H2_m'].map(enteredNumber);
        if (cargo > 0 && trailer > 0 && (cargo * (deck + cargoHeight) + trailer * trailerHeight) / (cargo + trailer) <= number)
            return '稳定面须低于车货组合重心，请核对各项高度的起算位置';
    }
    if (key === 'dmin_m' && enteredNumber('d_m') - number + enteredNumber('s_tyre_m') <= 0)
        return '车板高度减去最低高度再加轮胎下沉量，须大于零';
    if (key === 'n' && explicitLayout() && (number < 2 || number > 80))
        return '须在 2 至 80 条轴线之间';
    if (key === 'yg_mm' && !explicitLayout() && Number(importedDecimal(value)) !== 0)
        return '当前仅支持 0';
    if (key === 'n1' && !explicitLayout() && enteredNumber('n') > 0 && number >= enteredNumber('n'))
        return '须小于总轴数，至少为两点组保留 1 轴';
    if (key === 'beam_rear_m' && String(editor.model.beam_front_m ?? '').trim() !== '' && number <= Number(editor.model.beam_front_m))
        return '必须大于前货物支点位置';
    const frameLength = Number(editor.model.n) * Number(editor.model.a_m);
    if ((key === 'beam_front_m' || key === 'beam_rear_m') && Number.isFinite(frameLength) && frameLength > 0 && number > frameLength)
        return '超出车架计算范围';
    if (key === 'beam_cargo_xg_mm' && frameLength > 0 && String(editor.model.beam_front_m ?? '').trim() !== '' && String(editor.model.beam_rear_m ?? '').trim() !== '') {
        const x = frameLength / 2 - number / 1000, front = Number(editor.model.beam_front_m), rear = Number(editor.model.beam_rear_m);
        if (Number.isFinite(front) && Number.isFinite(rear) && front < rear && (x < front || x > rear))
            return '货物重心应位于两个支点之间';
    }
    return '';
}
function isBlank(field) { return !!fieldProblem(field); }
function unitOf(field) {
    const type = field[2];
    if (type === 'text')
        return '文字';
    if (type === 'date')
        return '日期';
    if (type === 'select' || type === 'bool' || type === 'grid')
        return '选择';
    if (type === 'stop-grid')
        return 'mm';
    if (type === 'stop-properties')
        return '表格';
    if (type === 'springs')
        return '刚度';
    if (type === 'circuit-ratings')
        return 'kN';
    if (type === 'beam-zones')
        return '分段';
    if (type === 'route-section-list')
        return '表格';
    return type || '—';
}
function missingOf(group) { return visibleFields(group).filter(field => !!fieldProblem(field)); }
function showPageError(fieldsMissing) {
    const box = $('#page-error');
    if (!fieldsMissing.length) {
        box.hidden = true;
        return;
    }
    box.textContent = '请检查：' + fieldsMissing.map(field => field[1] + '（' + fieldProblem(field) + '）').join('、');
    box.hidden = false;
}
function validatePage() {
    commitAxleCount();
    const missing = missingOf(fields[page]);
    invalidKeys = new Set(missing.map(field => field[0]));
    render();
    showPageError(missing);
    if (missing.length) {
        focusInvalidField(missing[0][0]);
        return false;
    }
    return true;
}
function openInputPage(target, key) {
    if (!availablePages().includes(target))
        return;
    editor.nextNavigation();
    commitAxleCount();
    overviewMode = false;
    $('#toggle-view').textContent = '分组总览';
    page = target;
    const missing = key ? missingOf(fields[page]) : [];
    invalidKeys = new Set(missing.map(field => field[0]));
    $('#page-error').hidden = true;
    render();
    if (key) {
        showPageError(missing);
        focusInvalidField(key);
    }
    scheduleRecovery();
}
/* Preflight also uses the solver's existing input validators; it never blocks navigation. */
function collectInputIssues() {
    return availablePages().flatMap(index => missingOf(fields[index]).map(field => ({
        page: index, key: field[0], label: field[1], message: fieldProblem(field)
    })));
}
function paintInputIssues(issues, expand = false) {
    const panel = $('#input-checklist');
    panel.hidden = issues.length === 0;
    if (!issues.length)
        return;
    $('#input-checklist-summary').textContent = '计算前检查 · ' + issues.length + ' 项待处理';
    $('#input-checklist-list').innerHTML = availablePages().map(index => {
        const rows = issues.filter(issue => issue.page === index);
        return rows.length ? `<div><strong>${esc(fields[index].title)}</strong><ul>${rows.map(issue => `<li><button type="button" class="text-button" data-issue-page="${index}" data-issue-key="${esc(issue.key)}">${esc(issue.label)} · ${esc(issue.message)}</button></li>`).join('')}</ul></div>` : '';
    }).join('');
    if (expand) {
        panel.open = true;
        $('#input-checklist-summary').focus();
    }
}
async function semanticInputIssues(snapshot) {
    const checks = [];
    if (!standardInput(snapshot))
        checks.push({ path: 'layout-preview', page: 3, key: 'suspension_grid', label: '支承与编点' });
    else if (snapshot.manual === true)
        checks.push({ path: 'manual-layout-check', page: 3, key: 'mp_xA', label: '手工编点' });
    if (snapshot.beam_enabled === true)
        checks.push({ path: 'beam-input-check', page: 4, key: 'beam_front_m', label: '挂车受力与变形' });
    const responses = await Promise.all(checks.map(async ({ path, ...issue }) => {
        try {
            const response = await WorkbenchApi.post('/api/' + path, snapshot);
            const data = await response.json();
            if (response.ok)
                return null;
            const message = friendlyError(data.error || '输入检查未通过');
            if (issue.key === 'suspension_grid') {
                if (/限位/.test(message))
                    issue.key = 'collapse_stop_grid';
                else if (/刚度/.test(message))
                    issue.key = 'circuit_springs';
            }
            if (issue.page === 4 && /手工合力|手工编点|净扭矩/.test(message))
                return { ...issue, page: 3, key: 'mp_xA', message };
            return { ...issue, message };
        }
        catch {
            return { ...issue, message: '无法连接计算服务，请重试' };
        }
    }));
    return responses.filter((item) => item !== null);
}
function focusInvalidField(key) {
    if (key === 'suspension_grid') {
        const cell = firstUnassignedSuspension();
        if (cell) {
            const input = $(`[data-station="${cell.axle}"][data-column="${cell.column}"]`);
            if (input) {
                const details = input.closest('details');
                if (details)
                    details.open = true;
                input.focus();
                input.scrollIntoView({ block: 'nearest', inline: 'nearest' });
                return;
            }
        }
    }
    if (key === 'route_sections') {
        const problem = routeSectionProblem();
        if (problem) {
            const field = $(`[data-route-row="${problem.index}"][data-route-key="${problem.key}"]`);
            if (field) {
                field.focus();
                return;
            }
        }
    }
    if (key === 'beam_reinforcements') {
        const problem = beamZoneProblem();
        const field = problem && $(`[data-beam-zone="${problem.index}"][data-zone-key="${problem.key}"]`);
        if (field) {
            field.focus();
            return;
        }
    }
    const input = $('#field-' + key);
    if (input) {
        const details = input.closest('details');
        if (details)
            details.open = true;
        input.focus();
        input.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
}
const fieldNames = Object.fromEntries(fields.flatMap(group => group.fields.map(field => [field[0], field[1]])));
function plainTitle(title) { return title.replace(/\s+[A-Za-z][A-Za-z0-9_]*(?=\s|（|$)/g, token => /^[ABC]$/.test(token.trim()) ? token : '').replace(/[α-ωΑ-Ω][a-zA-Z0-9]*/g, '').replace(/\s+/g, ' ').trim(); }
function friendlyError(message) {
    const names = { ...fieldNames, manual_points: '手工编点坐标', wind_level: '风力等级', mode: '编点方式', shape: '货物截面形状', terrain: '地面粗糙度', acc_on: '液压储能器', yg_mm: '重心横向偏移' };
    return professionalText(message).replace(/数值必须有限且符合正数要求/g, '请输入大于零的有效数值').replace(/必须是整数/g, '请输入整数').replace(/请填写有效数字/g, '请填写有效数值').replace(/\b[A-Za-z][A-Za-z0-9_]*\b/g, word => names[word] || ({ yg: '重心横向偏移', n1: '一点组轴数', n2: '两点组轴数', yA: 'A点横向坐标', xB: 'B点纵向坐标', xC: 'C点纵向坐标', yB: 'B点横向坐标', yC: 'C点横向坐标' }[word] || word));
}
function updateGuide() {
    const visible = visibleFields(fields[page]);
    const pending = visible.filter(f => !!fieldProblem(f));
    $('#guide-toggle').textContent = '填写指引' + (pending.length ? ' · ' + pending.length : '');
    $('#guide-req-title').textContent = pending.length ? '待检查 ' + pending.length + ' 项' : '必填项已填写';
    $('#guide-list').innerHTML = visible.map(f => { const problem = fieldProblem(f), status = problem || (!isRequired(f) && !String(editor.model[f[0]] ?? '').trim() ? '选填' : '已填写'); return `<li><button type="button" class="guide-field" data-guide-field="${esc(f[0])}" title="定位到${esc(f[1])}"><span class="nm">${esc(f[1])}</span><em>${esc(unitOf(f))}</em><i class="${problem ? '' : status === '已填写' ? 'filled' : 'opt'}">${esc(status)}</i></button></li>`; }).join('');
}
function updateBeamReference() {
    const panel = $('#beam-reference');
    if (!panel)
        return;
    const n = Number(editor.model.n), a = Number(editor.model.a_m), raw = editor.model.beam_cargo_xg_mm;
    if (!Number.isFinite(n) || !Number.isFinite(a) || n <= 0 || a <= 0) {
        panel.textContent = '请先填写挂车轴数与相邻轴距，再核对支点坐标。';
        return;
    }
    const length = n * a;
    const origin = `车架计算长度 ${length.toFixed(2)} m；支点位置从前端横梁起算，向后为正。`;
    if (raw === undefined || raw === null || String(raw).trim() === '' || !Number.isFinite(Number(raw))) {
        panel.textContent = origin + ' 货物重心偏移以轴线中点为零，向前为正。';
        return;
    }
    const x = length / 2 - Number(raw) / 1000;
    panel.textContent = origin + ` 按当前货物重心偏移换算，重心距前端横梁 ${x.toFixed(2)} m；该值须位于两个支点之间。`;
}
function pageHint(group, count) {
    if (group.title === '挂车受力与变形' && explicitLayout() && !editor.model.beam_enabled)
        return '<div class="page-hint"><strong>纵梁计算</strong><p>适用于货物横向居中且各轴线货载不产生净扭矩的布置。</p></div>';
    if (group.title === '挂车受力与变形' && editor.model.beam_enabled === true)
        return '<div class="page-hint"><strong>支点和重心的坐标基准</strong><p id="beam-reference"></p><p>上一步的重心偏移用于稳定性模型；本页填写货物本身的重心偏移。</p></div>';
    if (group.title === '挂车受力与变形' && count <= 2)
        return '<div class="page-hint"><strong>车架受力计算</strong><p>关闭时仅计算稳定性和塌点。启用后，请填写支点位置、货物重心和车架刚度。</p><ul><li>未填允许值时，该项显示「未校核」。</li><li>惯性矩须采用整车口径。</li></ul></div>';
    if (group === fields[3] && explicitLayout() && columnCount() === 2)
        return '<div class="page-hint"><strong>二纵列逐悬架编点</strong><p>与三纵列相同：每格可选 A/B/C 回路或停用悬架。需回到按一点/两点组轴数计算时，将上方「逐悬架自选编点」改为关闭。</p></div>';
    if (explicitLayout() && group === fields[6])
        return '<div class="page-hint"><strong>适用工况</strong><p>按下一页填写的纵横坡组合计算。单悬架额定值采用挂车参数或编点页填写的回路额定值。附着系数用于整体抗滑筛查。</p></div>';
    if (explicitLayout() && group === fields[7])
        return '<div class="page-hint"><strong>坡度方向</strong><p>下坡朝前或朝右时填正数，朝后或朝左时填负数。水平填 0。</p></div>';
    return '';
}
function adhesionReferenceHTML() {
    return `<details class="adhesion-ref"><summary>道路附着系数参考取值</summary>`
        + `<table><caption>按实际路面与轮胎状态参考取值，仅作录入辅助</caption><thead><tr><th>路面与状态</th><th>参考 μ</th></tr></thead><tbody>`
        + `<tr><td>干燥、清洁的沥青或混凝土路面</td><td>0.70～0.90</td></tr>`
        + `<tr><td>潮湿的沥青或混凝土路面</td><td>0.40～0.65</td></tr>`
        + `<tr><td>湿滑、泥泞或有浮浆路面</td><td>0.25～0.40</td></tr>`
        + `<tr><td>压实积雪路面</td><td>0.15～0.30</td></tr>`
        + `<tr><td>结冰路面</td><td>0.08～0.20</td></tr>`
        + `<tr><td>油污、浮冰或极低附着</td><td>按实测或专项评估</td></tr>`
        + `</tbody></table>`
        + `<p>参考值不是规范限值：正式校核应取项目实测或经核定的路面资料，并核对轮胎规格、磨损和干湿状态。未实测时留空（当前工况）或填「-」（路段表），软件只显示附着需求并列为待核。</p></details>`;
}
function fieldHTML([key, label, type, extra, help]) {
    const readOnly = key === 'k1' || (!explicitLayout() && (key === 'n2' || key === 'yg_mm'));
    let value = fieldValue(key) ?? (key === 'column_count' ? '2纵列' : key === 'beam_enabled' ? false : '');
    if (readOnly && key === 'n2')
        extra = '由总轴数减一点组轴数。';
    if (readOnly && key === 'yg_mm') {
        extra = '标准三点仅适用横向偏移 0；非零请选逐悬架编点。';
    }
    if (type === 'grid')
        return suspensionGridHTML(label);
    if (type === 'stop-grid')
        return mechanicalStopGridHTML(label);
    if (type === 'stop-properties')
        return stopPropertiesHTML(label);
    if (type === 'springs')
        return circuitSpringsHTML(label);
    if (type === 'circuit-ratings')
        return circuitRatingsHTML(label);
    if (type === 'route-section-list')
        return routeSectionsHTML(label);
    if (type === 'beam-zones')
        return beamZonesHTML(label);
    if (!explicitLayout() && ['tan_alpha_pct', 'tan_gamma_pct'].includes(key))
        extra = '标准三点按双向最不利幅值核对，正负同值。';
    if (key === 'k1') {
        if (value === '')
            value = FIXED_K1;
        extra = (Number(value) === FIXED_K1 ? '' : '原模型 k1=' + value + '，') + '计算和保存均固定采用 ' + FIXED_K1 + '。';
        value = FIXED_K1;
    }
    if (key === 'k2')
        extra = '输入不小于 1 的安全系数。';
    if (key === 'beta1_mode')
        help = '严格口径按允许状态的两侧位移差计算，并反算复核平衡解。历史参考口径沿用临界反力取值，仅供对照；可在「轮胎与储能器」中录入实测曲线。';
    if (key === 'yg_mm' && explicitLayout())
        extra = '以两侧最外纵列中心的中线为零，向右为正。';
    if (key === 'mu_road' || key === 'route_adhesion')
        extra = '按实际路面和干湿/冰雪状态填写；正式校核取实测或经核定的资料。未实测可留空（或填「-」），软件只显示附着需求并列为待核。';
    const displayed = typeof value === 'string' && ['column_gaps_m', 'beam_extra_supports'].includes(key)
        ? value.replace(/\r\n?|\n/g, '，') : value;
    let input = type === 'select' ? `<select id="field-${key}" data-key="${key}">${!extra.includes(String(value)) ? '<option value="">请选择</option>' : ''}${extra.map(v => `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(professionalText(v))}</option>`).join('')}</select>` : type === 'bool' ? `<select id="field-${key}" data-key="${key}">${typeof value !== 'boolean' ? '<option value="">请选择</option>' : ''}<option value="true" ${value === true ? 'selected' : ''}>启用</option><option value="false" ${value === false ? 'selected' : ''}>关闭</option></select>` : `<input id="field-${key}" data-key="${key}" type="${type === 'text' || type === 'date' ? type : 'number'}" ${type !== 'text' && type !== 'date' ? 'step="any"' : ''} value="${esc(displayed)}" ${readOnly ? 'readonly' : ''}>`;
    const reset = readOnly && key === 'yg_mm' && Number(importedDecimal(value)) !== 0 ? '<button type="button" class="text-button" data-reset-standard-offset>确认设为 0</button>' : '';
    const adhesionRef = key === 'mu_road' || key === 'route_adhesion' ? adhesionReferenceHTML() : '';
    return `<div class="field${invalidKeys.has(key) ? ' invalid' : ''}" data-field="${key}"><label for="field-${key}">${esc(label)} ${!['select', 'bool', 'text', 'date'].includes(type) && type ? ' · ' + esc(type) : ''}</label>${input}${(typeof extra === 'string' || help) ? `<small>${esc(help || String(extra))}</small>` : ''}${adhesionRef}${reset}</div>`;
}
function suspensionState(value) {
    return typeof value === 'string' && value.length === 1 && (usableCircuits() + '-').includes(value) ? value : '?';
}
function suspensionCountsHTML() {
    const size = layoutSize();
    if (!size)
        return '';
    const counts = {};
    for (let i = 0; i < size.axles; i++)
        for (let j = 0; j < size.columns; j++) {
            const state = suspensionState(editor.model.suspension_grid?.[i]?.[j]);
            counts[state] = (counts[state] ?? 0) + 1;
        }
    const chips = [...[...usableCircuits()].map(group => [group, `${group} 回路`]), ['-', '停用'], ['?', '待编点']];
    return chips.map(([state, label]) => `<span data-suspension-state="${state}">${label} <strong>${counts[state] ?? 0}</strong></span>`).join('');
}
const layoutPreviewColours = { A: '#2362a2', B: '#384f93', C: '#296481', D: '#624f91', E: '#a45b2a', F: '#7a3e8f' };
function renderLayoutPreview(data) {
    const panel = $('#layout-preview');
    const canvas = panel.querySelector('canvas');
    const ctx = canvas.getContext('2d');
    const w = canvas.width, h = canvas.height;
    const xMin = data.station_x_m[data.station_x_m.length - 1], xMax = data.station_x_m[0];
    const yMin = data.column_y_m[0], yMax = data.column_y_m[data.column_y_m.length - 1];
    const outline = data.trailer_outline_mm;
    const [front, leftSide, rear, rightSide] = outline ? [-outline[0] / 1000, outline[1] / 1000, -outline[2] / 1000, outline[3] / 1000] : [xMax, yMin, xMin, yMax];
    const scale = Math.min((w - 136) / (front - rear), (h - 106) / (rightSide - leftSide));
    const map = (x, y) => [w / 2 + ((front + rear) / 2 - x) * scale, h / 2 + ((leftSide + rightSide) / 2 - y) * scale];
    const [left, top] = map(front, rightSide), [right, bottom] = map(rear, leftSide);
    const line = (from, to) => {
        ctx.beginPath();
        ctx.moveTo(...from);
        ctx.lineTo(...to);
        ctx.stroke();
    };
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = '#ccd9e8';
    ctx.lineWidth = 1.4;
    for (const x of data.station_x_m)
        line(map(x, yMin), map(x, yMax));
    for (const y of data.column_y_m)
        line(map(xMax, y), map(xMin, y));
    ctx.strokeStyle = '#171b20';
    ctx.lineWidth = 2;
    const margin = outline ? 0 : 10;
    ctx.strokeRect(left - margin, top - margin, right - left + 2 * margin, bottom - top + 2 * margin);
    ctx.beginPath();
    data.footprint_m.forEach(([x, y], i) => { const p = map(x, y); i ? ctx.lineTo(...p) : ctx.moveTo(...p); });
    ctx.closePath();
    ctx.fillStyle = '#3175bb25';
    ctx.fill();
    ctx.strokeStyle = '#285a92';
    ctx.lineWidth = 2.6;
    ctx.stroke();
    ctx.font = '600 17px "Microsoft YaHei", sans-serif';
    ctx.fillStyle = '#3c587b';
    ctx.fillText('← 车头', 24, 27);
    ctx.fillText('车右', w - 65, 27);
    ctx.fillText('车左', w - 65, h - 18);
    for (const circuit of data.circuits) {
        const [x, y] = map(circuit.x_m, circuit.y_m);
        ctx.fillStyle = layoutPreviewColours[circuit.group] || '#285a92';
        ctx.beginPath();
        ctx.arc(x, y, 6, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillText(circuit.group, x + 9, y - 9);
    }
    panel.querySelector('tbody').innerHTML = data.circuits.map(circuit => `<tr><th scope="row">${esc(circuit.group)}</th><td>${circuit.count}</td><td>${circuit.x_m.toFixed(3)}</td><td>${circuit.y_m.toFixed(3)}</td></tr>`).join('');
    panel.hidden = false;
    panel.scrollIntoView({ block: 'nearest' });
}
async function verifyLayout(request, showPreview) {
    const current = editor.revision;
    const active = () => request === editor.navigationId && current === editor.revision && page === 3 && !overviewMode;
    const status = $('#layout-check-status'), preview = $('#layout-preview');
    status.textContent = '正在检查支承布置…';
    preview.hidden = true;
    try {
        const response = await WorkbenchApi.post('/api/layout-preview', editor.model);
        const data = await response.json();
        if (!active())
            return false;
        if (!response.ok)
            throw Error(friendlyError(data.error || '编点检查失败'));
        status.textContent = '支承几何检查通过';
        if (showPreview)
            renderLayoutPreview(data);
        return true;
    }
    catch (error) {
        if (!active())
            return false;
        status.textContent = '';
        const box = $('#page-error');
        const message = error instanceof TypeError ? '无法连接计算服务，请重新检查。' :
            error instanceof Error ? error.message : '无法完成编点检查';
        box.textContent = message.includes('共线') ? message + '。请核对各回路所属悬架位置。' : message;
        box.hidden = false;
        const field = message.includes('限位') ? 'collapse_stop_grid' : message.includes('回路刚度') ? 'circuit_springs' : 'suspension_grid';
        focusInvalidField(field);
        return false;
    }
}
function suspensionGridHTML(label) {
    const groups = [...usableCircuits()];
    const options = [['?', '待编点'], ...groups.map(key => [key, key + ' 回路']), ['-', '停用']];
    const rowOptions = [...groups.map(key => [key, `整轴填 ${key} 回路`]), ['-', '停用整轴'], ['?', '清空整轴']];
    const summary = layoutSize() ? `<div class="suspension-counts" role="status" id="suspension-counts">${suspensionCountsHTML()}</div>` : '';
    const footer = overviewMode ? '' : `<div class="layout-check-actions">
  <button class="button secondary" type="button" data-check-layout>检查编点</button>
  <span id="layout-check-status" role="status"></span>
 </div><section class="layout-preview" id="layout-preview" hidden>
  <div><h3>支承范围预览</h3><canvas width="600" height="280" role="img" aria-label="回路合力点与支承范围，车头在左"></canvas></div>
  <div class="layout-preview-detail"><p>纵向以首尾轴线中点为零，横向以最外两纵列中点为零。向前、向右为正。</p>
  <table><thead><tr><th scope="col">回路</th><th scope="col">悬架</th><th scope="col">纵向 / m</th><th scope="col">横向 / m</th></tr></thead><tbody></tbody></table></div>
 </section>`;
    return vehicleGrid('suspension_grid', label, '从车头向后数轴线。面对行驶方向，从左向右数纵列。按实际油路逐格选择，也可一次设置整条轴线。', (i, j) => {
        const state = suspensionState(editor.model.suspension_grid?.[i]?.[j]);
        return `<select ${i === 0 && j === 0 ? 'id="field-suspension_grid"' : ''} aria-label="第 ${i + 1} 轴线，第 ${j + 1} 纵列"
   data-station="${i}" data-column="${j}" data-suspension-state="${state}">${options.map(([key, text]) => `<option value="${key}" ${state === key ? 'selected' : ''}>${text}</option>`).join('')}</select>`;
    }, { summary, footer, actions: i => `<select class="suspension-row-select" aria-label="第 ${i + 1} 轴线整轴设置" data-suspension-row="${i}">
   <option value="">整轴设置</option>${rowOptions.map(([key, text]) => `<option value="${key}">${text}</option>`).join('')}</select>` });
}
function circuitSpringsHTML(label) {
    const rows = [...usableCircuits()].map(group => {
        const spring = editor.model.circuit_springs?.[group] || {};
        return `<tr><th scope="row">${group}</th><td><input ${group === 'A' ? 'id="field-circuit_springs"' : ''} type="number" step="any" aria-label="${group} 回路整组刚度" data-spring="${group}" data-property="stiffness_kN_mm" value="${esc(spring.stiffness_kN_mm ?? '')}"></td>
   <td><input type="number" step="any" aria-label="${group} 回路支承高度差" data-spring="${group}" data-property="rest_offset_mm" placeholder="0" value="${esc(spring.rest_offset_mm ?? '')}"></td></tr>`;
    });
    return `<fieldset class="field wide suspension-field ${invalidKeys.has('circuit_springs') ? 'invalid' : ''}" data-field="circuit_springs"><legend>${label}</legend>
  <p>填写整组的有效竖向刚度。支承点高于共同基准时填正值，留空按零。数据应来自车辆资料或试验。</p>
  <div class="suspension-table"><table><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>${rows.join('')}</tbody></table></div></fieldset>`;
}
function circuitRatingsHTML(label) {
    const key = 'circuit_suspension_limits_kN';
    const values = editor.model[key];
    const open = invalidKeys.has(key) || [...usableCircuits()].some(group => String(values?.[group] ?? '').trim());
    const fallback = esc(editor.model.suspension_limit_kN ?? '');
    const fields = [...usableCircuits()].map(group => `<label class="field">${group} 回路单悬架 / kN
  <input type="number" min="0" step="any" data-circuit-rating="${group}" value="${esc(values?.[group] ?? '')}" placeholder="${fallback}"></label>`);
    return `<details class="circuit-ratings field wide${invalidKeys.has(key) ? ' invalid' : ''}" data-field="${key}" ${open ? 'open' : ''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary>
  <p>空白回路采用挂车参数中的额定值。填写单个悬架的允许载荷。</p>
  <div class="circuit-rating-fields">${fields.join('')}</div>
  <button type="button" class="text-button" data-reset-circuit-ratings>恢复默认额定值</button></details>`;
}
function mechanicalStopGridHTML(label) {
    const rows = Array.isArray(editor.model.collapse_stop_grid) ? editor.model.collapse_stop_grid : [];
    const gap = String(editor.model.collapse_gap_mm ?? '').trim();
    let anchor = true;
    return vehicleGrid('collapse_stop_grid', label, '单位 mm。留空采用统一值。确认没有有效限位时填「-」。', (i, j) => {
        const circuit = editor.model.suspension_grid?.[i]?.[j];
        if (!usableCircuits().includes(circuit || '—'))
            return circuit === '-' ? '停用' : '待编点';
        const id = anchor ? 'id="field-collapse_stop_grid"' : '';
        anchor = false;
        return `<div class="stop-cell"><span aria-hidden="true">${circuit}</span><input ${id} type="text" aria-label="第 ${i + 1} 轴线第 ${j + 1} 纵列限位下沉量，毫米" data-stop-station="${i}" data-column="${j}" value="${esc(rows[i]?.[j] ?? '')}" placeholder="${esc(gap || '—')}"></div>`;
    });
}
function stopPropertiesProblem(value) {
    if (value === null || value === undefined)
        return '';
    if (!Array.isArray(value))
        return '限位参数格式有误，可清空这份表格后重新录入';
    const seen = new Set();
    for (const [index, row] of value.entries()) {
        const { axle, column } = row ?? {};
        const label = `第 ${index + 1} 行`;
        if (!Number.isInteger(axle) || !Number.isInteger(column) || axle < 1 || column < 1)
            return `${label}请选择限位位置`;
        const assigned = editor.model.suspension_grid?.[axle - 1]?.[column - 1] ?? '—';
        const gap = String(editor.model.collapse_stop_grid?.[axle - 1]?.[column - 1] ?? '').trim() || String(editor.model.collapse_gap_mm ?? '').trim();
        if (!usableCircuits().includes(assigned) || !gap || !Number.isFinite(Number(gap)) || Number(gap) < 0)
            return `${label}请选择启用悬架且下沉量已知的位置`;
        const id = `${axle}:${column}`;
        if (seen.has(id))
            return `${label}限位位置重复`;
        seen.add(id);
        const values = fourCircuits() ? [row.limit_kN, row.stiffness_kN_mm] : [row.limit_kN];
        if (values.some(number => number != null && String(number).trim() !== '' &&
            (!['number', 'string'].includes(typeof number) || !Number.isFinite(Number(number)) || Number(number) <= 0)))
            return `${label}的允许载荷和刚度须大于零`;
    }
    return '';
}
function stopPropertiesHTML(label) {
    const key = 'collapse_stop_properties';
    const value = editor.model[key];
    const rows = Array.isArray(value) ? value : [];
    const grid = Array.isArray(editor.model.suspension_grid) ? editor.model.suspension_grid : [];
    const options = grid.flatMap((station, index) => typeof station === 'string' ? [...station].flatMap((group, column) => usableCircuits().includes(group) ? [{ id: `${index + 1}:${column + 1}`, name: `${index + 1} 轴 / ${column + 1} 列 · ${group} 回路` }] : []) : []);
    const column = (row, index, property, name, fallback) => `<td><input type="number" step="any" data-stop-property-row="${index}" data-stop-property-key="${property}" aria-label="第 ${index + 1} 行${name}" value="${esc(row?.[property] ?? '')}" placeholder="${esc(fallback ?? '—')}"></td>`;
    const table = rows.map((row, index) => {
        const position = row?.axle && row?.column ? `${row.axle}:${row.column}` : '';
        const stale = position && !options.some(option => option.id === position) ? `<option selected value="${esc(position)}">${esc(position)} · 当前位置不可用</option>` : '';
        return `<tr><td><select aria-label="第 ${index + 1} 行限位位置" data-stop-property-row="${index}" data-stop-property-key="position"><option value="">选择限位位置</option>${stale}${options.map(option => `<option value="${option.id}" ${option.id === position ? 'selected' : ''}>${option.name}</option>`).join('')}</select></td>
   ${column(row, index, 'limit_kN', '允许载荷', editor.model.collapse_stop_limit_kN)}
   ${fourCircuits() ? column(row, index, 'stiffness_kN_mm', '等效刚度', editor.model.collapse_stop_stiffness_kN_mm) : ''}
   <td><button type="button" class="text-button" data-remove-stop-property="${index}" aria-label="移除第 ${index + 1} 行限位参数">移除</button></td></tr>`;
    }).join('');
    const open = rows.length || invalidKeys.has(key);
    return `<details class="case-documents stop-properties field wide${invalidKeys.has(key) ? ' invalid' : ''}" data-field="${key}" ${open ? 'open' : ''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary><p>填写与默认值不同的位置。下沉量仍在上方的限位表中填写。</p>
  ${rows.length ? `<div class="suspension-table"><table><thead><tr><th scope="col">限位位置</th><th scope="col">允许载荷 / kN</th>${fourCircuits() ? '<th scope="col">等效刚度 / kN/mm</th>' : ''}<th scope="col">操作</th></tr></thead><tbody>${table}</tbody></table></div>` : ''}
  ${value != null && !Array.isArray(value) ? '<button type="button" class="text-button" data-reset-stop-properties>清空表格</button>' : ''}
  <button type="button" class="button secondary" data-add-stop-property>添加限位位置</button></details>`;
}
function vehicleGrid(key, label, help, cell, extra) {
    const size = layoutSize();
    let grid = '<p>请先填写挂车轴数和纵列数。</p>';
    if (size) {
        const { axles, columns } = size;
        const headers = Array.from({ length: columns }, (_, j) => {
            const side = j === 0 ? ' · 左侧' : j === columns - 1 ? ' · 右侧' : '';
            return `<th scope="col">纵列 ${j + 1}${side}</th>`;
        }).join('');
        const rows = Array.from({ length: axles }, (_, i) => `<tr><th scope="row">${i + 1}</th>${Array.from({ length: columns }, (_, j) => `<td>${cell(i, j)}</td>`).join('')}${extra ? `<td>${extra.actions(i)}</td>` : ''}</tr>`).join('');
        grid = `<div class="vehicle-direction"><span>↑ 车头</span></div><div class="suspension-table vehicle-matrix ${extra ? 'with-axis-actions' : ''}" style="--vehicle-columns:${columns}" tabindex="0" role="region" aria-label="${esc(label)}">
   <table><thead><tr><th scope="col">轴线</th>${headers}${extra ? '<th scope="col">整轴操作</th>' : ''}</tr></thead><tbody>${rows}</tbody></table>
   </div><div class="vehicle-direction vehicle-rear"><span>车尾 ↓</span></div>`;
    }
    return `<fieldset class="field wide suspension-field ${invalidKeys.has(key) ? 'invalid' : ''}" data-field="${key}"><legend>${label}</legend><p>${help}</p>${extra?.summary ?? ''}${grid}${extra?.footer ?? ''}</fieldset>`;
}
const routeSectionFields = [['longitudinal_pct', '纵坡 / %'], ['cross_pct', '横坡 / %'], ['brake_mps2', '制动减速度 / m/s²'],
    ['wind_kN', '侧风合力 / kN'], ['wind_height_m', '风力作用高 / m'], ['adhesion', '附着系数']];
function routeRows() { return Array.isArray(editor.model.route_sections) ? editor.model.route_sections : []; }
function routeSectionProblem(rows = editor.model.route_sections) {
    if (rows == null)
        return;
    if (!Array.isArray(rows))
        return { index: 0, key: 'name', message: '请按行录入路段工况' };
    const names = new Set();
    for (let index = 0; index < rows.length; index++) {
        const row = rows[index];
        const error = (key, message) => ({ index, key, message: `第 ${index + 1} 路段${message}` });
        const name = typeof row?.name === 'string' ? row.name.trim().replace(/\s+/g, ' ').toLowerCase() : '';
        if (!name)
            return error('name', '须填写名称');
        if (names.has(name))
            return error('name', '名称重复');
        names.add(name);
        for (const [key, label] of routeSectionFields) {
            const value = String(row[key] ?? '').trim();
            if (!value) {
                if (key === 'longitudinal_pct' || key === 'cross_pct')
                    return error(key, `须填写${label.split(' / ')[0]}`);
                continue;
            }
            if (key === 'adhesion' && ['-', '未测'].includes(value))
                continue;
            const number = Number(value);
            if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value) || !Number.isFinite(number))
                return error(key, `${label.split(' / ')[0]}须填写有效数值`);
            if ((key === 'wind_kN' || key === 'wind_height_m') && number < 0)
                return error(key, `${label.split(' / ')[0]}不能为负数`);
            if (key === 'adhesion' && number <= 0)
                return error(key, '附着系数须大于零，未测填「-」');
        }
        if (Number(row.wind_kN) > 0 && editor.model.route_wind_mode === windMethods[0] && !String(row.wind_height_m ?? '').trim())
            return error('wind_height_m', '有侧风时须填写作用高');
    }
}
function routeSectionsHTML(label) {
    const rows = routeRows().map((s, index) => {
        const labelId = `route-${index}`;
        const input = (key, name, mandatory = false) => `<label for="${labelId}-${key}">${esc(name)}<input id="${labelId}-${key}" data-route-row="${index}" data-route-key="${key}" ${key === 'name' ? '' : 'inputmode="decimal"'} value="${esc(s?.[key] ?? '')}" ${mandatory ? '' : 'placeholder="沿用当前工况"'}></label>`;
        return `<article class="route-input-row"><div class="route-input-head">${input('name', '路段名称', true)}<button type="button" class="text-button" data-route-remove="${index}" aria-label="移除第 ${index + 1} 路段">移除</button></div><div class="route-input-grid">${routeSectionFields.map(([key, name]) => input(key, name, key.endsWith('_pct'))).join('')}</div></article>`;
    });
    return `<fieldset class="field wide route-input ${invalidKeys.has('route_sections') ? 'invalid' : ''}" data-field="route_sections"><legend>${esc(label)}</legend>
 <p>有多个勘测点时，分别填写名称、纵坡和横坡。其他项留空沿用当前工况，附着未测可填「-」，侧风填 0 表示无侧风。</p>
 <div class="route-input-actions"><button type="button" class="button secondary" id="field-route_sections" data-route-add>添加路段</button>
 <button type="button" class="button secondary" data-route-import>导入 CSV</button>
 <a class="text-button" href="/api/route-table-template" download="勘测路段模板.csv">下载勘测表模板 ↓</a></div>${rows.join('')}</fieldset>`;
}
const beamZoneFields = [['start_m', '起点 / m'], ['end_m', '终点 / m'], ['added_ei_kNm2', '新增抗弯刚度 / kN·m²']];
function beamZoneRows() {
    if ('beam_reinforcements' in editor.model)
        return Array.isArray(editor.model.beam_reinforcements) ? editor.model.beam_reinforcements : [];
    const values = [editor.model.beam_reinforcement_front_m, editor.model.beam_reinforcement_rear_m, editor.model.beam_reinforcement_ei];
    return values.some(value => String(value ?? '').trim()) ? [Object.fromEntries(beamZoneFields.map(([key], i) => [key, values[i]]))] : [];
}
function beamZoneProblem() {
    const error = (index, key, message) => ({ index, key, message: `第 ${index + 1} 段${message}` });
    if ('beam_reinforcements' in editor.model && !Array.isArray(editor.model.beam_reinforcements))
        return { index: 0, key: 'start_m', message: '须按行填写加强区' };
    const pitch = Number(editor.model.a_m), length = Number(editor.model.n) * pitch;
    const snap = (value) => {
        if (pitch <= 0 || !Number.isFinite(pitch))
            return value;
        const station = Math.round(value / pitch) * pitch;
        return Math.abs(station - value) <= 1e-10 ? station : value;
    };
    const sections = [];
    for (const [index, row] of beamZoneRows().entries()) {
        for (const [key, label] of beamZoneFields) {
            const value = row?.[key];
            if (typeof value === 'boolean' || !String(value ?? '').trim() || !Number.isFinite(Number(value)))
                return error(index, key, `须填写有效的${label.split(' / ')[0]}`);
        }
        const start = snap(Number(row.start_m)), end = snap(Number(row.end_m));
        if (start < 0 || start >= length)
            return error(index, 'start_m', '起点须在车架计算范围内');
        if (end <= start || end > length)
            return error(index, 'end_m', '终点须大于起点，且在车架范围内');
        if (Number(row.added_ei_kNm2) <= 0)
            return error(index, 'added_ei_kNm2', '新增抗弯刚度须大于零');
        sections.push({ index, start, end });
    }
    sections.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < sections.length; i++) {
        if (sections[i].start < sections[i - 1].end)
            return error(sections[i].index, 'start_m', `与第 ${sections[i - 1].index + 1} 段重叠，请拆成相邻区间`);
    }
}
function setBeamZoneRows(input, rows) {
    input.beam_reinforcements = rows;
    for (const key of ['beam_reinforcement_front_m', 'beam_reinforcement_rear_m', 'beam_reinforcement_ei'])
        delete input[key];
}
function beamZonesHTML(label) {
    const rows = beamZoneRows().map((row, index) => `<tr><th scope="row">${index + 1}</th>${beamZoneFields.map(([key, name]) => `<td><input type="number" step="any" min="0" data-beam-zone="${index}" data-zone-key="${key}" aria-label="第 ${index + 1} 段${esc(name)}" value="${esc(row?.[key] ?? '')}"></td>`).join('')}
  <td><button class="text-button" type="button" data-zone-remove="${index}" aria-label="移除第 ${index + 1} 段">移除</button></td></tr>`);
    const table = rows.length ? `<div class="suspension-table"><table><thead><tr><th scope="col">段</th>
  ${beamZoneFields.map(([, name]) => `<th scope="col">${esc(name)}</th>`).join('')}<th scope="col">操作</th></tr></thead>
  <tbody>${rows.join('')}</tbody></table></div>` : '';
    return `<fieldset class="field wide route-input beam-zones ${invalidKeys.has('beam_reinforcements') ? 'invalid' : ''}" data-field="beam_reinforcements">
  <legend>${esc(label)}</legend><p>有分载梁时，填距前端横梁的起点、终点和该段新增的等效抗弯刚度。各段可相邻，区间须互不重叠。</p>
  ${table}<button type="button" class="button secondary" id="field-beam_reinforcements" data-zone-add>添加加强段</button></fieldset>`;
}
// 分组总览：沿用老界面「参数分组并列面板」布局，一屏查看/填写全部参数。
// 复用 #form 元素与其 oninput 事件委托，校验仍走 validateAll（出错自动切回分步定位）。
function navigation(active) {
    const pages = availablePages();
    return pages.map((value, i) => `<button type="button" class="${value === active ? 'active' : ''}" aria-current="${value === active ? 'step' : 'false'}" data-page="${value}"><span>${String(i + 1).padStart(2, '0')}</span>${fields[value].title}</button>`).join('');
}
function updateStepStates() {
    const steps = document.querySelectorAll('#nav [data-page]');
    let done = 0;
    steps.forEach(el => {
        const group = fields[Number(el.dataset.page)];
        const count = missingOf(group).length;
        const disabled = group === fields[4] && !editor.model.beam_enabled;
        const complete = !disabled && !count && visibleFields(group).some(f => editor.model[f[0]] !== undefined);
        el.classList.toggle('optional', disabled);
        if (complete)
            done++;
        el.classList.toggle('complete', complete);
        el.title = group.title + ' · ' + (disabled ? '未启用' : count ? '待检查 ' + count + ' 项' : '已填写');
    });
    $('#nav-total').textContent = '已填 ' + done + ' 组';
    $('#nav-total').title = '仅统计启用的参数组，填写完成不表示校核通过';
}
function showGuide(show) {
    $('#guide-toggle').setAttribute('aria-expanded', String(show));
    $('#guide-panel').classList.toggle('is-open', show);
}
function groupDescription(i) { return explicitLayout() && i === 3 ? '按实际油路标出每个悬架所属的回路。' : explicitLayout() && i === 7 ? '填写当前工况的纵横坡，可另行录入多个路段。' : fields[i].desc; }
function beamCoordinateTool(group) {
    if (group !== fields[4] || editor.model.beam_enabled !== true)
        return '';
    return '<div class="beam-coordinate-tool field wide"><span>原资料以货物重心或车组中点为起点时，可先换算托架位置。</span><button class="button secondary" type="button" data-open-support-conversion>换算托架坐标</button></div>';
}
const profileStatusFields = ['n', 'm2_t', 'a_m', 'column_count', 'b_m', 'd_m', 'H0_m', 'H2_m', 'tyre_curve', 'hydraulic_pressure_curve', 'accumulator_pv_curve'];
function vehicleReferenceHTML(early) {
    const statusKey = editor.model.vehicle_reference_kind;
    const category = statusKey === 'legacy_reference' ? '旧库车型参考' : statusKey === 'personal' ? '我的实车配置' :
        statusKey === 'project_file' ? '工程车型参考' : '未选择车型';
    const vehicle = String(editor.model.vehicle_name ?? '').trim();
    const source = String(editor.model.case_vehicle_source ?? '').trim();
    const isFilled = (key) => String(editor.model[key] ?? '').trim() !== '';
    const present = profileStatusFields.filter(isFilled);
    const needed = ['n', 'm2_t', 'a_m', 'd_m', 'H2_m', 'H0_m'].filter(key => !isFilled(key));
    const note = vehicle || statusKey ?
        `<p>已填：${esc(present.map(k => fieldNames[k] || k).join('、') || '暂无')}。</p>
    <p>${needed.length ? '仍缺：' + esc(needed.map(k => fieldNames[k] || k).join('、')) + '。' : '车辆基础项已填，其他项目见计算前检查。'}</p>` :
        '<p>可先套用旧库车型参考或我的实车配置，也可稍后手填。</p>';
    return `<section class="field wide vehicle-reference" data-vehicle-reference="${early ? 'early' : 'profile'}">
  <header><strong>${esc(vehicle || '先选车型或车组')}</strong><span>${esc(category)}</span>
   <button type="button" class="button secondary" data-open-vehicles>${vehicle ? '查看或切换' : '选择车型或车组'}</button></header>
  ${source ? `<p>资料来源：${esc(source)}</p>` : ''}${note}</section>`;
}
function updateVehicleReferences() {
    document.querySelectorAll('[data-vehicle-reference]').forEach(node => {
        node.outerHTML = vehicleReferenceHTML(node.dataset.vehicleReference === 'early');
    });
}
function groupInputHTML(group, visible) {
    if (group === fields[2])
        return vehicleReferenceHTML(false) + visible.map(fieldHTML).join('');
    if (group !== fields[0])
        return beamCoordinateTool(group) + visible.map(fieldHTML).join('');
    const open = caseDocumentFields.some(([key]) => invalidKeys.has(key)) || (!overviewMode && matchMedia('(min-height:810px) and (min-width:1150px)').matches);
    return vehicleReferenceHTML(true) + visible.filter(([key]) => !caseDocumentKeys.has(key)).map(fieldHTML).join('') +
        `<details class="case-documents field wide" ${open ? 'open' : ''}><summary>方案与资料出处 <small>选填</small></summary>
   <div class="case-document-fields">${caseDocumentFields.map(fieldHTML).join('')}</div></details>`;
}
const SCHEMATIC_PAGES = new Set([1, 2, 4, 5]);
function schematicProblems() {
    const problems = new Set();
    if (overviewMode)
        return problems;
    for (const field of visibleFields(fields[page])) {
        if (fieldProblem(field))
            problems.add(field[0]);
    }
    return problems;
}
function syncSchematicFocus() {
    const host = $('#page-schematic');
    if (!host)
        return;
    const active = document.activeElement;
    const key = active && active.dataset ? active.dataset.key : undefined;
    host.querySelectorAll('.sch-part.is-focus').forEach((el) => el.classList.remove('is-focus'));
    if (!key)
        return;
    host.querySelectorAll(`.sch-part[data-sch-field="${key}"]`).forEach((el) => el.classList.add('is-focus'));
}
function updateSchematic() {
    const host = $('#page-schematic');
    if (!host)
        return;
    const art = $('#transport-art');
    const show = !overviewMode && SCHEMATIC_PAGES.has(page);
    if (art)
        art.style.display = show ? 'none' : '';
    host.hidden = !show;
    const workspace = document.querySelector('.input-workspace');
    if (workspace)
        workspace.classList.toggle('has-schematic', show);
    if (!show) {
        host.innerHTML = '';
        return;
    }
    host.innerHTML = '<div class="sch-cap"><span>本页示意</span><em>点标注定位参数</em></div>' + renderSchematic(page, editor.model, schematicProblems());
    syncSchematicFocus();
}
function renderOverview() {
    $('#form').classList.add('overview');
    $('#form').innerHTML = fields.map((group, i) => {
        const visible = visibleFields(group);
        if (!visible.length)
            return '';
        return `<section class="overview-group" id="group-${i}"><div class="overview-group-head"><span class="overview-group-no">${String(i + 1).padStart(2, '0')}</span><div><h3>${esc(group.title)}</h3><p>${esc(groupDescription(i))}</p></div></div><div class="overview-fields">${groupInputHTML(group, visible)}</div></section>`;
    }).join('');
    $('#step-label').textContent = '分组总览';
    $('#step-title').textContent = '全部参数';
    $('#step-desc').textContent = '点击左侧步骤可直接定位到对应参数组。';
    $('#guide-title').textContent = '总览填写';
    $('#guide-text').textContent = '所有参数集中在一屏。点击「开始计算」时会逐组校验，如有遗漏将自动定位到对应分组。';
    $('#guide-req-title').textContent = '填写提示';
    $('#guide-list').innerHTML = '<li>数值项请按车辆与货物资料逐项填写。</li><li>相关计算关闭时，其下属参数无需填写。</li>';
    $('#guide-next').textContent = '可随时切回分步模式，获得逐步填写指引。';
    $('#progress').style.width = '100%';
    $('#counter').textContent = `共 ${availablePages().length} 组`;
    $('#nav').innerHTML = navigation(0);
    updateStepStates();
    $('#form').dispatchEvent(new Event('scroll'));
    $('.form-footer').hidden = true;
    $('#page-error').hidden = true;
    updateSchematic();
}
const incompleteNumber = '数字未输入完整';
function render() {
    renderInputs();
    // A number control sanitizes an invalid saved value to an empty display.
    // Do not show an inherited rating while the field still needs correction.
    for (const input of Array.from(document.querySelectorAll('#form input[type=number]'))) {
        if (input.defaultValue !== incompleteNumber)
            continue;
        const fallback = input.placeholder;
        input.placeholder = incompleteNumber;
        // The sanitized control is already empty, so deletion emits no native input.
        const clear = (event) => {
            if (!['Backspace', 'Delete'].includes(event.key) || event.isComposing || input.value || input.validity.badInput)
                return;
            event.preventDefault();
            input.dispatchEvent(new Event('input', { bubbles: true }));
        };
        input.addEventListener('keydown', clear);
        input.addEventListener('input', () => {
            input.removeEventListener('keydown', clear);
            input.placeholder = fallback;
        }, { once: true });
    }
}
function renderInputs() {
    showGuide(false);
    $('#input-page').dataset.page = overviewMode ? 'all' : String(page);
    $('#pick-vehicle').hidden = overviewMode || ![0, 2].includes(page);
    if ($('#form').dataset.step !== $('#input-page').dataset.page)
        $('#form').scrollTop = 0;
    $('#form').dataset.step = $('#input-page').dataset.page;
    $('#step-check-status').textContent = '';
    renderPracticeNotice();
    scheduleCheck();
    if (overviewMode) {
        $('#current-project').textContent = exampleProjectName(editor.model.case_name || '未命名项目');
        renderOverview();
        return;
    }
    const pages = availablePages(), step = pages.indexOf(page) + 1, next = pages[step];
    const group = fields[page];
    $('#form').classList.remove('overview');
    $('.form-footer').hidden = false;
    $('#current-project').textContent = exampleProjectName(editor.model.case_name || '未命名项目');
    $('#progress').style.width = (step / pages.length * 100) + '%';
    $('#nav').innerHTML = navigation(page);
    updateStepStates();
    $('#step-label').textContent = '步骤 ' + String(step).padStart(2, '0');
    $('#step-title').textContent = explicitLayout() && page === 7 ? '道路坡度' : group.title;
    $('#step-desc').textContent = groupDescription(page);
    $('#guide-title').textContent = guidance[page][0];
    $('#guide-text').textContent = explicitLayout() && page === 3 ? '向车辆操作人员确认回路；停用悬架不分配荷载。' : guidance[page][1];
    const visible = visibleFields(group), required = visible.filter(isRequired);
    $('#guide-req-title').textContent = '本页必填 ' + required.length + ' 项（含单位）';
    updateGuide();
    $('#guide-next').textContent = next === undefined ? '确认参数后开始计算。' : '下一步：' + fields[next].title + '。';
    $('#counter').textContent = `${step} / ${pages.length}`;
    $('#form').innerHTML = groupInputHTML(group, visible);
    $('#form').insertAdjacentHTML('beforeend', pageHint(group, visible.length));
    updateBeamReference();
    $('#prev').disabled = step === 1;
    $('#next').textContent = next === undefined ? '开始计算 →' : '下一步 →';
    updateSchematic();
}
function markGroup(index) {
    document.querySelectorAll('#nav button').forEach(el => {
        const current = el.dataset.page === index;
        el.classList.toggle('active', current);
        el.setAttribute('aria-current', current ? 'step' : 'false');
    });
}
function bindFormEvents(editor) {
    $('#input-checklist-list').onclick = (e) => {
        const entry = e.target.closest('[data-issue-page]');
        if (!entry)
            return;
        $('#input-checklist').open = false;
        openInputPage(Number(entry.dataset.issuePage), entry.dataset.issueKey);
    };
    $('#guide-list').onclick = e => { const b = e.target.closest('[data-guide-field]'); if (b) {
        showGuide(false);
        focusInvalidField(b.dataset.guideField);
    } };
    $('#pick-vehicle').onclick = () => openLibrary('vehicle');
    $('#guide-toggle').onclick = () => showGuide(!$('#guide-panel').classList.contains('is-open'));
    $('#close-guide').onclick = () => { showGuide(false); $('#guide-toggle').focus(); };
    document.addEventListener('click', event => {
        if (!event.target.closest('#guide-toggle,#guide-panel'))
            showGuide(false);
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && $('#guide-panel').classList.contains('is-open'))
            $('#close-guide').click();
    });
    $('#toggle-view').onclick = () => { editor.nextNavigation(); overviewMode = !overviewMode; invalidKeys = new Set(); $('#page-error').hidden = true; $('#toggle-view').textContent = overviewMode ? '分步视图' : '分组总览'; render(); };
    $('#form').addEventListener('focusin', () => syncSchematicFocus());
    $('#form').addEventListener('focusout', () => syncSchematicFocus());
    $('#page-schematic').onclick = (e) => {
        const target = e.target.closest?.('[data-sch-field]');
        if (!target)
            return;
        const wrapper = $(`#form [data-field="${target.getAttribute('data-sch-field')}"]`);
        if (!wrapper)
            return;
        wrapper.scrollIntoView({ block: 'center' });
        const input = wrapper.querySelector('input,select,textarea');
        if (input)
            input.focus({ preventScroll: true });
    };
    $('#form').addEventListener('scroll', () => {
        if (!overviewMode)
            return;
        const form = $('#form');
        const top = form.getBoundingClientRect().top;
        const groups = Array.from(form.querySelectorAll('.overview-group'));
        const atEnd = form.scrollTop + form.clientHeight >= form.scrollHeight - 1;
        const selected = atEnd ? groups[groups.length - 1] : groups.find(el => el.getBoundingClientRect().bottom > top + 12);
        if (selected)
            markGroup(selected.id.slice(6));
    }, { passive: true });
    $('#nav').onclick = e => {
        const button = e.target.closest('[data-page]');
        if (!button)
            return;
        if (overviewMode) {
            const group = $('#group-' + button.dataset.page);
            group?.scrollIntoView({ block: 'start' });
            markGroup(button.dataset.page);
            return;
        }
        void openInputPage(Number(button.dataset.page));
    };
    const twinGapKeys = ['twin_left_track_m', 'twin_clear_gap_m', 'twin_right_track_m'];
    $('#form').oninput = e => {
        const next = { ...editor.model };
        let key = e.target.dataset.key;
        // Number controls report "" for both a deliberate clear and unfinished
        // exponent/sign input. Keep the latter invalid across renders and drafts.
        const valueText = e.target.validity?.badInput && key !== 'n' && key !== 'n1'
            ? incompleteNumber : e.target.value;
        if (e.target.dataset.beamZone !== undefined) {
            key = 'beam_reinforcements';
            const rows = [...beamZoneRows()], i = Number(e.target.dataset.beamZone);
            rows[i] = { ...rows[i], [e.target.dataset.zoneKey]: valueText };
            setBeamZoneRows(next, rows);
        }
        else if (e.target.dataset.routeRow !== undefined) {
            key = 'route_sections';
            const rows = [...routeRows()], i = Number(e.target.dataset.routeRow);
            rows[i] = { ...rows[i], [e.target.dataset.routeKey]: e.target.value };
            next[key] = rows;
        }
        else if (e.target.dataset.circuitRating !== undefined) {
            key = 'circuit_suspension_limits_kN';
            const value = next[key];
            const ratings = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
            next[key] = { ...ratings, [e.target.dataset.circuitRating]: valueText };
        }
        else if (e.target.dataset.spring !== undefined) {
            key = 'circuit_springs';
            const group = e.target.dataset.spring, property = e.target.dataset.property;
            const current = next[key] || {};
            next[key] = { ...current, [group]: { ...current[group], [property]: valueText } };
        }
        else if (e.target.dataset.stopPropertyRow !== undefined) {
            key = 'collapse_stop_properties';
            const rows = [...next[key]], index = Number(e.target.dataset.stopPropertyRow);
            const property = e.target.dataset.stopPropertyKey;
            if (property === 'position') {
                const [axle, column] = e.target.value.split(':').map(Number);
                rows[index] = { ...rows[index], axle: axle || 0, column: column || 0 };
            }
            else
                rows[index] = { ...rows[index], [property]: valueText };
            next[key] = rows;
        }
        else if (e.target.dataset.stopStation !== undefined) {
            key = 'collapse_stop_grid';
            const n = Number(next.n), columns = columnCount(), station = Number(e.target.dataset.stopStation), column = Number(e.target.dataset.column);
            const current = Array.isArray(next[key]) ? next[key] : [];
            const rows = Array.from({ length: n }, (_, i) => Array.isArray(current[i]) && current[i].length === columns ? [...current[i]] : Array(columns).fill(null));
            rows[station][column] = String(e.target.value).trim();
            next[key] = rows;
        }
        else if (e.target.dataset.station !== undefined || e.target.dataset.suspensionRow !== undefined) {
            const size = layoutSize();
            const assignment = e.target.value;
            if (!size || !assignment)
                return;
            key = 'suspension_grid';
            const { axles, columns } = size, batch = e.target.dataset.suspensionRow !== undefined;
            const station = Number(batch ? e.target.dataset.suspensionRow : e.target.dataset.station);
            const current = Array.isArray(next[key]) ? next[key] : [];
            const rows = Array.from({ length: axles }, (_, i) => typeof current[i] === 'string' ? current[i].slice(0, columns).padEnd(columns, '?') : '?'.repeat(columns));
            if (batch)
                rows[station] = assignment.repeat(columns);
            else {
                const column = Number(e.target.dataset.column), row = rows[station];
                rows[station] = row.slice(0, column) + assignment + row.slice(column + 1);
            }
            next[key] = rows;
            document.querySelectorAll(`[data-station="${station}"]`).forEach(select => {
                const state = suspensionState(rows[station][Number(select.dataset.column)]);
                select.value = state;
                select.dataset.suspensionState = state;
            });
            if (batch)
                e.target.value = '';
        }
        else {
            if (!key)
                return;
            const previous = next[key];
            // Refuse the transition before resizing the grid or discarding any stops.
            if (next.twin_trailer_enabled && (key === 'column_count' || key === 'circuit_count') &&
                e.target.value !== twinLayout[key]) {
                e.target.value = previous;
                paintProjectState('横向拼车需要四纵列、六回路。请先关闭横向拼车，再调整布置。', true);
                return;
            }
            next[key] = ['manual', 'acc_on', 'beam_enabled', 'explicit_layout', 'collapse_enabled', 'route_loads_enabled', 'trailer_outline_enabled', 'twin_trailer_enabled'].includes(key) ? e.target.value === 'true' : valueText;
            if (key === 'twin_trailer_enabled' && next[key] === true) {
                // On an explicit mode change use the three visible, valid spacings.
                // Opening a contradictory saved twin model still goes through the solver check.
                const gaps = columnGaps(next.column_gaps_m);
                if (gaps.length === 3 && gaps.every(v => Number.isFinite(v) && v > 0))
                    twinGapKeys.forEach((name, i) => next[name] = gaps[i]);
                Object.assign(next, twinLayout);
                next.explicit_layout = true;
                if (!next.hydraulic_interconnects)
                    next.hydraulic_interconnects = '';
                alignLayoutRows(next);
            }
            // Only an explicit geometry edit supersedes a legacy redundant measurement.
            if (next.twin_trailer_enabled && twinGapKeys.includes(key)) {
                const gaps = twinGapKeys.map(k => next[k]);
                if (gaps.every(v => Number.isFinite(Number(v)) && Number(v) > 0))
                    next.column_gaps_m = gaps.join('，');
            }
            if (key === 'circuit_count' && next[key] === '6回路') {
                next.column_count = '4纵列';
                next.explicit_layout = true;
                alignLayoutRows(next);
            }
            if (key === 'n' && Number(previous) !== Number(next.n))
                editor.axleCountPending = true;
            if (key === 'column_count' && previous !== next[key]) {
                alignLayoutRows(next);
                const prevColumns = Number(String(previous ?? '').replace(/[^0-9]/g, ''));
                if (next.column_count === '2纵列' && prevColumns > 2)
                    next.explicit_layout = true;
            }
            if (key === 'collapse_gap_mm')
                document.querySelectorAll('[data-stop-station]').forEach(input => input.placeholder = e.target.value || '—');
        }
        // A previously ignored placeholder must not become a hidden invalid
        // required field when switching from an explicit grid to standard support.
        if (!standardInput(editor.model) && standardInput(next) && next.n1 != null)
            next.n1 = importedDecimal(next.n1) ?? '';
        syncDerivedStandard(next);
        if (!standardInput(next) && next.route_loads_enabled && !windMethods.includes(next.route_wind_mode))
            next.route_wind_mode = pendingWind;
        applyEdit(next);
        if (key === 'suspension_grid') {
            $('#suspension-counts').innerHTML = suspensionCountsHTML();
            const stopGrid = $('[data-field="collapse_stop_grid"]');
            if (stopGrid)
                stopGrid.outerHTML = mechanicalStopGridHTML('逐悬架限位下沉量');
            const stopProperties = $('[data-field="collapse_stop_properties"]');
            if (stopProperties)
                stopProperties.outerHTML = stopPropertiesHTML('分位置填写限位参数');
        }
        const derived = $('#field-n2');
        if (derived && !explicitLayout())
            derived.value = String(editor.model.n2 ?? '');
        $('#step-check-status').textContent = '';
        const layoutPreview = $('#layout-preview');
        if (layoutPreview) {
            layoutPreview.hidden = true;
            $('#layout-check-status').textContent = '';
        }
        const visible = visibleFields(fields[page]);
        for (const field of visible) {
            const changedField = field[0];
            if (invalidKeys.has(changedField) && !fieldProblem(field)) {
                invalidKeys.delete(changedField);
                $(`[data-field="${changedField}"]`)?.classList.remove('invalid');
            }
        }
        showPageError(visible.filter(f => invalidKeys.has(f[0])));
        if (key === 'case_name')
            $('#current-project').textContent = e.target.value || '未命名项目';
        updateVehicleReferences();
        if (['manual', 'acc_on', 'beam_enabled', 'column_count', 'explicit_layout', 'collapse_enabled', 'route_loads_enabled', 'route_wind_mode', 'circuit_count', 'trailer_outline_enabled', 'twin_trailer_enabled'].includes(key))
            render();
        else {
            if (!overviewMode)
                updateGuide();
            updateBeamReference();
            updateSchematic();
        }
    };
    $('#form').onclick = e => {
        if (e.target.closest('[data-open-vehicles]')) {
            openLibrary('vehicle');
            return;
        }
        const next = { ...editor.model };
        if (e.target.closest('[data-reset-standard-offset]')) {
            if (standardInput(editor.model)) {
                delete next.yg_mm;
                invalidKeys.delete('yg_mm');
                applyEdit(next);
                render();
                $('#field-yg_mm')?.focus();
            }
            return;
        }
        const addStop = e.target.closest('[data-add-stop-property]'), removeStop = e.target.closest('[data-remove-stop-property]');
        const clearStops = e.target.closest('[data-reset-stop-properties]');
        if (addStop || removeStop || clearStops) {
            const key = 'collapse_stop_properties';
            const rows = Array.isArray(editor.model[key]) ? [...editor.model[key]] : [];
            if (addStop)
                rows.push({});
            else if (removeStop)
                rows.splice(Number(removeStop.dataset.removeStopProperty), 1);
            next[key] = clearStops ? [] : rows;
            invalidKeys.delete(key);
            applyEdit(next);
            render();
            $('[data-field="collapse_stop_properties"]').open = true;
            if (addStop)
                $(`[data-stop-property-row="${rows.length - 1}"][data-stop-property-key="position"]`)?.focus();
            else
                $('[data-add-stop-property]')?.focus();
            return;
        }
        if (e.target.closest('[data-reset-circuit-ratings]')) {
            delete next.circuit_suspension_limits_kN;
            invalidKeys.delete('circuit_suspension_limits_kN');
            applyEdit(next);
            render();
            $('#field-circuit_suspension_limits_kN')?.focus();
            return;
        }
        if (e.target.closest('[data-route-import]')) {
            openRouteImport();
            return;
        }
        if (e.target.closest('[data-open-support-conversion]')) {
            openSupportConversion();
            return;
        }
        if (e.target.closest('[data-check-layout]')) {
            const request = editor.nextNavigation();
            if (validatePage())
                void verifyLayout(request, true);
            return;
        }
        const addZone = e.target.closest('[data-zone-add]'), removeZone = e.target.closest('[data-zone-remove]');
        if (addZone || removeZone) {
            const rows = [...beamZoneRows()];
            if (addZone)
                rows.push({ start_m: '', end_m: '', added_ei_kNm2: '' });
            else
                rows.splice(Number(removeZone.dataset.zoneRemove), 1);
            setBeamZoneRows(next, rows);
            applyEdit(next);
            if (!beamZoneProblem())
                invalidKeys.delete('beam_reinforcements');
            render();
            showPageError(visibleFields(fields[page]).filter(field => invalidKeys.has(field[0])));
            (addZone ? $(`[data-beam-zone="${rows.length - 1}"][data-zone-key="start_m"]`) : $('#field-beam_reinforcements'))?.focus();
            return;
        }
        const add = e.target.closest('[data-route-add]'), remove = e.target.closest('[data-route-remove]');
        if (!add && !remove)
            return;
        const rows = [...routeRows()];
        if (add)
            rows.push({ name: '', longitudinal_pct: '', cross_pct: '' });
        else
            rows.splice(Number(remove.dataset.routeRemove), 1);
        next.route_sections = rows;
        invalidKeys.delete('route_sections');
        applyEdit(next);
        render();
        showPageError(visibleFields(fields[page]).filter(f => invalidKeys.has(f[0])));
        if (add)
            $(`[data-route-row="${rows.length - 1}"][data-route-key="name"]`)?.focus();
        else
            $('#field-route_sections')?.focus();
    };
    $('#form').onchange = e => {
        if (e.target.dataset.key !== 'n' || !editor.axleCountPending)
            return;
        commitAxleCount();
        if (overviewMode && explicitLayout())
            render();
    };
    $('#prev').onclick = () => { const previous = availablePages().filter(i => i < page).pop(); if (previous !== undefined)
        void openInputPage(previous); };
    $('#next').onclick = () => {
        const next = availablePages().find(i => i > page);
        if (next !== undefined)
            openInputPage(next);
        else
            void run();
    };
}
bindFormEvents(editor);
const routeImportDialog = document.querySelector('#route-import');
const routeImportFile = document.querySelector('#route-import-file');
const routeImportMode = document.querySelector('#route-import-mode');
const routeImportStatus = document.querySelector('#route-import-status');
const routeImportApply = document.querySelector('#route-import-apply');
let routeImportRequest = 0;
let routeImport = null;
function showRouteImportStatus(message = '', error = false) {
    routeImportStatus.textContent = message;
    routeImportStatus.classList.toggle('error', error);
}
function resetRouteImport() {
    routeImportRequest++;
    routeImport = null;
    $('#route-import-preview').hidden = true;
    routeImportApply.disabled = true;
    showRouteImportStatus();
}
function openRouteImport() {
    resetRouteImport();
    routeImportFile.value = '';
    routeImportMode.value = 'append';
    routeImportApply.textContent = '追加路段';
    routeImportDialog.showModal();
}
function routeImportDraft() {
    if (!routeImport || routeImport.modelRevision !== editor.revision || !routeImportDialog.open)
        return;
    const replacing = routeImportMode.value === 'replace';
    if (!replacing && editor.model.route_sections != null && !Array.isArray(editor.model.route_sections)) {
        showRouteImportStatus('现有路段格式有误，请改用替换方式。', true);
        return;
    }
    const existing = replacing ? [] : routeRows();
    const rows = [...existing, ...routeImport.rows.map(row => row.values)];
    const modelSize = new TextEncoder().encode(JSON.stringify({ ...editor.model, route_sections: rows })).byteLength;
    if (modelSize > routeImport.max_model_bytes) {
        showRouteImportStatus('写入后将超出单个模型的容量。可拆分勘测表，分别保存和计算。', true);
        return;
    }
    const problem = routeSectionProblem(rows);
    if (problem) {
        const incoming = routeImport.rows[problem.index - existing.length];
        const fieldMessage = problem.message.replace(/^第 \d+ 路段/, '路段');
        showRouteImportStatus(incoming ? `CSV 第 ${incoming.line} 行：${fieldMessage}` : `现有${problem.message}。修正后再追加，或改用替换方式。`, true);
        return;
    }
    const count = routeImport.rows.length;
    showRouteImportStatus(replacing ? `将用表中 ${count} 个路段替换现有 ${routeRows().length} 个路段。` : `将追加 ${count} 个路段，合计 ${rows.length} 个。`);
    return { rows, first: existing.length };
}
function updateRouteImportMode() {
    routeImportApply.textContent = routeImportMode.value === 'replace' ? '替换路段' : '追加路段';
    routeImportApply.disabled = !routeImportDraft();
}
routeImportMode.onchange = updateRouteImportMode;
routeImportFile.onchange = async () => {
    resetRouteImport();
    const file = routeImportFile.files?.[0];
    if (!file)
        return;
    const request = routeImportRequest, current = editor.revision;
    const active = () => request === routeImportRequest && current === editor.revision && routeImportDialog.open;
    showRouteImportStatus('正在读取勘测表…');
    try {
        const response = await fetch('/api/route-table', { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: file });
        const data = await response.json();
        if (!active())
            return;
        if (!response.ok)
            throw Error(data.error || '无法读取勘测表');
        const values = (row) => routeSectionFields.map(([key]) => `<td>${esc(row[key] === '-' ? '未测' : row[key] ?? '沿用')}</td>`).join('');
        $('#route-import-preview tbody').innerHTML = data.rows.map(({ line, values: row }) => `<tr><td>${line}</td><th scope="row">${esc(row.name)}</th>${values(row)}</tr>`).join('');
        $('#route-import-preview').hidden = false;
        routeImport = { rows: data.rows, max_model_bytes: data.max_model_bytes, modelRevision: current };
        updateRouteImportMode();
    }
    catch (error) {
        if (active())
            showRouteImportStatus(error instanceof TypeError ? '暂时无法连接计算服务。' : String(error.message || '无法读取勘测表'), true);
    }
};
routeImportApply.onclick = () => {
    const draft = routeImportDraft();
    if (!draft)
        return;
    invalidKeys.delete('route_sections');
    routeImportDialog.close();
    applyEdit({ ...editor.model, route_sections: draft.rows });
    render();
    showPageError(visibleFields(fields[page]).filter(field => invalidKeys.has(field[0])));
    $(`[data-route-row="${draft.first}"][data-route-key="name"]`)?.focus();
};
const supportConversionDialog = document.querySelector('#support-conversion');
const supportConversionForm = document.querySelector('#support-conversion-form');
let conversionRequest = 0;
let supportConversion = null;
function resetSupportConversion() {
    conversionRequest++;
    supportConversion = null;
    $('#support-conversion-status').textContent = '';
    $('#support-conversion-status').classList.remove('error');
    $('#support-conversion-preview').hidden = true;
    $('#support-conversion-apply').disabled = true;
}
function openSupportConversion() {
    if (supportConversionDialog.open)
        return;
    supportConversionForm.reset();
    resetSupportConversion();
    supportConversionDialog.showModal();
}
supportConversionForm.oninput = resetSupportConversion;
$('#support-conversion-close').onclick = () => supportConversionDialog.close();
supportConversionForm.onsubmit = async (event) => {
    event.preventDefault();
    resetSupportConversion();
    const request = conversionRequest, current = editor.revision;
    const active = () => request === conversionRequest && current === editor.revision && supportConversionDialog.open;
    const status = $('#support-conversion-status');
    const form = new FormData(supportConversionForm);
    const payload = {
        n: editor.model.n, a_m: editor.model.a_m, beam_cargo_xg_mm: editor.model.beam_cargo_xg_mm,
        reference: form.get('reference'), position_unit: form.get('position_unit'),
        positions: String(form.get('positions') ?? '').trim(),
        elevations: String(form.get('elevations') ?? '').trim(), height_unit: form.get('height_unit')
    };
    status.textContent = '正在换算…';
    try {
        const response = await WorkbenchApi.post('/api/beam-support-conversion', payload);
        const result = await response.json();
        if (!active())
            return;
        if (!response.ok)
            throw Error(friendlyError(result.error || '坐标换算失败'));
        const metres = (value) => Number(value.toFixed(6));
        $('#support-conversion-reference').textContent = `车架计算长度 ${metres(result.length_m)} m · 货物重心距前端 ${metres(result.cargo_x_m)} m。下表按车头至车尾排序，高差以首尾托架底面连线为准。`;
        $('#support-conversion-preview tbody').innerHTML = result.supports.map(point => `<tr><th scope="row">${point.source_row}</th><td>${point.source_offset} ${esc(payload.position_unit)}</td><td>${metres(point.x_m)}</td><td>${Number(point.offset_mm.toFixed(3))}</td></tr>`).join('');
        $('#support-conversion-preview').hidden = false;
        $('#support-conversion-apply').disabled = false;
        status.textContent = '';
        supportConversion = { result, modelRevision: current };
    }
    catch (error) {
        if (!active())
            return;
        status.textContent = error instanceof TypeError ? '暂时无法连接计算服务。' : String(error.message || '无法完成坐标换算');
        status.classList.add('error');
    }
};
$('#support-conversion-apply').onclick = () => {
    if (!supportConversion || supportConversion.modelRevision !== editor.revision || !supportConversionDialog.open)
        return;
    const values = supportConversion.result.fields;
    const next = { ...editor.model };
    for (const key of ['beam_front_m', 'beam_rear_m', 'beam_extra_supports']) {
        next[key] = values[key];
        invalidKeys.delete(key);
    }
    resetSupportConversion();
    supportConversionDialog.close();
    applyEdit(next);
    render();
    showPageError(visibleFields(fields[page]).filter(field => invalidKeys.has(field[0])));
    focusInvalidField('beam_front_m');
};
function projectFileStem(input) {
    const name = String(input?.case_name || '运输模型').replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').replace(/[. ]+$/g, '') || '运输模型';
    return (trainingModel(input) ? '练习-' : '') + name;
}
function download(name, data) { let a = document.createElement('a'); let url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 600000); }
let recoveryPage = [];
let recoveryWork = Promise.resolve(), recoveryTimer, recoverySource = '', bridgeConnected = false;
const projectDialog = document.querySelector('#project-unsaved');
const reviewVerifyDialog = document.querySelector('#review-verify');
const recoveryDialog = document.querySelector('#project-recovery');
let recoveryItems = [], selectedRecovery = '', recoveryLoading = false;
let verifiedReview = null;
function desktopProjects() {
    const api = window.pywebview?.api;
    return typeof api?.open_project === 'function' ? api : undefined;
}
function paintProjectState(message = '', error = false) {
    const status = $('#project-file-status');
    status.textContent = message || (editor.projectLocation ? `${editor.projectLocation.name} · ${editor.changed ? '未保存' : '已保存'}` : editor.changed ? '模型尚未保存' : '');
    status.title = message || (editor.projectLocation?.path ?? '');
    status.classList.toggle('project-error', error);
}
function queueRecovery(work, failure) {
    recoveryWork = recoveryWork.then(work).catch(() => paintProjectState(failure, true));
    return recoveryWork;
}
function recoverySnapshot() {
    const model = { ...structuredClone(editor.model), format: MODEL_FORMAT, schema_version: MODEL_VERSION };
    if (editor.axleCountPending)
        alignLayoutRows(model);
    WorkbenchApi.checkNumbers(model);
    return { model, page, source_name: editor.projectLocation?.name || recoverySource };
}
function forgetReloadDraft() {
    try {
        sessionStorage.removeItem(reloadDraftKey);
    }
    catch {
        paintProjectState('无法清理重载暂存，请在刷新前保存工程。', true);
    }
}
function scheduleRecovery() {
    if (!editor.changed || recoveryTimer !== undefined || typeof desktopProjects()?.write_recovery !== 'function')
        return;
    recoveryTimer = window.setTimeout(() => {
        recoveryTimer = undefined;
        void queueRecovery(async () => {
            const api = desktopProjects();
            if (!editor.changed || !api)
                return;
            const draft = recoverySnapshot();
            const response = await api.write_recovery(draft.model, draft.page, draft.source_name, ...recoveryPage);
            if (response?.error)
                throw Error(response.error);
            forgetReloadDraft();
        }, '无法保存自动草稿，请手动保存模型。');
    }, 500);
}
function stopRecoveryTimer() {
    window.clearTimeout(recoveryTimer);
    recoveryTimer = undefined;
}
function clearActiveRecovery() {
    stopRecoveryTimer();
    const api = desktopProjects();
    if (typeof api?.clear_recovery !== 'function')
        return recoveryWork;
    return queueRecovery(async () => {
        const response = await api.clear_recovery(...recoveryPage);
        if (response?.error)
            throw Error(response.error);
        forgetReloadDraft();
    }, '无法清理上次的自动草稿。');
}
function checkOpenedProject(data) {
    if (!data || Array.isArray(data) || typeof data !== 'object')
        throw Error('模型格式无效');
    if (data.format != null && data.format !== '' && data.format !== MODEL_FORMAT)
        throw Error('请选择稳行模型文件');
    if ('stability_kind' in data && !['draft', 'case'].includes(data.stability_kind))
        throw Error('不支持的工程状态');
    const version = 'schema_version' in data ? Number(importedDecimal(data.schema_version)) : 1;
    if (!Number.isInteger(version) || version < 1)
        throw Error('模型版本信息无效');
    if (version > MODEL_VERSION)
        throw Error('此模型由更新版本保存，请升级软件后打开');
    if (data.format !== MODEL_FORMAT && !legacyProjectKeys.some(key => Object.prototype.hasOwnProperty.call(data, key)))
        throw Error('请选择包含输入参数的稳行模型文件。');
    return data;
}
var ProjectSnapshots;
(function (ProjectSnapshots) {
    function forSave(input, pending) {
        const snapshot = { ...calculationInput(structuredClone(input)), k1: FIXED_K1,
            format: MODEL_FORMAT, schema_version: MODEL_VERSION, saved_at: new Date().toISOString() };
        if ('stability_kind' in snapshot)
            snapshot.stability_kind = editor.resultModel && input === editor.model ? 'case' : 'draft';
        if (pending)
            alignLayoutRows(snapshot);
        WorkbenchApi.checkNumbers(snapshot);
        return snapshot;
    }
    ProjectSnapshots.forSave = forSave;
})(ProjectSnapshots || (ProjectSnapshots = {}));
async function saveModel(saveAs = false) {
    const snapshot = ProjectSnapshots.forSave(editor.model, editor.axleCountPending);
    const api = desktopProjects(), observed = editor.editVersion;
    if (!api) {
        download(projectFileStem(snapshot) + '.stab_model', snapshot);
        paintProjectState('请在下载位置核对文件');
        return false;
    }
    const file = await api.save_project(snapshot, saveAs, editor.projectLocation?.binding ?? null);
    if (!file)
        return false;
    editor.saved(file, observed, FIXED_K1);
    paintProjectState();
    if (!editor.changed)
        await clearActiveRecovery();
    return !editor.changed;
}
async function confirmProjectChange(action) {
    if (!editor.changed)
        return true;
    $('#project-unsaved-message').textContent = `${action}前是否保存修改？`;
    const choice = await new Promise(resolve => {
        const listeners = new AbortController();
        const finish = (event, value) => {
            event.preventDefault();
            listeners.abort();
            projectDialog.close(value);
            resolve(value);
        };
        projectDialog.addEventListener('submit', event => {
            const button = event.submitter;
            finish(event, button?.value || 'keep');
        }, { signal: listeners.signal });
        projectDialog.addEventListener('cancel', event => finish(event, 'keep'), { signal: listeners.signal });
        projectDialog.showModal();
    });
    if (choice === 'save')
        return saveModel();
    return choice === 'discard';
}
async function projectAction(work) {
    try {
        await editor.projectAction(work);
    }
    catch (error) {
        paintProjectState(friendlyError(error.message), true);
    }
}
function prepareProject(input) {
    const prepared = normalizeModel(checkOpenedProject(input));
    // Only compare a supplied value on import. During live editing n2 is derived.
    if (standardInput(prepared)) {
        if (input.n2 != null && input.n2 !== '') {
            const n2 = importedDecimal(input.n2);
            if (n2 === undefined)
                throw Error('n2 请填写有效数字');
            if (prepared.n2 !== undefined && Number(n2) !== prepared.n2)
                throw Error('编点轴数 n1 + n2 必须等于总轴数 n');
        }
        if (input.yg_mm != null && !['number', 'string'].includes(typeof input.yg_mm))
            throw Error('yg_mm 请填写有效数字');
    }
    return prepared;
}
function displayProject(input, location, recovered) {
    installProject(prepareProject(input), location, recovered);
}
function installCopy(prepared, edited = false) {
    return commitProjectSwitch(async () => desktopProjects()?.clear_project(), () => installProject(prepared, null, undefined, edited));
}
function installProject(input, location, recovered, edited = !!recovered) {
    inputIssuesRequested = false;
    paintInputIssues([]);
    editor.replaceModel(input, location, edited);
    recoverySource = recovered?.source_name ?? '';
    page = recovered && availablePages().includes(recovered.page) ? recovered.page : 0;
    overviewMode = false;
    invalidKeys = new Set();
    $('#toggle-view').textContent = '分组总览';
    if (!recovered)
        void clearActiveRecovery();
    $('#back-input').click();
    refreshModelView();
    $('#status').textContent = '待计算';
    $('#status').className = 'status';
    $('#page-error').hidden = true;
    render();
    paintProjectState();
}
function newModel() {
    return projectAction(async () => {
        if (!await confirmProjectChange('新建模型'))
            return;
        await installCopy(prepareProject(blankModel()));
        $('#field-case_name')?.focus();
    });
}
async function commitProjectSwitch(commit, install) {
    const version = editor.editVersion;
    const previous = document.body.inert;
    document.body.inert = true;
    try {
        await commit();
        if (version !== editor.editVersion)
            throw Error('当前工程已修改，已保留修改，请另存为新文件。');
        install();
    }
    finally {
        document.body.inert = previous;
    }
}
function openModel() {
    const api = desktopProjects();
    if (!api) {
        if (!editor.projectBusy)
            $('#file').click();
        return;
    }
    return projectAction(async () => {
        if (!await confirmProjectChange('打开其他模型'))
            return;
        const version = editor.editVersion;
        const file = await (api.preview_project && api.confirm_project ? api.preview_project() : api.open_project());
        if (!file)
            return;
        if (version !== editor.editVersion)
            throw Error('打开期间当前工程已修改，已取消切换。');
        const input = prepareProject(file.model);
        await commitProjectSwitch(async () => {
            if ('token' in file)
                await api.confirm_project(file.token);
        }, () => installProject(input, file.as_copy ? null : file));
    });
}
function showRecoveryStatus(message = '', error = false) {
    const status = $('#recovery-status');
    status.textContent = message;
    status.classList.toggle('error', error);
}
function updateRecoverySelection() {
    const item = recoveryItems.find(row => row.id === selectedRecovery);
    $('#recovery-restore').disabled = recoveryLoading || !item || !!item.error;
    $('#recovery-discard').disabled = recoveryLoading || !item;
    document.querySelectorAll('#recovery-list [data-recovery-id]').forEach(button => {
        button.disabled = recoveryLoading;
        button.setAttribute('aria-pressed', String(button.dataset.recoveryId === selectedRecovery));
    });
}
function renderRecoveryItems() {
    if (!recoveryItems.some(item => item.id === selectedRecovery))
        selectedRecovery = recoveryItems[0]?.id || '';
    $('#recovery-list').innerHTML = recoveryItems.map(item => {
        const date = item.saved_at ? new Date(item.saved_at).toLocaleString('zh-CN', { hour12: false }) : '';
        const details = item.error || [date, item.source_name ? '原文件 ' + item.source_name : '尚未保存为模型'].filter(Boolean).join(' · ');
        return `<button type="button" data-recovery-id="${esc(item.id)}"><strong>${esc(item.title || '无法读取的草稿')}</strong><span>${esc(details)}</span></button>`;
    }).join('');
    updateRecoverySelection();
}
async function refreshRecovery(offer = false) {
    const api = desktopProjects();
    if (typeof api?.list_recovery !== 'function' || recoveryLoading)
        return;
    recoveryLoading = true;
    updateRecoverySelection();
    if (recoveryDialog.open)
        showRecoveryStatus('正在读取草稿…');
    try {
        const response = await api.list_recovery();
        if (!Array.isArray(response))
            throw Error(response.error);
        recoveryItems = response;
        showRecoveryStatus(response.length ? '' : '没有待恢复的工程草稿。');
        if (offer && response.length && !editor.changed && !editor.projectLocation && !editor.projectBusy && !document.querySelector('dialog[open]') && $('#basis-modal').hidden) {
            recoveryDialog.showModal();
        }
    }
    catch (error) {
        recoveryItems = [];
        showRecoveryStatus(String(error.message || '无法读取工程草稿。'), true);
    }
    finally {
        recoveryLoading = false;
        renderRecoveryItems();
    }
}
function openProjectRecovery() {
    if (editor.projectBusy || recoveryDialog.open)
        return;
    $('#settings').focus();
    recoveryDialog.showModal();
    void refreshRecovery();
}
$('#recovery-list').onclick = event => {
    const row = event.target.closest('[data-recovery-id]');
    if (row) {
        selectedRecovery = row.dataset.recoveryId || '';
        updateRecoverySelection();
    }
};
$('#recovery-discard').onclick = () => projectAction(async () => {
    if (!recoveryDialog.open || !selectedRecovery || recoveryLoading)
        return;
    const response = await desktopProjects()?.discard_recovery(selectedRecovery, ...recoveryPage);
    if (response && 'cancelled' in response)
        return;
    if (response && 'error' in response) {
        showRecoveryStatus(response.error, true);
        return;
    }
    await refreshRecovery();
});
$('#recovery-restore').onclick = () => projectAction(async () => {
    const api = desktopProjects(), key = selectedRecovery;
    if (!recoveryDialog.open || !api || !key || recoveryLoading)
        return;
    recoveryDialog.close();
    if (!await confirmProjectChange('恢复草稿')) {
        recoveryDialog.showModal();
        return;
    }
    stopRecoveryTimer();
    recoveryLoading = true;
    updateRecoverySelection();
    $('#recovery-close').disabled = true;
    showRecoveryStatus('正在恢复草稿…');
    recoveryDialog.showModal();
    try {
        await recoveryWork;
        const preview = await api.preview_recovery(key);
        if ('error' in preview)
            throw Error(preview.error);
        const input = prepareProject(preview.model);
        const record = api.confirm_recovery
            ? await api.restore_recovery(key, preview.digest, true)
            : await api.restore_recovery(key, preview.digest);
        if ('error' in record)
            throw Error(record.error);
        // Keep the modal edit barrier until the old draft can no longer replace a newer checkpoint.
        try {
            installProject(input, null, record);
            if (api.confirm_recovery) {
                stopRecoveryTimer();
                const response = await api.confirm_recovery(key, preview.digest, ...recoveryPage);
                if (response?.error)
                    throw Error(response.error);
            }
        }
        finally {
            recoveryDialog.close();
            scheduleRecovery();
        }
        paintProjectState('已恢复草稿 · 待保存');
        $('#step-title')?.scrollIntoView({ block: 'nearest' });
    }
    catch (error) {
        scheduleRecovery();
        if (recoveryDialog.open)
            showRecoveryStatus(String(error.message || '无法恢复工程草稿。'), true);
        else
            paintProjectState('草稿副本已载入，接管未确认，请另存为新文件。', true);
    }
    finally {
        recoveryLoading = false;
        $('#recovery-close').disabled = false;
        updateRecoverySelection();
    }
});
recoveryDialog.addEventListener('cancel', event => { if (editor.projectBusy)
    event.preventDefault(); });
function showReviewVerifyStatus(message = '', error = false) {
    const status = $('#review-verify-status');
    status.textContent = message;
    status.classList.toggle('error', error);
}
function openReviewVerify() {
    if (editor.projectBusy || reviewVerifyDialog.open)
        return;
    verifiedReview = null;
    showReviewVerifyStatus();
    $('#review-verify-details').hidden = true;
    $('#review-verify-open').hidden = true;
    $('#settings').focus();
    reviewVerifyDialog.showModal();
}
$('#review-verify-choose').onclick = () => projectAction(async () => {
    const api = desktopProjects();
    if (!reviewVerifyDialog.open || !api?.verify_review)
        return;
    const choose = $('#review-verify-choose'), close = $('#review-verify-close');
    verifiedReview = null;
    $('#review-verify-details').hidden = true;
    $('#review-verify-open').hidden = true;
    choose.disabled = close.disabled = true;
    showReviewVerifyStatus('请选择资料包。选定后将核对文件并复算。');
    try {
        const review = await api.verify_review();
        if (!review) {
            showReviewVerifyStatus();
            return;
        }
        if ('error' in review) {
            showReviewVerifyStatus(review.error, true);
            return;
        }
        verifiedReview = review;
        $('#review-verify-project').textContent = review.project_name;
        $('#review-verify-name').textContent = review.archive_name;
        $('#review-verify-date').textContent = new Date(review.exported_at_utc).toLocaleString('zh-CN', { hour12: false });
        $('#review-verify-files').textContent = `${review.file_count} 个文件与清单一致`;
        const engine = $('#review-verify-engine'), replay = $('#review-verify-replay');
        engine.textContent = review.same_engine ? '与导出时一致' : '与导出时不同';
        engine.classList.toggle('review-difference', !review.same_engine);
        replay.textContent = review.replay === 'match' ? '结果、步骤和提示均一致' :
            review.replay === 'different' ? `存在差异（${review.differences.join('、')}）` : review.reason;
        replay.classList.toggle('review-difference', review.replay !== 'match');
        $('#review-verify-details').hidden = false;
        $('#review-verify-open').hidden = !review.model;
        showReviewVerifyStatus(review.replay === 'match' ? '核验完成。' : '文件核验通过，请查看复算对比。');
    }
    catch (error) {
        showReviewVerifyStatus(friendlyError(String(error.message || '无法核验这份资料')), true);
    }
    finally {
        choose.disabled = close.disabled = false;
        choose.focus();
    }
});
reviewVerifyDialog.addEventListener('cancel', event => { if (editor.projectBusy)
    event.preventDefault(); });
$('#review-verify-open').onclick = () => projectAction(async () => {
    if (!reviewVerifyDialog.open || !verifiedReview?.model)
        return;
    let input;
    try {
        input = prepareProject(verifiedReview.model);
    }
    catch (error) {
        showReviewVerifyStatus(friendlyError(error.message), true);
        return;
    }
    reviewVerifyDialog.close();
    if (!await confirmProjectChange('载入模型副本')) {
        reviewVerifyDialog.showModal();
        return;
    }
    await installCopy(input);
    verifiedReview = null;
    paintProjectState('已载入模型副本');
    $('#field-case_name')?.focus();
});
$('#new-model').onclick = newModel;
$('#open-model').onclick = openModel;
$('#save').onclick = () => projectAction(async () => { await saveModel(); });
$('#save-as').onclick = () => projectAction(async () => { await saveModel(true); });
$('#file').onchange = e => {
    const input = e.target, file = input.files?.[0];
    input.value = '';
    if (!file)
        return;
    projectAction(async () => {
        const data = prepareProject(await WorkbenchApi.readProject(file));
        if (await confirmProjectChange('打开其他模型'))
            await installCopy(data);
    });
};
let closingWindow = false;
const reloadDraftKey = 'wenxing.pending-reload';
window.requestProjectClose = async (nativeClose = false) => {
    if (editor.projectBusy)
        return false;
    let allowed = false;
    await projectAction(async () => {
        const version = editor.editVersion;
        if (!await confirmProjectChange('关闭工作台'))
            return;
        await clearActiveRecovery();
        if (version !== editor.editVersion) {
            scheduleRecovery();
            paintProjectState('关闭期间出现新修改，已取消关闭。');
            return;
        }
        // No more edits between returning permission and native destruction.
        if (nativeClose) {
            closingWindow = true;
            document.body.inert = true;
        }
        allowed = true;
    });
    return allowed;
};
async function attachDocument(api) {
    let pending = null;
    try {
        pending = sessionStorage.getItem(reloadDraftKey);
    }
    catch {
        paintProjectState('重载暂存不可用，请在刷新前保存工程。', true);
    }
    // The desktop browsing context survives reloads, including when storage is disabled.
    const sequence = Number(/^wenxing:(\d+)$/.exec(window.name)?.[1] || 0) + 1;
    window.name = 'wenxing:' + sequence;
    recoveryPage = [sequence + ':' + crypto.randomUUID()];
    if (!pending) {
        const reply = await api.project_ui_ready(null, ...recoveryPage);
        if (reply?.error)
            throw Error(reply.error);
        return;
    }
    const draft = JSON.parse(pending);
    await editor.projectAction(async () => {
        document.body.inert = true;
        try {
            const reply = await api.project_ui_ready(draft, ...recoveryPage);
            if (reply?.error)
                return; // A newer document owns this handoff.
            forgetReloadDraft();
        }
        catch {
            // This is the previous editor snapshot, possibly still incomplete.
            // Keep the handoff until a checkpoint, explicit save or discard succeeds.
            installProject(checkOpenedProject(draft.model), null, draft, true);
            paintProjectState('草稿移交失败，已保留最新修改，请另存工程。', true);
        }
        finally {
            document.body.inert = false;
        }
    });
}
function connectProjectBridge() {
    const api = desktopProjects();
    $('#save-as').hidden = !api;
    $('[data-menu="review"]').hidden = typeof api?.verify_review !== 'function';
    $('[data-menu="recovery"]').hidden = typeof api?.list_recovery !== 'function';
    if (!api || bridgeConnected)
        return;
    bridgeConnected = true;
    attachDocument(api).then(() => {
        scheduleRecovery();
        return refreshRecovery(true);
    }).catch(error => paintProjectState(friendlyError(error.message), true));
}
window.addEventListener('pywebviewready', connectProjectBridge);
connectProjectBridge();
window.addEventListener('beforeunload', event => {
    if (!editor.changed || closingWindow || document.body.classList.contains('hosted'))
        return;
    if (desktopProjects()) {
        try {
            sessionStorage.setItem(reloadDraftKey, JSON.stringify(recoverySnapshot()));
            return;
        }
        catch {
            paintProjectState('重载前无法暂存修改，请手动保存。', true);
        }
    }
    event.preventDefault();
    event.returnValue = '';
});
document.addEventListener('keydown', event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || projectDialog.open || recoveryDialog.open || reviewVerifyDialog.open || practiceDialog.open || supportConversionDialog.open || routeImportDialog.open || !desktopProjects())
        return;
    const key = event.key.toLowerCase();
    if (!['s', 'o', 'n'].includes(key))
        return;
    event.preventDefault();
    if (key === 's')
        projectAction(async () => { await saveModel(event.shiftKey); });
    if (key === 'o')
        openModel();
    if (key === 'n')
        newModel();
});
const resultTabs = Array.from(document.querySelectorAll('#result-tabs [data-result-tab]'));
const openedResultPanels = new Set();
function openResultPanel(panel, drawing) {
    if (!editor.resultModel)
        return;
    const activeTab = resultTabs.find(tab => tab.dataset.resultTab === panel && !tab.hidden);
    if (!activeTab)
        return;
    for (const tab of resultTabs) {
        const active = tab === activeTab;
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
        document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
    }
    const firstVisit = !openedResultPanels.has(panel);
    openedResultPanels.add(panel);
    if (panel === 'drawings')
        requestAnimationFrame(fitDrawingArea);
    if (panel === 'drawings' && (firstVisit || drawing))
        void showDrawing(drawing?.kind ?? 'support', editor.resultModel, drawingCache.token, drawing);
    if (panel === 'engineering' && firstVisit)
        renderEngineering(editor.resultModel, editor.revision, editor.result.results.structural);
    if (panel === 'process' && firstVisit)
        renderProcess(editor.result.steps, editor.result.results.calculation_basis);
    window.scrollTo(0, 0);
    activeTab.focus({ preventScroll: true });
}
for (const tab of resultTabs)
    tab.addEventListener('click', () => openResultPanel(tab.dataset.resultTab));
$('#result-tabs').addEventListener('keydown', (event) => {
    const tabs = resultTabs.filter(tab => !tab.hidden);
    const current = tabs.indexOf(event.target);
    const offset = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
    if (current < 0 || (!offset && event.key !== 'Home' && event.key !== 'End'))
        return;
    event.preventDefault();
    const index = offset ? (current + offset + tabs.length) % tabs.length : event.key === 'Home' ? 0 : tabs.length - 1;
    openResultPanel(tabs[index].dataset.resultTab);
});
async function run() {
    const button = $('#calculate');
    if (button.disabled)
        return;
    editor.nextNavigation();
    commitAxleCount();
    inputIssuesRequested = true;
    const issues = collectInputIssues();
    if (issues.length) {
        paintInputIssues(issues, true);
        return;
    }
    paintInputIssues([]);
    const current = editor.beginCalculation(), snapshot = calculationInput(structuredClone(editor.model));
    clearDrawings();
    button.disabled = true;
    $('#input-error').hidden = true;
    button.textContent = '检查输入…';
    try {
        const preflight = await semanticInputIssues(snapshot);
        if (current !== editor.revision)
            return;
        if (preflight.length) {
            paintInputIssues(preflight, true);
            return;
        }
        button.textContent = '计算中…';
        const response = await WorkbenchApi.post('/api/calculate-presentation', snapshot);
        const data = await response.json();
        if (current !== editor.revision)
            return;
        if (!response.ok)
            throw Error(friendlyError(data.error || '计算失败'));
        inputIssuesRequested = false;
        if (!editor.acceptCalculation(current, snapshot, data))
            return;
        showResult();
        prepareDrawings();
        $('#result-project-name').textContent = [exampleProjectName(snapshot.case_name || '未命名项目'), snapshot.vehicle_name].filter(Boolean).join(' · ');
        $('#result-tab-engineering').hidden = !data.results.structural;
        $('#input-page').hidden = true;
        $('#results-page').hidden = false;
        document.body.classList.add('results-mode');
        openResultPanel('overview');
    }
    catch (err) {
        if (current !== editor.revision)
            return;
        const message = String(err.message);
        let index = /第 \d+ 路段|路段工况/.test(message) ? 7 : fields.findIndex(group => group.fields.some(field => message.includes(field[1])));
        if (index < 0 && /纵列/.test(message))
            index = 2;
        if (/组合重心位于支承|手工编点/.test(message))
            index = 3;
        if (index < 0 && /编点|悬架布置|合力点|合力位置|轴数/.test(message))
            index = 3;
        if (index < 0 && /货物支点|货物重心|受力计算|液压回路支承/.test(message))
            index = 4;
        if (index < 0 && /风力|地面粗糙度/.test(message))
            index = 6;
        if (index < 0 && /口径/.test(message))
            index = 7;
        if (index >= 0) {
            const target = visibleFields(fields[index]).find(field => message.includes(field[1]));
            const fallback = index === 3 ? (explicitLayout() ? 'suspension_grid' : editor.model.manual ? 'mp_xA' : 'xg_mm') :
                visibleFields(fields[index])[0]?.[0];
            paintInputIssues([{ page: index, key: target?.[0] ?? fallback ?? '', label: target?.[1] ?? fields[index].title, message }], true);
            return;
        }
        $('#input-error').textContent = '无法完成计算：' + message;
        $('#input-error').hidden = false;
        window.scrollTo(0, 0);
    }
    finally {
        button.disabled = false;
        button.innerHTML = '开始计算 <span>→</span>';
    }
}
function showResult() {
    $('#review-export').disabled = false;
    $('#review-export-status').textContent = '';
    const r = editor.result.results;
    renderPracticeResult(r);
    if (r.hydraulic) {
        showHydraulicResult(r);
        return;
    }
    const state = assessmentStyle(r.assessment.state);
    let metric = (label, key, unit) => `<div class="metric" data-result-key="${esc(key)}">${label}<strong>${typeof r[key] === 'number' ? r[key].toFixed(2) : '—'} ${unit}</strong></div>`;
    setVerdict(r.assessment);
    $('#result').innerHTML = `${assessmentHTML(r.assessment)}<div class="result-level ${state}"><small>稳定性评价</small><br><strong>${esc(r.level === '不足' ? '稳定性不足' : (r.level || '—') + ' 级')}</strong><p>${esc(professionalText(r.level_desc))}</p></div>${r.lateral_ok === false ? '<div class="warnings"><strong>当前道路横坡未满足计算条件，请检查运输条件并复核方案。</strong></div>' : ''}<div class="metrics">${metric('允许横坡', 'ak_deg', '°')}${metric('允许横倾角', 'psik_deg', '°')}${metric('给定横坡下实际ψ', 'actual_psi_deg', '°')}${metric('β1', 'beta1_deg', '°')}${metric('β2', 'beta2_deg', '°')}${metric('组合重心高度', 'H_mm', 'mm')}${metric('几何稳定角', 'phi_deg', '°')}${metric('塌点临界重心高度', 'Hp_mm', 'mm')}${metric('塌点后倾斜角', 'theta_deg', '°')}</div>${r.beta_calibration_note ? `<p class="axle-load-note">横坡倾角标定：${esc(professionalText(r.beta_calibration_note))}（口径：${esc(professionalText(r.lateral_beta_mode || '—'))}）</p>` : ''}${r.actual_lateral ? `<p class="axle-load-note">给定横坡下：α=${r.actual_lateral.alpha_deg?.toFixed(3) ?? '—'}°，β1=${r.actual_lateral.beta1_deg?.toFixed(3) ?? '—'}°，β2=${r.actual_lateral.beta2_deg?.toFixed(3) ?? '—'}°，ψ实际=${r.actual_lateral.psi_deg?.toFixed(3) ?? '—'}°，实际车板倾角（不含β0）=${r.actual_lateral.deck_tilt_deg?.toFixed(3) ?? '—'}°</p>` : ''}<div class="collapse-result ${r.collapse_ok === true ? 'ok' : 'warn'}"><strong>塌点校核：${r.collapse_ok === true ? '满足' : r.collapse_ok === false ? '不满足' : '无法判定'}</strong><span>按 C 回路外端第 ${r.collapse_axle} 轴右侧限位假设计算。</span></div>${editor.result.warnings.length ? `<div class="warnings"><strong>计算提示</strong><ul>${editor.result.warnings.map(w => `<li>${esc(friendlyError(w).replace(/β1/g, '轮胎变形角').replace(/β2/g, '储能器倾斜角'))}</li>`).join('')}</ul></div>` : ''}${beamOverview(r.structural)}<div class="result-advice">${(r.level_advice || []).length ? `<strong>控制建议</strong><ul>${r.level_advice.map(a => `<li>${esc(professionalText(a))}</li>`).join('')}</ul>` : ''}</div><div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;
    $('#export-result').onclick = saveCalculationData;
    document.querySelectorAll('#result [data-export]').forEach(b => b.onclick = () => exportFile(b));
}
function supportTable(supports) {
    if (!supports?.length)
        return '';
    return `<div class="support-table"><table><caption>货物托架反力</caption><thead><tr><th scope="col">托架</th><th scope="col">距前端 / m</th><th scope="col">反力 / kN</th><th scope="col">间隙 / mm</th><th scope="col">状态</th></tr></thead><tbody>${supports.map((s, i) => `<tr><th scope="row">${i + 1}</th><td>${s.x_m.toFixed(3)}</td><td>${s.force_kN.toFixed(2)}</td><td>${s.gap_mm.toFixed(3)}</td><td>${s.force_kN > 1e-6 ? '承载' : s.gap_mm > 1e-6 ? '脱空' : '零载'}</td></tr>`).join('')}</tbody></table></div>`;
}
function circuitRating(hydraulic, group) {
    return hydraulic.circuit_limits_kN?.[group] ?? hydraulic.limit_kN;
}
function hydraulicStabilityPanel(h) {
    const g = h.stability;
    if (!g)
        return '';
    const a = g.actual || {};
    const low = g.low_side || {};
    const side = g.side || {};
    const fmt = (v, n = 2) => typeof v === 'number' ? v.toFixed(n) : '—';
    const limits = g.directional_limits;
    const directions = limits ? ['左', '右'].map(key => key + '坡 ' + fmt(limits[key].ak_deg, 4) + '°').join('，') + '。' + esc(g.slope_direction_basis) : '';
    const psiActual = typeof a.psi_deg === 'number' ? `${a.psi_deg.toFixed(3)}°` : (a.state || '未求得');
    const loaded = (low.loaded_circuits || []).map((x) => `${esc(x.group)} ${fmt(x.force_kN, 1)} kN（${(x.share * 100).toFixed(1)}%）`).join('、');
    const cal = (g.calibration && g.calibration.notes || []).join('；');
    const twin = g.twin && g.twin.enabled ? `<p class="axle-load-note">拼车：${esc(g.twin.assumptions?.[0] || '')} ${esc(g.twin.assumptions?.[1] || '')}</p>` : '';
    return `<section class="road-result" aria-label="横坡附加倾斜分级" data-export-scope>
  <div class="road-result-head"><div><h3>横坡附加倾斜分级（αk / ψk）</h3>
   <p>口径：${esc(g.mode || '—')} · 控制：${esc(g.main_mode || '—')} · 等级 ${esc(g.level || '—')}</p></div>
   <span class="status ${g.lateral_ok ? 'done' : 'error'}">${g.lateral_ok ? '给定横坡满足' : '给定横坡不满足'}</span></div>
  <div class="metrics">
   <div class="metric">允许横坡 αk<strong>${fmt(g.ak_deg)}°</strong></div>
   <div class="metric">允许横倾角 ψk<strong>${fmt(g.psik_deg)}°</strong></div>
   <div class="metric">给定横坡下实际 ψ实际<strong>${psiActual}</strong></div>
   <div class="metric">实际车板倾角（不含β0）<strong>${typeof a.deck_tilt_deg === 'number' ? a.deck_tilt_deg.toFixed(3) + '°' : '—'}</strong></div>
   <div class="metric">β1 / β2<strong>${fmt(g.beta1_deg)}° / ${fmt(g.beta2_deg)}°</strong></div>
   <div class="metric">实际 β0 装载误差角<strong>${fmt(a.beta0_deg)}°</strong></div>
  </div>
  <p class="axle-load-note">${directions}</p>
  <p class="axle-load-note">等效左右受力点：左 ${esc(JSON.stringify(side.left_point_m || []))} m（${fmt(side.left_count, 0)} 架），右 ${esc(JSON.stringify(side.right_point_m || []))} m（${fmt(side.right_count, 0)} 架），等效 b=${fmt(side.b_eff_mm, 1)} mm</p>
  ${g.triangle_points_m ? `<p class="axle-load-note">回路合力点 / 支承三角形：${Object.entries(g.triangle_points_m).map(([k, p]) => `${esc(k)}(${Number(p[0]).toFixed(3)}, ${Number(p[1]).toFixed(3)}) m`).join('；')}</p>` : ''}
  <p class="axle-load-note">几何低侧：${esc(low.slope_low_side || '—')}；实际重载侧：${esc(low.acting_low_side || '—')}；承载最大回路：${esc(low.heaviest_circuit || '—')}${loaded ? `；反力排序：${loaded}` : ''}</p>
  <p class="axle-load-note">${esc(low.rule || '')}</p>
  ${cal ? `<p class="axle-load-note">倾角标定：${esc(cal)}</p>` : ''}
  ${twin}
  ${h.twin_response?.route ? `<p class="axle-load-note">车组连接响应（给定坡面）：相对竖向 ${Number(h.twin_response.route.relative_vertical_mm).toFixed(3)} mm，相对俯仰 ${Number(h.twin_response.route.relative_pitch_deg).toFixed(4)}°，相对扭转 ${Number(h.twin_response.route.relative_roll_deg).toFixed(4)}°</p>` : ''}
 </section>`;
}
function showHydraulicResult(r) {
    const h = r.hydraulic;
    const safe = r.assessment.state === '满足';
    const groups = h.circuits.map((c) => String(c.group));
    const screeningIssues = h.failure_cases.filter((c) => c.state !== '剩余三点静载满足');
    const noContactOverload = h.collapse.filter((c) => c.state === '载荷转移完成，未触限位' && c.remaining_state === '剩余回路超载');
    const afterContactOverload = h.collapse.filter((c) => c.settled?.overloaded_circuits?.length || c.settled?.overloaded_stops?.length);
    setVerdict(r.assessment);
    const angleRows = h.geometry.map((entry) => `<tr><th scope="row">${esc(entry.direction)}</th><td>${entry.angle_deg === null ? '—' : entry.angle_deg.toFixed(2) + '°'}</td><td>${esc(entry.unloads ?? '—')}</td></tr>`).join('');
    const force = (value, phase) => h.states[phase] === '支承范围外' ? '—' : Math.max(0, value).toFixed(2);
    const circuits = h.circuits.map((c) => `<tr><th scope="row">${esc(c.group)}</th><td>${c.count}</td><td>${c.x_m.toFixed(3)} / ${c.y_m.toFixed(3)}</td><td>${force(c.level_kN, 'level')}</td><td>${force(c.route_kN, 'route')}</td><td>${force(c.route_per_suspension_kN, 'route')}</td><td data-circuit-rated="${esc(c.group)}">${circuitRating(h, c.group).toFixed(2)}</td></tr>`).join('');
    const ratingNote = h.circuit_limits_kN ? '按回路核对额定值' : `单悬架额定 ${h.limit_kN.toFixed(2)} kN`;
    $('#result').innerHTML = `${assessmentHTML(r.assessment)}<div class="result-level ${safe ? 'ok' : 'warn'}"><small>${groups.length} 回路支承静载</small><br><strong>${esc(h.states.route)}</strong><p>水平工况 ${esc(h.states.level)} · ${h.columns} 纵列 · ${ratingNote}</p></div>
  ${h.route_sections ? routeSectionsSummary(h.route_sections, groups) : ''}
  ${screeningIssues.length ? `<div class="settled-alert screening-alert"><div><strong>剩余回路筛查 · 未计机械限位</strong><ul>${screeningIssues.map((c) => `<li>${esc(c.group)} 回路失压 · ${esc(c.state)}</li>`).join('')}</ul></div><a href="#fault-results">查看筛查明细</a></div>` : ''}
  ${noContactOverload.length ? `<div class="settled-alert"><strong>${noContactOverload.map((c) => esc(c.group)).join('、')} 回路失压后未触限位，剩余回路超载</strong><a href="#first-contact-cases">查看首触分析</a></div>` : ''}
  ${afterContactOverload.length ? `<div class="settled-alert"><strong>${afterContactOverload.map((c) => esc(c.group)).join('、')} 回路完全失压后有支承超载</strong><a href="#settled-cases">查看静载明细</a></div>` : ''}
  <div class="metrics"><div class="metric">组合重心高出稳定面<strong>${h.height_m.toFixed(3)} m</strong></div><div class="metric">给定坡面法向荷载<strong>${h.normal_kN.toFixed(2)} kN</strong></div><div class="metric">坡面投影 · 纵向 / 横向<strong>${h.projected_x_m.toFixed(3)} / ${h.projected_y_m.toFixed(3)} m</strong></div></div>
  ${hydraulicStabilityPanel(h)}
  <div class="support-table"><table><caption>回路合力与悬架载荷</caption><thead><tr><th scope="col">回路</th><th scope="col">启用悬架</th><th scope="col">合力坐标 / m</th><th scope="col">水平反力 / kN</th><th scope="col">坡面反力 / kN</th><th scope="col">坡面单悬架 / kN</th><th scope="col">单悬架额定 / kN</th></tr></thead><tbody>${circuits}</tbody></table></div>
  ${axleLoadPanel(h)}
  ${h.road_loads ? roadLoadSummary(h.road_loads, groups) : ''}
  <div class="hydraulic-detail"><div class="support-table"><table><caption>单方向几何临界角</caption><thead><tr><th scope="col">朝向</th><th scope="col">临界角</th><th scope="col">边界时卸载回路</th></tr></thead><tbody>${angleRows}</tbody></table></div>
  ${(groups.length === 4 || groups.length === 6) ? fourCircuitInputs(h.circuits) : `<div class="support-table"><table><caption>单回路失压静态筛查</caption><thead><tr><th scope="col">失压回路</th><th scope="col">投影距剩余支承线段 / mm</th></tr></thead><tbody>${Object.entries(h.loss_distance_m).map(([key, v]) => `<tr><th scope="row">${esc(key)}</th><td>${(v * 1000).toFixed(1)}</td></tr>`).join('')}</tbody></table></div>`}</div>
  ${(groups.length === 4 || groups.length === 6) ? fourCircuitFailure(h.failure_cases, groups) : ''}
  ${collapseSummary(h)}
  <div class="warnings"><strong>计算范围</strong><ul>${editor.result.warnings.map((message) => `<li>${esc(professionalText(message))}</li>`).join('')}</ul></div>
  ${beamOverview(r.structural)}
  <div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;
    $('#export-result').onclick = saveCalculationData;
    document.querySelectorAll('#result [data-export="report"]').forEach(button => button.onclick = () => exportFile(button));
    const routeExport = document.querySelector('[data-export="route_csv"]');
    if (routeExport)
        routeExport.onclick = () => exportFile(routeExport);
    $('#axle-load-phase').onchange = (event) => {
        const phase = event.target.value;
        $('#axle-load-phase-status').textContent = h.states[phase] === '支承范围外' ? '支承范围外 · 无有效静载' : '';
        $('#axle-load-data').innerHTML = axleLoadTable(h.axle_loads, phase);
    };
    $('#export-axle-loads').onclick = () => exportFile($('#export-axle-loads'));
    document.querySelectorAll('#result [data-export="settled_csv"]').forEach(button => {
        button.onclick = () => exportFile(button, button.dataset.circuit);
    });
    document.querySelectorAll('#result [data-fault-drawing]').forEach(button => button.onclick = () => {
        openResultPanel('drawings', { kind: button.dataset.faultDrawing, circuit: button.dataset.circuit });
    });
}
function axleLoadPanel(hydraulic) {
    const status = hydraulic.states.route === '支承范围外' ? '支承范围外 · 无有效静载' : '';
    return `<details class="axle-load-panel" data-export-scope>
  <summary>逐轴与逐悬架静载 <span>车货合计</span></summary>
  <div class="axle-load-tools"><label>工况 <select id="axle-load-phase"><option value="route">给定坡面</option><option value="level">水平面</option></select></label>
   <span id="axle-load-phase-status" role="status">${status}</span>
   <button type="button" class="button secondary" id="export-axle-loads" data-export="axle_csv">导出载荷明细</button></div>
  <div class="axle-load-scroll" id="axle-load-data" role="region" aria-label="轴线与悬架载荷表" tabindex="0">${axleLoadTable(hydraulic.axle_loads, 'route')}</div>
  <p class="axle-load-note">坐标以车组中点为零，向前、向右为正。载荷单位 kN。</p>
  <p class="axle-load-note" role="status" data-export-status></p></details>`;
}
function axleLoadTable(data, phase) {
    const format = (value) => value === null ? '—' : value.toFixed(2);
    return `<table><thead><tr><th scope="col">轴线</th><th scope="col">纵向 / m</th>
  ${data.columns_m.map((y, i) => `<th scope="col">第 ${i + 1} 纵列<small>${y.toFixed(3)} m</small></th>`).join('')}
  <th scope="col">轴线合计</th></tr></thead><tbody>${data.rows.map(row => `<tr>
   <th scope="row">第 ${row.axle} 轴线</th><td>${row.x_m.toFixed(3)}</td>
   ${row.cells.map(cell => {
        const load = cell[phase], risk = load.state === '超过额定载荷';
        const label = cell.group === null ? '停用' : load.state === '卸载' ? `${cell.group} · 卸载` : `${cell.group} 回路`;
        return `<td class="${risk ? 'axle-load-over' : cell.group === null ? 'axle-load-off' : ''}"><span>${format(load.force_kN)}</span><small>${label}${risk ? ' · 超载' : ''}</small></td>`;
    }).join('')}<td class="axle-load-total">${format(row[phase].force_kN)}</td></tr>`).join('')}</tbody>
  <tfoot><tr><th colspan="${data.columns_m.length + 2}" scope="row">全车合计</th><td>${format(data.total_kN[phase])}</td></tr></tfoot></table>`;
}
function fourCircuitInputs(circuits) {
    return `<div class="support-table"><table><caption>多回路支承参数</caption><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>
 ${circuits.map(c => `<tr><th scope="row">${esc(c.group)}</th><td>${c.stiffness_kN_mm.toFixed(3)}</td><td>${c.rest_offset_mm.toFixed(2)}</td></tr>`).join('')}</tbody></table></div>`;
}
function fourCircuitFailure(cases, groups) {
    return `<div class="support-table" id="fault-results"><table><caption>单回路失压后的剩余回路 · 单悬架载荷 / kN</caption><thead><tr><th scope="col">失压回路</th>${groups.map(group => `<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">判定</th><th scope="col">图纸</th></tr></thead>
 <tbody>${cases.map(c => `<tr><th scope="row">${esc(c.group)}</th>${groups.map(group => `<td>${c.per_suspension_kN[group]?.toFixed(2) ?? '—'}</td>`).join('')}<td>${esc(c.state)}</td><td>${groups.length === 4 ? faultDrawingButton('failure', c.group, '看筛查图') : '—'}</td></tr>`).join('')}</tbody></table></div>`;
}
function faultDrawingButton(kind, circuit, label) {
    return `<button type="button" class="text-button fault-drawing-link" data-fault-drawing="${kind}" data-circuit="${esc(circuit)}" aria-label="${esc(circuit)} 回路 · ${esc(label)}">${esc(label)}</button>`;
}
function roadLoadSummary(road, groups, detailed = false) {
    const demand = Math.max(...road.cases.map((c) => c.adhesion_required));
    const issue = road.cases.filter((c) => c.support_state !== '悬架反力满足' || c.adhesion_state === '整体附着不足').length;
    const rows = road.cases.map((c) => {
        const supportClass = c.support_state === '悬架反力满足' ? '' : 'attn';
        const adhesionClass = c.adhesion_state === '整体附着不足' ? 'attn' : '';
        return `<tr><th scope="row">${esc(c.name)}</th>${groups.map(group => `<td>${c.support_state === '支承范围外' ? '—' : c.per_suspension_kN[group].toFixed(2)}</td>`).join('')}
    <td class="${supportClass}">${esc(c.support_state)}</td><td>${c.adhesion_required.toFixed(3)}</td><td class="${adhesionClass}">${esc(c.adhesion_state)}</td></tr>`;
    }).join('');
    const thresholds = road.wind_thresholds.map((item) => `<div class="metric"><span>${esc(item.direction)}侧风 · 首次边界</span>
   <strong>${item.wind_kN === null ? '—' : item.wind_kN.toFixed(2) + ' kN'}</strong>${esc(item.reason)}</div>`).join('');
    const caption = detailed ? `<p class="route-case-conditions">法向荷载 ${road.normal_kN.toFixed(2)} kN · 制动 ${road.brake_mps2.toFixed(2)} m/s² · 侧风 ${road.wind_kN.toFixed(2)} kN${road.wind_kN > 0 ? ` · 作用高 ${road.wind_height_m.toFixed(2)} m` : ''}</p>` :
        `<div class="road-result-head"><div><h3>当前坡面力学校核</h3><p>制动惯性力 ${Math.abs(road.brake_kN).toFixed(2)} kN${road.brake_kN > 0 ? ' 向前' : road.brake_kN < 0 ? ' 向后' : ''} · 侧风 ${road.wind_kN.toFixed(2)} kN · ${esc(road.wind_mode)}</p></div>
   <span class="status ${issue ? 'error' : 'done'}">${issue ? `${issue} 项工况需复核` : road.adhesion === null ? '附着待核' : '所列工况通过静力筛查'}</span></div>`;
    return `<section class="road-result ${detailed ? 'route-case-detail' : ''}" aria-label="坡面力学校核">${caption}
  <div class="support-table"><table><caption>各工况单悬架载荷 / kN</caption><thead><tr><th scope="col">工况</th>${groups.map(group => `<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">支承判定</th><th scope="col">附着需求</th><th scope="col">整体附着</th></tr></thead><tbody>${rows}</tbody></table></div>
  <div class="metrics"><div class="metric">最大附着需求<strong>${demand.toFixed(3)}</strong>${road.adhesion === null ? '未填写道路附着系数' : '给定附着系数 ' + road.adhesion.toFixed(3)}</div>${thresholds}</div>
  ${thresholds ? '<p>侧风边界按给定制动工况计算，未计安全系数。</p>' : ''}</section>`;
}
function routeSectionsSummary(route, groups) {
    const { geometry, load, adhesion, alert_count, unchecked_count } = route.summary;
    const ratio = (value) => `${(100 * value).toFixed(1)}%`;
    const context = (m) => m ? `${m.section} · ${m.case}${m.group ? ` · ${m.group} 回路` : ''}` : '';
    const figureFor = (name) => route.sections.findIndex((section) => section.name === name) + 1;
    const controls = [
        ['最小边线余量', `${(geometry.margin_m * 1000).toFixed(1)} mm`, context(geometry), geometry.margin_m <= 0, figureFor(geometry.section)],
        ['最高单悬架利用率', load ? ratio(load.ratio) : '—', load ? `${load.load_kN.toFixed(2)} kN${load.limit_kN !== undefined ? ` / 额定 ${load.limit_kN} kN` : ''} · ${context(load)}` : '未取得有效支承载荷', load?.ratio > 1, figureFor(load?.section)],
        ['最高附着利用率', adhesion ? ratio(adhesion.ratio) : '未校核', adhesion ? context(adhesion) : '各路段均未填附着系数', adhesion?.ratio > 1, figureFor(adhesion?.section)],
    ];
    const active = route.sections.find((s) => s.summary.alerts.length) ?? route.sections[0];
    const details = route.sections.map((section, index) => {
        const findings = [...section.summary.alerts];
        if (section.adhesion === null)
            findings.push('附着待核');
        const load = section.summary.load;
        return `<details class="route-review-item" ${section === active ? 'open' : ''}>
  <summary><span><strong>${esc(section.name)}</strong><small>纵坡 ${section.longitudinal_pct.toFixed(2)}% · 横坡 ${section.cross_pct.toFixed(2)}%</small></span>
    <span class="route-detail-load">${load ? `${load.load_kN.toFixed(2)} kN · ${ratio(load.ratio)}` : '—'}</span>
    <span class="route-detail-state ${section.summary.alerts.length ? 'route-alert' : ''}">${esc(findings.join('、') || '静力筛查满足')}</span></summary>
  <div class="route-figure-action">${routeDrawingButton(index + 1, section.name)}</div>${roadLoadSummary(section, groups, true)}</details>`;
    });
    return `<section class="route-overview" data-export-scope><div class="route-overview-head"><div><h3>多路段工况对比</h3><p>共 ${route.sections.length} 个路段，${alert_count} 个需复核，${unchecked_count} 个附着待核。</p></div>
 <button type="button" class="button secondary" data-export="route_csv">导出 CSV</button></div>
 <div class="route-metrics">${controls.map(([label, value, detail, risk, section]) => `<div class="metric ${risk ? 'route-alert' : ''}">${label}<strong>${value}</strong><span>${esc(detail)}</span>${section ? routeDrawingButton(Number(section), route.sections[Number(section) - 1].name) : ''}</div>`).join('')}</div>
 <div class="route-list">${details.join('')}</div><p class="route-export-status" role="status" data-export-status></p></section>`;
}
function routeDrawingButton(index, name) {
    return `<button type="button" class="text-button route-figure-link" data-route-drawing="${index}" aria-label="查看 ${esc(name)} 的力学工况图">查看工况图</button>`;
}
function collapseSummary(hydraulic) {
    const scenarios = hydraulic.collapse;
    if (!scenarios.length)
        return '';
    const cards = scenarios.map(s => {
        const points = s.contacts.map((point) => `第 ${point.axle} 轴线 · 第 ${point.column} 纵列`).join('、');
        const partial = s.unknown_stops?.length > 0;
        const rotating = s.pivot?.length === 2 && s.stage;
        const values = [];
        if (s.stage)
            values.push(['阶段', s.stage]);
        if (points)
            values.push([partial ? '按已知限位求得的首触点' : '首触限位', points]);
        if (s.angle_deg !== undefined)
            values.push([partial ? '按已知限位的接触转角' : s.stage ? '绕轴附加转角' : '首次接触转角', s.angle_deg.toFixed(3) + '°']);
        if (s.margin_m !== undefined)
            values.push(['最小边线余量', (s.margin_m * 1000).toFixed(1) + ' mm']);
        if (s.stop_kN !== undefined)
            values.push([rotating ? '按首触支承估算的限位静反力' : '限位静反力', s.stop_kN.toFixed(2) + ' kN']);
        if (s.stop_kN !== undefined && hydraulic.stop_property_overrides) {
            const rating = s.contacts[0]?.limit_kN ?? hydraulic.stop_limit_kN;
            values.push(['该处限位允许载荷', rating == null ? '待核' : `${rating} kN`]);
        }
        if (s.release_fraction !== undefined)
            values.push([rotating ? '开始绕轴时已释放的反力比例' : '已释放的初始反力比例', (s.release_fraction * 100).toFixed(1) + '%']);
        if (s.failed_remaining_kN !== undefined)
            values.push([partial ? '按已知限位求得的失压回路总反力' : '首触时失压回路剩余总反力', s.failed_remaining_kN.toFixed(2) + ' kN']);
        if (s.remaining_state)
            values.push(['转移完成后', s.remaining_state]);
        if (s.unknown_stops?.length)
            values.push(['待确认位置', s.unknown_stops.map((p) => `${p.axle} 轴 / ${p.column} 列`).join('、')]);
        if (s.per_suspension_kN)
            values.push(['剩余回路单悬架', Object.entries(s.per_suspension_kN).map(([group, v]) => `${group} · ${v.toFixed(2)} kN`).join(' / ')]);
        if (s.transfer_per_suspension_kN)
            values.push(['首触时单悬架', Object.entries(s.transfer_per_suspension_kN).map(([group, v]) => `${group} · ${v.toFixed(2)} kN`).join(' / ')]);
        const height = s.height_range_m;
        if (height) {
            const low = height.min_m.toFixed(3), high = height.max_m === null ? '以上' : `至 ${height.max_m.toFixed(3)} m`;
            values.push(['重心高度几何区间', `${low}${height.max_m === null ? ' m ' : ' '}${high}`]);
        }
        return `<article class="collapse-card ${s.state === '静力条件满足' ? '' : 'needs-review'}"><div class="collapse-card-head"><h4>${esc(s.group)} 回路失压</h4>${faultDrawingButton('collapse', s.group, '看首触图')}</div><strong>${esc(s.state)}</strong>
    <dl>${values.map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl></article>`;
    });
    const settledCases = scenarios.flatMap(s => {
        if (s.settled)
            return [s];
        if (s.state !== '载荷转移完成，未触限位')
            return [];
        const screen = hydraulic.failure_cases.find(item => item.group === s.group);
        if (!screen || !Object.keys(screen.per_suspension_kN).length)
            return [];
        return [{ ...s, settled: { state: '未触限位 · ' + screen.state, per_suspension_kN: screen.per_suspension_kN,
                    contacts: [], overloaded_stops: [], reengaged_circuits: [],
                    overloaded_circuits: Object.entries(screen.per_suspension_kN)
                        .filter(([group, load]) => load > circuitRating(hydraulic, group) + 1e-9 * hydraulic.normal_kN).map(([group]) => group) } }];
    });
    const expanded = settledCases.find(s => s.settled.overloaded_circuits?.length || s.settled.overloaded_stops?.length) ?? settledCases[0];
    const counts = Object.fromEntries(hydraulic.circuits.map(c => [c.group, c.count]));
    const settled = settledCases.map(s => settledSummary(s.group, s.settled, s === expanded, counts, hydraulic.normal_kN, Boolean(hydraulic.stop_property_overrides)));
    return `<section class="collapse-summary" id="first-contact-cases"><h3>失压后首次机械接触</h3><p>逐个回路筛查。边线余量为负时，重心投影超出接触后的支承范围。</p><div class="collapse-cards ${cards.length === 4 ? 'four-collapse-cards' : ''}">${cards.join('')}</div></section>${settled.length ? `<section class="collapse-summary" id="settled-cases" data-export-scope>
  <div class="settled-heading"><div><h3>完全失压后的静态承载</h3><p>展开回路，查看每组悬架的合力及各处限位反力。</p></div>
  <button class="button secondary" type="button" data-export="settled_csv">导出静载明细</button></div>
  ${settled.join('')}<p class="settled-export-status" role="status" data-export-status></p>
 </section>` : ''}`;
}
function settledSummary(group, s, expanded, counts, normal, individual) {
    const format = (load) => load.toFixed(2) + ' kN';
    const residual = (value, unit) => value < .001 ? `小于 0.001 ${unit}` : `${value.toFixed(3)} ${unit}`;
    const stand = s.per_suspension_kN;
    const circuits = stand ? Object.entries(stand).map(([key, load]) => {
        const state = s.overloaded_circuits.includes(key) ? '超载' : s.reengaged_circuits.includes(key) ? '恢复承压' : load <= 1e-8 ? '卸载' : '';
        return { name: `${key} 回路`, count: String(counts[key]), unitLoad: load.toFixed(2), force: load * counts[key], compression: '—', state, stiffness: '—', capacity: '—' };
    }) : [];
    const limits = stand ? s.contacts.map((p) => {
        const state = s.overloaded_stops.some((stop) => stop.axle === p.axle && stop.column === p.column) ? '超载' : individual && p.limit_kN == null ? '载荷待核' : '';
        return { name: `限位 · ${p.axle} 轴 / ${p.column} 列`, count: '—', unitLoad: '—', force: p.force_kN, compression: p.compression_mm.toFixed(2), state,
            stiffness: p.stiffness_kN_mm ?? '—', capacity: p.limit_kN ?? '—' };
    }) : [];
    const rows = [...circuits, ...limits];
    const table = rows.length ? `<div class="settled-table-scroll" role="region" aria-label="失压后支承法向力明细" tabindex="0">
  <table class="settled-table"><thead><tr><th scope="col">支承位置</th><th scope="col">悬架数</th><th scope="col">单悬架 / kN</th><th scope="col">合力 / kN</th><th scope="col">限位压缩 / mm</th>${individual ? '<th scope="col">限位刚度 / kN/mm</th><th scope="col">限位允许载荷 / kN</th>' : ''}</tr></thead><tbody>
  ${rows.map(row => `<tr><th scope="row">${esc(row.name)}${row.state ? ` <span class="${row.state === '超载' ? 'settled-overload' : 'settled-reengaged'}">${row.state}</span>` : ''}</th>
    <td>${row.count}</td><td>${row.unitLoad}</td><td>${row.force.toFixed(2)}</td><td>${row.compression}</td>${individual ? `<td>${row.stiffness}</td><td>${row.capacity}</td>` : ''}</tr>`).join('')}</tbody></table></div>` : '';
    const reference = s.reference === 'first_contact' ? '首触后附加转角' : '相对运输姿态转角';
    const attention = !stand || s.overloaded_circuits.length || s.overloaded_stops.length || s.state.includes('待核');
    const total = rows.reduce((sum, row) => sum + row.force, 0);
    const contact = typeof s.tilt_deg === 'number';
    return `<details class="settled-reactions" data-export-scope ${expanded ? 'open' : ''}><summary><span>${esc(group)} 回路完全失压</span><strong class="${attention ? 'settled-overload' : ''}">${esc(s.state.replace(/^完全失压后/, ''))}</strong></summary>
  ${table}${stand ? `<p class="settled-balance">法向力合计 <b>${format(total)}</b> · 目标 ${format(normal)}${contact ? ` · 求解力矩残差 ${residual(s.moment_residual_kNm, 'kN·m')}` : ''}</p>` : ''}
  ${contact ? `<p>限位合计 ${format(s.total_stops_kN)} · 最小边线余量 ${(s.margin_m * 1000).toFixed(1)} mm · ${reference} ${s.tilt_deg.toFixed(3)}°</p>` : ''}
  <div class="settled-actions">${stand ? faultDrawingButton(contact ? 'settled' : 'failure', group, contact ? '看静载图' : '看剩余三点图') : ''}
   <button class="text-button" type="button" data-export="settled_csv" data-circuit="${esc(group)}">导出本回路明细</button></div>
  <p class="settled-export-status" role="status" data-export-status></p>
 </details>`;
}
function beamOverview(beam) {
    if (!beam)
        return '';
    const checks = Object.values(beam.checks);
    const exceeded = checks.filter(value => value === false).length;
    const missing = checks.filter(value => value === null).length;
    const finding = exceeded ? `${exceeded} 项超过输入限值` : checks.every(value => value === true) ? '各项均满足输入限值' : '已计算纵梁内力和变形';
    return `<section class="beam-overview ${exceeded ? 'warn' : ''}"><div><strong>挂车受力与变形</strong><p>${finding}${missing ? ` · ${missing} 项未填写限值` : ''}</p></div>
  <button class="button secondary" type="button" data-open-engineering>查看车架分析</button></section>`;
}
$('#result').addEventListener('click', (event) => {
    const target = event.target;
    if (target.closest('[data-open-engineering]'))
        openResultPanel('engineering');
    const route = target.closest('[data-route-drawing]');
    if (route)
        openResultPanel('drawings', { kind: 'route_forces', section: Number(route.dataset.routeDrawing) });
});
function beamSummary(b) {
    const check = (v) => v === null ? '<span class="check na">未校核</span>' : v ? '<span class="check ok">✓ 满足</span>' : '<span class="check bad">✗ 不满足</span>';
    const extremes = b.extremes;
    const governingShear = extremes.shear.filter(entry => Math.abs(Math.abs(entry.value) - b.shear_kN) < 1e-8);
    const positions = (entries, includeZero = false) => {
        const visible = entries.filter(entry => includeZero || Math.abs(entry.value) > 1e-8);
        const text = visible.flatMap(beamRegions).map(([lo, hi]) => lo === hi ? lo.toFixed(3) : `${lo.toFixed(3)}–${hi.toFixed(3)}`).join('、');
        return text ? `<small class="beam-location">距前端 ${text} m</small>` : '';
    };
    const sectionLink = (entry) => entry ?
        `<button type="button" class="text-button beam-location-link" data-show-beam-station="${entry.x_m}">定位截面</button>` : '';
    const metric = (label, value, unit, status, entries) => `<div class="metric">${label}<strong>${value.toFixed(2)} ${unit}</strong>${check(status)}${positions(entries)}
    ${Math.abs(value) > 1e-8 ? sectionLink(entries[0]) : ''}</div>`;
    const profile = extremes.loaded_profile?.map((entry, index) => `<div><strong>${index === 0 ? '线形最高点' : '线形最低点'}</strong>
    <span>${entry.value.toFixed(3)} mm</span>${positions([entry], true)}${sectionLink(entry)}</div>`).join('');
    const profileSummary = profile ? `<div class="beam-profile-summary">${profile}<p>线形包含预拱。变形限值按弹性位移比较。</p></div>` : '';
    const sections = b.rigidity_sections?.length ? `<details class="details beam-rigidity"><summary>查看分段抗弯刚度</summary><div class="support-table"><table>
  <thead><tr><th scope="col">距前端起点 / m</th><th scope="col">距前端终点 / m</th><th scope="col">合计抗弯刚度 / kN·m²</th></tr></thead>
  <tbody>${b.rigidity_sections.map(s => `<tr><td>${s.start_m.toFixed(3)}</td><td>${s.end_m.toFixed(3)}</td><td>${s.ei_kNm2.toFixed(2)}</td></tr>`).join('')}</tbody></table></div></details>` : '';
    return `<div class="beam-analysis-summary"><p>计算货物静载作用下的纵梁合计内力。位移以车架两端连线为基准。</p><div class="metrics">
  ${metric('最大正弯矩', b.positive_moment_kNm, 'kN·m', b.checks.positive, extremes.moment.slice(0, 1))}
  ${metric('最小负弯矩', b.negative_moment_kNm, 'kN·m', b.checks.negative, extremes.moment.slice(1))}
  ${metric('最大绝对剪力', b.shear_kN, 'kN', b.checks.shear, governingShear)}
  ${metric('最大弹性位移', b.deflection_mm, 'mm', b.checks.deflection, extremes.deflection)}
  </div>${profileSummary}${supportTable(b.supports)}${sections}</div>`;
}
const engineeringKinds = [['loading', '装载布置图'], ['beam_forces', '纵梁受力简图'], ['moment', '弯矩图'], ['shear', '切向力图'], ['deflection', '变形图']];
const engineeringDrawingNames = Object.fromEntries(engineeringKinds);
function drawingFileName(kind) {
    return engineeringDrawingNames[kind] ?? drawingSpec(kind)?.desktop_stem;
}
function exportPath(kind, circuit = '', section = 0) {
    const query = new URLSearchParams();
    if (circuit)
        query.set('circuit', circuit);
    if (section)
        query.set('section', String(section));
    return '/api/export/' + kind + (query.size ? `?${query}` : '');
}
async function exportFile(button, circuit = '') {
    if (!editor.resultModel || !button.dataset.export)
        return;
    const kind = button.dataset.export, snapshot = structuredClone(editor.resultModel), current = editor.revision;
    const message = button.closest('[data-export-scope]')?.querySelector('[data-export-status]') ?? $('#export-message');
    const isCad = kind.endsWith('_dxf');
    const namedFiles = { report: '计算报告.docx', route_csv: '路段工况明细.csv', beam_csv: '纵梁截面明细.csv', settled_csv: '失压静载明细.csv', axle_csv: '逐轴与逐悬架静载.csv', review_zip: '复核资料.zip' };
    const filename = namedFiles[kind] ?? drawingFileName(kind.replace(/_dxf$/, '')) + (isCad ? '.dxf' : '.png');
    button.disabled = true;
    message.textContent = kind === 'review_zip' ? '正在汇集报告与图纸…' : '正在生成文件…';
    try {
        const response = await WorkbenchApi.post(exportPath(kind, circuit), snapshot);
        if (!response.ok) {
            const data = await response.json();
            throw Error(String(data.error || '导出失败').includes('导出需要安装') ? '缺少出图组件，请参阅使用手册。' : friendlyError(data.error || '导出失败'));
        }
        const blob = await response.blob();
        if (current !== editor.revision)
            return;
        const status = await saveExport(blob, projectFileStem(snapshot) + (circuit ? `-${circuit}回路` : '') + '-' + filename);
        if (current === editor.revision)
            message.textContent = status;
    }
    catch (error) {
        if (current === editor.revision)
            message.textContent = '导出失败：' + error.message;
    }
    finally {
        if (kind !== 'review_zip' || current === editor.revision)
            button.disabled = false;
    }
}
async function saveExport(blob, filename) {
    const api = desktopProjects();
    if (api?.save_export) {
        const data = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result).split(',', 2)[1]);
            reader.onerror = () => reject(Error('无法读取生成的文件。'));
            reader.readAsDataURL(blob);
        });
        const saved = await api.save_export(filename, data);
        if (saved?.error)
            throw Error(saved.error);
        return saved?.name ? `已保存 ${saved.name}` : '已取消保存。';
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 600000);
    return '已发起下载。';
}
async function savePreview(control, url, filename) {
    if (control.getAttribute('aria-disabled') === 'true')
        return;
    const message = control.closest('[data-export-scope]')?.querySelector('[data-export-status]');
    const current = editor.revision;
    control.setAttribute('aria-disabled', 'true');
    try {
        const response = await fetch(url);
        if (!response.ok)
            throw Error('请重新打开图纸预览。');
        const status = await saveExport(await response.blob(), filename);
        if (current === editor.revision)
            message.textContent = status;
    }
    catch (error) {
        if (current === editor.revision)
            message.textContent = '导出失败：' + error.message;
    }
    finally {
        control.removeAttribute('aria-disabled');
    }
}
function linkPreview(link, url, filename) {
    link.href = url;
    link.download = filename;
    link.onclick = event => {
        if (!desktopProjects()?.save_export)
            return;
        event.preventDefault();
        void savePreview(link, url, filename);
    };
}
async function saveCalculationData(event) {
    if (!editor.resultModel)
        return;
    const current = editor.revision;
    const button = event.currentTarget;
    const message = $('#export-message');
    const { drawing_catalog: _drawingCatalog, ...data } = editor.result;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    button.disabled = true;
    try {
        const status = await saveExport(blob, projectFileStem(editor.resultModel) + '-计算结果.json');
        if (current === editor.revision)
            message.textContent = status;
    }
    catch (error) {
        if (current === editor.revision)
            message.textContent = '导出失败：' + error.message;
    }
    finally {
        button.disabled = false;
    }
}
let engineeringUrls = [];
const engineeringPreview = document.querySelector('#engineering-preview');
const previewImage = engineeringPreview.querySelector('img');
const engineeringDownload = document.querySelector('#engineering-preview-dxf');
const engineeringPng = document.querySelector('#engineering-preview-png');
engineeringDownload.onclick = () => exportFile(engineeringDownload);
$('#review-export').onclick = () => exportFile($('#review-export'));
engineeringPreview.addEventListener('close', () => {
    previewImage.removeAttribute('src');
    engineeringPng.removeAttribute('href');
});
function clearEngineering() {
    if (engineeringPreview.open)
        engineeringPreview.close();
    engineeringUrls.forEach(url => URL.revokeObjectURL(url));
    engineeringUrls = [];
    $('#engineering-content').innerHTML = '';
}
function beamRegions(entry) {
    return entry.regions_m ?? [[entry.x_m, entry.x_m]];
}
function beamSectionDetails(beam) {
    const points = new Map(beam.curve.map(point => [point.x, point]));
    const display = (value) => (Math.abs(value) < .0005 ? 0 : value).toFixed(3);
    const controlPoints = new Set([...beam.extremes.deflection, ...beam.extremes.loaded_profile ?? []].flatMap(beamRegions).flat());
    const stations = [...new Set([...beam.shear_steps.map(step => step.x), ...controlPoints])].sort((a, b) => a - b);
    let previous = 0;
    const rows = stations.map(x => {
        while (beam.shear_steps[previous + 1]?.x <= x)
            previous++;
        const step = beam.shear_steps[previous], point = points.get(x);
        const before = step.x === x ? step.left_kN : step.right_kN;
        const values = [point.moment, before, step.right_kN, point.deflection, point.loaded_profile_mm];
        const mark = controlPoints.has(x) ? '<span class="beam-section-mark">变形控制点</span>' : '';
        return `<tr data-beam-station="${x}" tabindex="-1"><th scope="row" title="${x} m">${display(x)}${mark}</th>${values.map(value => `<td>${display(value)}</td>`).join('')}</tr>`;
    }).join('');
    return `<details class="beam-sections" data-export-scope>
  <summary>纵梁截面明细 <span>${stations.length} 处</span></summary>
  <div class="beam-section-tools"><p>含横梁、托架、刚度变化处和变形控制点。位移向上为正。</p>
    <button type="button" class="button secondary" data-export="beam_csv">导出 CSV</button></div>
  <div class="beam-section-scroll" tabindex="0" role="region" aria-label="纵梁截面数据"><table>
    <thead><tr><th scope="col">距前端横梁 / m</th><th scope="col">弯矩 / kN·m</th>
      <th scope="col">前侧切向力 / kN</th><th scope="col">后侧切向力 / kN</th>
      <th scope="col">弹性变形 / mm</th><th scope="col">加载后线形 / mm</th></tr></thead><tbody>${rows}</tbody></table>
  </div><p class="engineering-export-status" role="status" data-export-status></p>
 </details>`;
}
function renderEngineering(snapshot, current, structural) {
    clearEngineering();
    const content = document.querySelector('#engineering-content');
    if (!structural) {
        content.innerHTML = '<div class="engineering-empty"><strong>尚未计算车架受力</strong><p>返回参数页，在“挂车受力与变形”中启用计算，填写货物支点和车架刚度后重新计算。</p></div>';
        return;
    }
    const cards = engineeringKinds.map(([kind, title]) => `<article class="engineering-item ${kind === 'deflection' ? 'engineering-wide' : ''}" data-beam-chart="${kind}" data-export-scope>
 <div class="engineering-title"><strong>${title}</strong><div class="engineering-actions">
 <button class="text-button" type="button" aria-label="放大${title}" data-beam-preview disabled>放大</button>
 <a class="text-button" aria-label="导出${title} PNG" data-beam-export hidden>PNG</a>
 <button class="text-button" type="button" aria-label="导出${title} DXF" data-export="${kind}_dxf" data-beam-dxf>DXF</button></div></div>
 <div class="engineering-picture"><img alt="${title}" hidden><span role="status" data-preview-status>正在生成…</span></div>
 <p class="engineering-export-status" role="status" data-export-status></p></article>`);
    content.innerHTML = `${beamSummary(structural)}${beamSectionDetails(structural)}<div class="engineering-grid">${cards.join('')}</div><p class="engineering-note">预览由 DXF 图纸渲染。图中荷载为货物静载，装载轮廓为示意。</p>`;
    const sectionsExport = content.querySelector('[data-export="beam_csv"]');
    sectionsExport.onclick = () => exportFile(sectionsExport);
    const table = content.querySelector('.beam-sections');
    content.querySelectorAll('[data-show-beam-station]').forEach(button => {
        button.onclick = () => {
            const row = table.querySelector(`[data-beam-station="${button.dataset.showBeamStation}"]`);
            if (!row)
                return;
            table.open = true;
            row.focus({ preventScroll: true });
            row.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        };
    });
    engineeringKinds.forEach(async ([kind, title]) => {
        const card = content.querySelector(`[data-beam-chart="${kind}"]`);
        const message = card.querySelector('[data-preview-status]');
        const cad = card.querySelector('[data-beam-dxf]');
        cad.onclick = () => exportFile(cad);
        try {
            const response = await WorkbenchApi.post('/api/export/' + kind, snapshot);
            if (!response.ok) {
                const data = await response.json();
                throw Error(data.error || '生成失败');
            }
            const blob = await response.blob();
            if (current !== editor.revision)
                return;
            const url = URL.createObjectURL(blob);
            engineeringUrls.push(url);
            const image = card.querySelector('img');
            image.src = url;
            image.hidden = false;
            message.hidden = true;
            const exportLink = card.querySelector('[data-beam-export]');
            const filename = `${projectFileStem(snapshot)}-${title}.png`;
            linkPreview(exportLink, url, filename);
            exportLink.hidden = false;
            const preview = card.querySelector('[data-beam-preview]');
            preview.onclick = () => {
                $('#engineering-preview-title').textContent = title;
                previewImage.alt = title;
                previewImage.src = url;
                linkPreview(engineeringPng, url, filename);
                engineeringDownload.dataset.export = kind + '_dxf';
                engineeringPreview.querySelector('[data-export-status]').textContent = '';
                engineeringPreview.showModal();
            };
            preview.disabled = false;
        }
        catch (e) {
            if (current === editor.revision)
                message.textContent = '生成失败：' + friendlyError(e.message);
        }
    });
}
function drawingSpec(kind) {
    return editor.result?.drawing_catalog?.find(entry => entry.kind === kind);
}
let drawingKind = 'support', drawingCircuit = '', drawingSection = 0;
const drawingCircuitSelect = document.querySelector('#drawing-circuit');
const drawingRouteSelect = document.querySelector('#drawing-route');
const drawingImage = document.querySelector('#drawing-image');
const drawingPng = document.querySelector('#drawing-png');
const retryDrawing = document.querySelector('#retry-drawing');
function drawingGroups(kind) {
    const hydraulic = editor.result?.results.hydraulic;
    if (!hydraulic)
        return [];
    if (kind === 'failure')
        return hydraulic.failure_cases.map((c) => c.group);
    if (kind === 'collapse' || kind === 'settled')
        return hydraulic.collapse.map((c) => c.group);
    return [];
}
function drawingKey(kind, circuit, section) { return `${kind}:${circuit}:${section}`; }
function routeFigureName(index) { return `路段${String(index).padStart(2, '0')}-力学工况图`; }
let drawingScale = 1, drawingX = 0, drawingY = 0, dragging = false, dragStartX = 0, dragStartY = 0;
function clearDrawings() {
    openedResultPanels.clear();
    clearComparison();
    clearEngineering();
    drawingCache.clear();
    drawingCircuit = '';
    drawingSection = 0;
    drawingImage.removeAttribute('src');
    drawingPng.disabled = true;
    $('#drawing-card').hidden = true;
    $('#process-card').hidden = true;
    $('#process-content').replaceChildren();
    $('#drawing-export-status').textContent = '';
}
function resetView() { drawingScale = 1; drawingX = 0; drawingY = 0; applyView(); }
function applyView() { $('#drawing-image').style.transform = `translate(${drawingX}px,${drawingY}px) scale(${drawingScale})`; }
function setZoom(factor) { drawingScale = Math.max(.5, Math.min(5, drawingScale * factor)); applyView(); }
async function requestDrawing(kind, circuit, section, snapshot) {
    const response = await WorkbenchApi.post(exportPath(kind, circuit, section), snapshot);
    if (!response.ok) {
        const { error } = await response.json();
        throw Error(String(error || '生成失败').includes('导出需要安装') ? '缺少绘图组件，请参阅使用手册。' : friendlyError(error || '生成失败'));
    }
    return response.blob();
}
function displayDrawing(url) {
    drawingImage.src = url;
    drawingPng.disabled = false;
    $('#drawing-message').textContent = '';
}
async function showDrawing(kind, snapshot, token, selection = { circuit: drawingCircuit, section: drawingSection }) {
    const spec = drawingSpec(kind);
    if (!spec) {
        $('#drawing-message').textContent = '图纸目录未加载，请重新打开软件后计算。';
        return;
    }
    const groups = drawingGroups(kind);
    const h = editor.result?.results.hydraulic;
    const routeSections = kind === 'route_forces' ? h?.route_sections?.sections ?? [] : [];
    drawingKind = kind;
    drawingCircuit = groups.includes(selection.circuit ?? '') ? selection.circuit : '';
    drawingSection = routeSections[(selection.section ?? 0) - 1] ? selection.section : 0;
    const selectedCircuit = drawingCircuit, selectedSection = drawingSection;
    const key = drawingKey(kind, selectedCircuit, selectedSection);
    drawingCircuitSelect.parentElement.hidden = !groups.length;
    drawingCircuitSelect.replaceChildren(new Option('全部回路', ''), ...groups.map(group => new Option(`${group} 回路`, group)));
    drawingCircuitSelect.value = selectedCircuit;
    drawingRouteSelect.parentElement.hidden = !routeSections.length;
    drawingRouteSelect.replaceChildren(new Option('给定坡面', '0'), ...routeSections.map((row, index) => new Option(row.name, String(index + 1))));
    drawingRouteSelect.value = String(selectedSection);
    resetView();
    document.querySelectorAll('[data-drawing]').forEach(button => {
        const active = button.dataset.drawing === kind;
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', String(active));
    });
    $('#drawing-export').hidden = !spec.cad;
    $('#drawing-card').classList.toggle('cad-sheet', spec.cad);
    const route = routeSections[selectedSection - 1];
    const detail = route ? `第 ${selectedSection} 路段 · ${route.name}` :
        '给定坡面 · 力学工况';
    $('#drawing-description').textContent = kind === 'forces' ? '水平回路静载 · 单悬架法向荷载' : kind === 'route_forces' ? detail :
        spec.cad ? '预览由 DXF 图纸渲染，可导出 DXF 或 PNG。' : '可缩放查看并导出 PNG。';
    $('#drawing-caption').textContent = kind === 'support' && snapshot.trailer_outline_enabled === true
        ? '黑线按输入绘制挂车外廓。外侧尺寸线标注挂车总长与总宽。' : spec.caption;
    $('#drawing-title').textContent = spec.label;
    $('#drawing-export-status').textContent = '';
    drawingImage.removeAttribute('src');
    drawingImage.alt = (selectedCircuit ? `${selectedCircuit} 回路 · ` : '') + $('#drawing-title').textContent;
    drawingPng.disabled = true;
    retryDrawing.hidden = true;
    const cached = drawingCache.get(key);
    if (cached) {
        displayDrawing(cached);
        return;
    }
    $('#drawing-message').textContent = '正在生成图纸…';
    try {
        const url = await drawingCache.load(key, token, () => requestDrawing(kind, selectedCircuit, selectedSection, snapshot));
        if (!url || token !== drawingCache.token)
            return;
        if (drawingKey(drawingKind, drawingCircuit, drawingSection) === key)
            displayDrawing(url);
    }
    catch (error) {
        if (token === drawingCache.token && drawingKey(drawingKind, drawingCircuit, drawingSection) === key) {
            $('#drawing-message').textContent = '图纸生成失败：' + error.message;
            retryDrawing.hidden = false;
        }
    }
}
function prepareDrawings() {
    const loss = editor.result.results.hydraulic;
    $('[data-drawing="route_forces"]').hidden = !loss?.road_loads && !loss?.route_sections?.sections?.length;
    $('[data-drawing="collapse"]').hidden = !loss?.collapse.length;
    $('[data-drawing="failure"]').hidden = !loss?.failure_cases.length;
    $('[data-drawing="settled"]').hidden = !loss?.collapse.some((entry) => entry.settled?.support_m);
    document.querySelectorAll('[data-drawing]').forEach(button => {
        const spec = drawingSpec(button.dataset.drawing);
        if (spec)
            button.textContent = spec.label;
    });
}
document.querySelectorAll('[data-drawing]').forEach(b => b.onclick = () => { if (editor.resultModel)
    showDrawing(b.dataset.drawing, editor.resultModel, drawingCache.token); });
$('#zoom-in').onclick = () => setZoom(1.25);
$('#zoom-out').onclick = () => setZoom(.8);
$('#zoom-reset').onclick = resetView;
drawingCircuitSelect.onchange = () => { if (editor.resultModel)
    showDrawing(drawingKind, editor.resultModel, drawingCache.token, { circuit: drawingCircuitSelect.value }); };
drawingRouteSelect.onchange = () => { if (editor.resultModel)
    showDrawing('route_forces', editor.resultModel, drawingCache.token, { section: Number(drawingRouteSelect.value) }); };
retryDrawing.onclick = () => { if (editor.resultModel)
    void showDrawing(drawingKind, editor.resultModel, drawingCache.token); };
drawingPng.onclick = () => {
    const url = drawingCache.get(drawingKey(drawingKind, drawingCircuit, drawingSection));
    if (!editor.resultModel || !url)
        return;
    const circuit = drawingCircuit ? `-${drawingCircuit}回路` : '';
    const title = drawingSection ? routeFigureName(drawingSection) : drawingFileName(drawingKind);
    void savePreview(drawingPng, url, `${projectFileStem(editor.resultModel)}${circuit}-${title}.png`);
};
$('#drawing-export').onclick = () => {
    const button = $('#drawing-export');
    if (!drawingSpec(drawingKind)?.cad)
        return;
    button.dataset.export = drawingKind + '_dxf';
    exportFile(button, drawingCircuit);
};
const viewport = $('#drawing-viewport');
viewport.addEventListener('wheel', (e) => { if (!$('#drawing-image').getAttribute('src'))
    return; e.preventDefault(); setZoom(e.deltaY < 0 ? 1.12 : 1 / 1.12); }, { passive: false });
viewport.addEventListener('pointerdown', (e) => { if (e.button !== 0 || !$('#drawing-image').getAttribute('src'))
    return; dragging = true; dragStartX = e.clientX - drawingX; dragStartY = e.clientY - drawingY; viewport.setPointerCapture(e.pointerId); viewport.classList.add('dragging'); });
viewport.addEventListener('pointermove', (e) => { if (dragging) {
    drawingX = e.clientX - dragStartX;
    drawingY = e.clientY - dragStartY;
    applyView();
} });
function endDrag() { dragging = false; viewport.classList.remove('dragging'); }
viewport.addEventListener('pointerup', endDrag);
viewport.addEventListener('pointercancel', endDrag);
const practiceDialog = document.querySelector('#practice-dialog');
let practiceIndex = 0, practiceError = '';
function trainingModel(input) {
    return typeof input?.training_case === 'string' && !!input.training_case.trim();
}
function currentPractice(input) {
    return examples.find(example => example.name === input?.training_case);
}
function exampleTitle(example) {
    return example.lesson?.title || exampleProjectName(String(example.model.case_name || example.name));
}
function formatLessonValue(value, check) {
    if (typeof value === 'boolean')
        return value ? '满足' : '未满足';
    if (typeof value === 'string')
        return value;
    if (typeof value !== 'number' || !Number.isFinite(value))
        return '未计算';
    const digits = check.digits ?? 0;
    const number = value.toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits });
    return check.unit ? number + ' ' + check.unit : number;
}
function lessonValues(lesson, calculated) {
    const rows = lesson.checks.map(check => {
        const expected = formatLessonValue(check.value, check);
        let value = calculated;
        if (calculated)
            for (const key of check.path)
                value = value?.[key];
        if (typeof value === 'number')
            value *= check.factor ?? 1;
        const actual = formatLessonValue(value, check);
        return `<tr><th scope="row">${esc(check.label)}</th><td>${esc(expected)}</td>${calculated ? `<td class="${actual === expected ? '' : 'practice-difference'}">${esc(actual)}</td>` : ''}</tr>`;
    }).join('');
    return `<table class="practice-values"><thead><tr><th scope="col">指标</th><th scope="col">原案例</th>${calculated ? '<th scope="col">本次计算</th>' : ''}</tr></thead><tbody>${rows}</tbody></table>`;
}
function renderPracticeNotice() {
    const active = trainingModel(editor.model), example = currentPractice(editor.model);
    $('#practice-notice').hidden = !active;
    $('#practice-notice-title').textContent = example ? exampleTitle(example) : String(editor.model.case_name || '练习模型');
    $('#practice-input-help').hidden = !example;
}
function renderPracticeResult(calculated) {
    const active = trainingModel(editor.resultModel), lesson = currentPractice(editor.resultModel)?.lesson;
    $('#practice-result').open = false;
    $('#practice-result').hidden = !active;
    $('#practice-result-help').hidden = !lesson;
    $('#practice-result-note').textContent = lesson?.title || '本次计算基于练习模型。';
    $('#practice-result-values').innerHTML = lesson ? lessonValues(lesson, calculated) : '';
}
function renderPracticeDetail() {
    const item = examples[practiceIndex], lesson = item?.lesson;
    $('#practice-load').disabled = !item;
    $('#practice-list').querySelectorAll('button[data-practice]').forEach(button => {
        button.setAttribute('aria-pressed', String(Number(button.dataset.practice) === practiceIndex));
    });
    const detail = $('#practice-detail');
    if (!item) {
        detail.textContent = practiceError || '正在读取练习案例…';
    }
    else if (!lesson) {
        detail.innerHTML = `<h3>${esc(exampleTitle(item))}</h3><p>载入后可按填写步骤查看参数、计算和出图。</p>`;
    }
    else {
        const preview = lesson.preview;
        const summary = preview ? `<section class="practice-preview" data-state="${esc(preview.state)}">
    <strong>预期综合判定 · ${esc(preview.state)}</strong><b>${esc(preview.topic)}</b>
    <p>${esc(professionalText(preview.reason))}</p></section>` : '';
        detail.innerHTML = `<h3>${esc(lesson.title)}</h3>${summary}<p>${esc(professionalText(lesson.intro))}</p>
    <h4>操作步骤</h4><ol>${lesson.steps.map(step => `<li>${esc(professionalText(step))}</li>`).join('')}</ol>
    <h4>结果对照</h4>${lessonValues(lesson)}
    <p class="practice-basis">方法来源 · ${esc(professionalText(lesson.basis))}</p>`;
    }
    detail.scrollTop = 0;
}
function renderPractice() {
    const groups = new Map();
    const ordered = Array.from(examples.entries()).sort(([, a], [, b]) => Number(b.lesson?.preview?.state === '满足') - Number(a.lesson?.preview?.state === '满足'));
    for (const [index, item] of ordered) {
        const category = item.lesson?.category || '其他练习';
        if (!groups.has(category))
            groups.set(category, []);
        const state = item.lesson?.preview?.state;
        const badge = state ? `<small data-state="${esc(state)}">${esc(state)}</small>` : '';
        groups.get(category).push(`<button type="button" data-practice="${index}" aria-pressed="false">${esc(exampleTitle(item))}${badge}</button>`);
    }
    $('#practice-list').innerHTML = [...groups].map(([category, items]) => `<h3>${esc(category)}</h3>${items.join('')}`).join('');
    renderPracticeDetail();
}
function openPractice() {
    if (editor.projectBusy || practiceDialog.open)
        return;
    const selected = examples.findIndex(example => example.name === editor.model.training_case);
    if (selected >= 0)
        practiceIndex = selected;
    renderPractice();
    practiceDialog.showModal();
    $('#practice-list [data-practice="' + practiceIndex + '"]')?.focus();
}
$('#open-practice').onclick = openPractice;
$('#practice-input-help').onclick = openPractice;
$('#practice-result-help').onclick = openPractice;
$('#practice-list').onclick = event => {
    const button = event.target.closest('[data-practice]');
    if (!button)
        return;
    practiceIndex = Number(button.dataset.practice);
    renderPracticeDetail();
};
$('#practice-load').onclick = () => projectAction(async () => {
    const item = examples[practiceIndex];
    if (!item || !practiceDialog.open)
        return;
    const input = prepareProject({ ...structuredClone(item.model), training_case: item.name });
    practiceDialog.close();
    if (!await confirmProjectChange('载入练习')) {
        practiceDialog.showModal();
        $('#practice-load').focus();
        return;
    }
    await installCopy(input);
    $('#field-case_name')?.focus();
});
function loadExamples() {
    fetch('/api/examples').then(async (response) => {
        const data = await response.json();
        if (!response.ok || !Array.isArray(data) || !data.length)
            throw Error(data.error || '未找到练习案例，请检查项目文件是否齐全。');
        examples = data;
        comparisonExample.append(...examples.map(example => {
            const state = example.lesson?.preview?.state;
            return new Option((example.lesson?.title || example.name) + (state ? ' · 预期' + state : ''), example.name);
        }));
        comparisonExample.hidden = false;
        renderPracticeNotice();
        if (practiceDialog.open)
            renderPractice();
        if (editor.resultModel && editor.result?.results && !$('#results-page').hidden)
            renderPracticeResult(editor.result.results);
    }).catch(error => {
        practiceError = error instanceof TypeError ? '无法读取练习案例。' : String(error.message);
        if (practiceDialog.open)
            renderPractice();
    });
}
const basisDocs = (window.STABILITY_DOCS || []);
let basisIndex = 0;
let lastModalFocus = null;
function renderBasis() {
    const tabs = $('#basis-tabs'), body = $('#basis-body');
    if (!basisDocs.length) {
        tabs.innerHTML = '';
        body.innerHTML = '<p>未找到内置文档，请运行 tools/build_docs.py 重新生成 frontend/docs.js。</p>';
        return;
    }
    if (basisIndex >= basisDocs.length)
        basisIndex = 0;
    tabs.innerHTML = basisDocs.map((doc, i) => `<button type="button" role="tab" aria-selected="${i === basisIndex}" data-doc="${i}" class="${i === basisIndex ? 'active' : ''}">${esc(doc.title)}</button>`).join('');
    body.innerHTML = basisDocs[basisIndex].html;
    body.scrollTop = 0;
    $('#doc-search').value = '';
    $('#doc-search-status').textContent = '';
    const headings = Array.from(body.querySelectorAll('h2'));
    $('#doc-toc').innerHTML = headings.map((h, i) => `<button type="button" data-doc-heading="${i}">${esc(h.textContent)}</button>`).join('');
}
function openBasis() {
    $('#modal-kicker').textContent = '使用帮助 · 文档';
    $('#modal-title').textContent = '使用手册与参考资料';
    $('#modal-sub').textContent = '按主题选择文档，可使用目录和搜索定位内容。';
    $('#basis-tabs').hidden = false;
    lastModalFocus = document.activeElement;
    $('#modal-foot').textContent = '参考资料用于追溯方法与适用范围。实际计算请使用经确认的工程资料，并核查适用标准。';
    renderBasis();
    $('#basis-modal').hidden = false;
    $('#basis-modal button[data-modal-close]').focus();
}
function closeBasis() { if ($('#basis-modal').hidden)
    return; $('#basis-modal').hidden = true; lastModalFocus?.focus(); }
$('#open-manual').onclick = () => { basisIndex = 0; openBasis(); };
const settingsMenu = $('#settings-menu');
function closeMenu() { settingsMenu.hidden = true; $('#settings').setAttribute('aria-expanded', 'false'); }
$('#settings').onclick = e => {
    e.stopPropagation();
    const willOpen = settingsMenu.hidden;
    settingsMenu.hidden = !willOpen;
    $('#settings').setAttribute('aria-expanded', String(willOpen));
};
document.addEventListener('click', e => { if (!settingsMenu.hidden && !e.target.closest('.settings-wrap'))
    closeMenu(); });
settingsMenu.addEventListener('click', e => {
    const item = e.target.closest('[data-menu]');
    if (!item)
        return;
    closeMenu();
    if (item.dataset.menu === 'review')
        openReviewVerify();
    else if (item.dataset.menu === 'recovery')
        openProjectRecovery();
    else
        openBasis();
});
$('#basis-modal').addEventListener('click', e => {
    const target = e.target;
    const reference = target.closest('#basis-body a[href]');
    if (reference && (reference.protocol === 'https:' || reference.protocol === 'http:') && reference.origin !== location.origin) {
        reference.target = '_blank';
        reference.rel = 'noopener noreferrer';
    }
    if (target.closest('[data-modal-close]')) {
        closeBasis();
        return;
    }
    const tab = target.closest('[data-doc]');
    if (tab) {
        basisIndex = Number(tab.dataset.doc) || 0;
        renderBasis();
        return;
    }
    const heading = target.closest('[data-doc-heading]');
    if (heading) {
        const h = $('#basis-body').querySelectorAll('h2')[Number(heading.dataset.docHeading)];
        if (h)
            h.scrollIntoView({ block: 'start' });
        return;
    }
});
$('#doc-search').oninput = () => {
    const body = $('#basis-body'), query = String($('#doc-search').value).trim();
    body.innerHTML = basisDocs[basisIndex].html;
    if (!query) {
        $('#doc-search-status').textContent = '';
        return;
    }
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) {
        const node = walker.currentNode;
        if (!node.parentElement?.closest('math'))
            nodes.push(node);
    }
    let count = 0, first = null;
    nodes.forEach(node => { const text = node.data, lower = text.toLocaleLowerCase(), q = query.toLocaleLowerCase(); let start = 0, index = lower.indexOf(q); if (index < 0)
        return; const fragment = document.createDocumentFragment(); while (index >= 0) {
        fragment.appendChild(document.createTextNode(text.slice(start, index)));
        const mark = document.createElement('mark');
        mark.textContent = text.slice(index, index + q.length);
        fragment.appendChild(mark);
        if (!first)
            first = mark;
        count++;
        start = index + q.length;
        index = lower.indexOf(q, start);
    } fragment.appendChild(document.createTextNode(text.slice(start))); node.replaceWith(fragment); });
    $('#doc-search-status').textContent = count ? '找到 ' + count + ' 处' : '没有找到';
    if (first)
        first.scrollIntoView({ block: 'center' });
};
document.addEventListener('keydown', e => { if (e.key === 'Escape') {
    closeBasis();
    closeMenu();
} });
$('#back-input').onclick = () => { $('#results-page').hidden = true; $('#input-page').hidden = false; document.body.classList.remove('results-mode'); window.scrollTo(0, 0); };
$('#calculate').onclick = run;
editor.replaceModel(normalizeModel(blankModel()));
render();
loadExamples();
// The same assessment rows are used by Word and the comparison service.
function assessmentStyle(state) {
    return state === '不满足' ? 'fail' : state === '待核' ? 'warn' : state === '满足' ? 'ok' : 'off';
}
function setVerdict(summary) {
    $('#status').textContent = '已核项目 · ' + (summary.rating ?? summary.state);
    $('#status').className = 'status ' + assessmentStyle(summary.state);
}
function assessmentHTML(summary) {
    const order = ['不满足', '待核', '满足', '未启用'];
    const ordered = [...summary.rows].sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
    const rows = ordered.map((row) => `<tr data-state="${esc(row.state)}" data-check="${esc(row.key)}">
   <th scope="row">${esc(row.label)}</th><td>${esc(row.detail)}</td>
   <td><span class="status ${assessmentStyle(row.state)}">${esc(row.rating ?? row.display)}</span></td></tr>`).join('');
    const followups = ordered.filter((row) => row.action);
    const followupHTML = followups.length ? `<section class="assessment-followup"><h3>整改与核定事项</h3><ul>${followups.map((row) => `<li><strong>${esc(row.state === '不满足' ? '整改' : '核定')} · ${esc(row.label)}</strong><p>${esc(row.detail)}</p><p>${esc(row.action)}</p></li>`).join('')}</ul></section>` : '';
    return `<section class="assessment"><header><span>${summary.failed.length} 项不合格 · ${summary.pending.length} 项待核定 · ${ordered.filter(row => row.state === '满足').length} 项合格</span>
   ${summary.failed.length + summary.pending.length ? '<label><input type="checkbox" id="issues-only"> 仅看不合格和待核定</label>' : ''}</header>
  <table><thead><tr><th>校核项</th><th>本次工况与控制值</th><th>判定</th></tr></thead><tbody>${rows}</tbody></table>
  ${followupHTML}<p>${esc(summary.advice[0])}</p><p>${esc(summary.advice.at(-1))}</p>
  <details class="measure"><summary>同工况实测对照</summary>
  <p>下载当前参数的模板，填写实测值与来源后导入。偏差为计算减实测，独立记录，不改变校核结论。</p>
  <button type="button" class="button secondary" data-measure="template">下载实测模板</button>
  <button type="button" class="button secondary" data-measure="open">导入实测 CSV</button>
  <button type="button" class="button secondary" data-measure="save" hidden>导出对照 JSON</button>
  <input type="file" accept=".csv" id="measured-file" hidden>
  <p id="measure-status" role="status"></p><div id="measure-table"></div></details></section>`;
}
// Keep incomplete entries editable. Only complete models go to the local solver.
function scheduleCheck() {
    const current = ++checkRequest;
    window.clearTimeout(checkTimer);
    const box = $('#live-check');
    box.hidden = true;
    checkTimer = window.setTimeout(async () => {
        const message = (text, state) => {
            if (current !== checkRequest)
                return;
            box.hidden = false;
            box.className = state;
            box.textContent = text;
        };
        if (!editor.changed)
            return;
        const issues = fields.flatMap(group => missingOf(group));
        const error = issues.find(f => String(editor.model[f[0]] ?? '').trim() !== '');
        if (error) {
            message(error[1] + ' · ' + fieldProblem(error), 'warn');
            return;
        }
        if (!explicitLayout() && !editor.model.manual) {
            const [n, n1, n2, pitch, x] = ['n', 'n1', 'n2', 'a_m', 'xg_mm'].map(enteredNumber);
            if (editor.model.mode && n1 + n2 === n && n1 > 0 && n2 > 0 && pitch > 0 && Number.isFinite(x)) {
                const sign = editor.model.mode === '三点·一点在前两点在后' ? 1 : -1;
                const limits = [sign * n2 * pitch * 500, -sign * n1 * pitch * 500].sort((a, b) => a - b);
                if (x <= limits[0] || x >= limits[1]) {
                    message(`重心投影不在支承内部 · 纵向偏移应在 ${limits[0]} 与 ${limits[1]} mm 之间`, 'fail');
                    return;
                }
            }
        }
        if (issues.length) {
            message('全工程还有 ' + issues.length + ' 项待填或核实 · ' + issues[0][1], 'off');
            return;
        }
        try {
            const reply = await WorkbenchApi.post('/api/calculate-presentation', calculationInput());
            const data = await reply.json();
            if (!reply.ok) {
                message(friendlyError(data.error), 'fail');
                return;
            }
            const a = data.results.assessment;
            message(['实时预检', a.rating ?? a.state, ...a.failed, ...a.pending].join(' · '), assessmentStyle(a.state));
        }
        catch {
            message('实时预检暂不可用，请点击开始计算核对。', 'warn');
        }
    }, 420);
}
const libraryDialog = $('#library');
let libraryKind = 'project', libraryKeys = [], libraryEntries = [];
let libraryBusy = false;
let vehicleFilter = 'all';
function libraryApi() {
    const api = desktopProjects();
    if (!api?.library_list)
        throw Error('本机资料库请在桌面版使用。');
    return api;
}
function libraryStatus(text) { $('#library-status').textContent = text; }
async function libraryWork(work) {
    if (libraryBusy)
        return;
    libraryBusy = true;
    libraryDialog.setAttribute('aria-busy', 'true');
    try {
        await work();
    }
    catch (error) {
        libraryStatus(friendlyError(error.message || String(error)));
    }
    finally {
        libraryBusy = false;
        libraryDialog.removeAttribute('aria-busy');
    }
}
function renderLibrary() {
    const q = $('#library-query').value.trim().toLowerCase();
    const rows = libraryEntries.filter(e => e.kind === libraryKind &&
        (libraryKind !== 'vehicle' || vehicleFilter === 'all' || (e.vehicle_source ?? 'personal') === vehicleFilter) &&
        [e.title, e.revision, e.details].join(' ').toLowerCase().includes(q));
    document.querySelectorAll('[data-vehicle-filter]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.vehicleFilter === vehicleFilter)));
    $('#library-list').innerHTML = rows.map(e => `<article>
<div><strong>${e.training ? '练习 · ' : ''}${esc(e.title)}</strong> <small>${esc(e.revision)}</small>
 ${libraryKind === 'vehicle' ? `<span class="vehicle-kind" data-kind="${e.vehicle_source ?? 'personal'}">${e.vehicle_source === 'legacy_reference' ? '旧库车型参考' : '我的实车配置'}</span>` : ''}
 <p>${esc(e.details)}</p>
 ${e.missing_vehicle_keys?.length ? `<small>未填：${esc(e.missing_vehicle_keys.map(key => fieldNames[key] || key).join('、'))}</small>` :
        `<small>${new Date(e.created).toLocaleString('zh-CN', { hour12: false })}</small>`}</div>
 <button type="button" class="button secondary" data-use="${esc(e.id)}">${libraryKind === 'vehicle' ? '查看并套用' : '打开副本'}</button>
 ${e.vehicle_source === 'legacy_reference' ? '' : `<button type="button" class="text-button" data-remove="${esc(e.id)}">移除</button>`}</article>`).join('') ||
        '<p class="library-empty">' + (q ? '未找到匹配记录。' : '暂无记录。可将当前参数保存到本机资料库。') + '</p>';
}
async function refreshLibrary() {
    const data = await libraryApi().library_list();
    libraryKeys = data.vehicle_keys;
    libraryEntries = data.records;
    renderLibrary();
}
function openLibrary(kind) {
    if (editor.projectBusy || libraryBusy || libraryDialog.open)
        return;
    const vehicle = kind === 'vehicle';
    libraryKind = kind;
    vehicleFilter = 'all';
    $('#library-vehicle-filter').hidden = !vehicle;
    $('#library-title').textContent = vehicle ? '车辆参数库' : '工程版本';
    $('#library-note').textContent = vehicle ? '旧库车型只供参考。请用已核过的轴数、整车质量和标定数据另存实车配置。套用不改变本工程的货物、重心或路线。' : '各版本独立保存在本机。打开版本会创建副本，原文件保持不变。';
    $('#library-name').value = vehicle ? String(editor.model.vehicle_name || '') : String(editor.model.case_name || '');
    $('#library-label').textContent = vehicle ? '车型与配置名称' : '工程版本名称';
    $('#library-query').value = '';
    $('#library-confirm').hidden = true;
    $('#library-save').textContent = vehicle ? '另存我的实车配置' : '保存新版本';
    $('#library-import').hidden = !vehicle;
    $('#library-list').innerHTML = '';
    libraryStatus('');
    libraryDialog.showModal();
    void libraryWork(refreshLibrary);
}
$('#open-projects').onclick = () => openLibrary('project');
$('#open-vehicles').onclick = () => openLibrary('vehicle');
$('#library-query').oninput = renderLibrary;
$('#library-vehicle-filter').onclick = (e) => {
    const target = e.target.closest('[data-vehicle-filter]');
    if (target) {
        vehicleFilter = target.dataset.vehicleFilter;
        renderLibrary();
    }
};
$('#library-save').onclick = () => libraryWork(async () => {
    commitAxleCount();
    const title = $('#library-name').value.trim();
    if (!title)
        throw Error('请填写名称');
    const snapshot = { ...calculationInput(), format: MODEL_FORMAT, schema_version: MODEL_VERSION };
    if (libraryKind === 'vehicle')
        snapshot.vehicle_name = title;
    await libraryApi().library_add(libraryKind, title, snapshot);
    if (libraryKind === 'vehicle')
        vehicleFilter = 'personal';
    $('#library-query').value = '';
    await refreshLibrary();
    libraryStatus('已保存本机副本 · ' + title + '。原工程文件未更新。');
});
function confirmLibrary(question, detail, apply) {
    $('#library-question').textContent = question;
    $('#library-detail').textContent = detail;
    $('#library-confirm').hidden = false;
    $('#library-cancel').focus();
    $('#library-accept').onclick = () => libraryWork(async () => {
        $('#library-confirm').hidden = true;
        await apply();
    });
}
$('#library-cancel').onclick = () => { $('#library-confirm').hidden = true; };
function previewVehicle(title, source, training, category = 'project_file') {
    // The library whitelist is authoritative. Applying a profile never copies project data.
    const before = editor.revision, previousPage = overviewMode ? 0 : page;
    const candidate = { ...editor.model };
    for (const key of libraryKeys) {
        delete candidate[key];
        if (Object.prototype.hasOwnProperty.call(source, key))
            candidate[key] = structuredClone(source[key]);
    }
    if (!candidate.vehicle_name)
        candidate.vehicle_name = title.slice(0, 160);
    candidate.vehicle_reference_kind = category;
    candidate.vehicle_reference_training = training;
    const next = prepareProject(candidate);
    const format = (value) => {
        if (value === undefined || value === null || String(value).trim() === '')
            return '未填';
        if (typeof value === 'boolean')
            return value ? '开启' : '关闭';
        const text = typeof value === 'object' ? JSON.stringify(value) : String(value);
        return text.length > 145 ? text.slice(0, 144) + '…' : text;
    };
    const changes = libraryKeys.filter(k => JSON.stringify(editor.model[k]) !== JSON.stringify(next[k]))
        .map(key => `${fieldNames[key] || key}　${format(editor.model[key])} → ${format(next[key])}`);
    const missing = ['n', 'm2_t', 'a_m', 'd_m', 'H2_m', 'H0_m'].filter(key => format(next[key]) === '未填');
    const notes = [
        category === 'legacy_reference' ? '旧库只供参考。没有记录的轴数、整车质量等不会从当前车辆继承。' : '只替换车辆参数，不改货物、重心、路线，也不改库里任何已保存的记录。',
        training ? '资料来自练习；使用前请用实车参数核对。' : '',
        source.case_vehicle_source ? '资料来源：' + source.case_vehicle_source : '',
        missing.length ? '套用后仍缺：' + missing.map(key => fieldNames[key]).join('、') + '。' : '',
        '以下是当前工程的变化；「→ 未填」表示清空原车辆字段。',
        changes.join('\n') || '车辆参数相同。'
    ];
    confirmLibrary('套用车型「' + title + '」并替换当前车辆配置？', notes.filter(Boolean).join('\n'), async () => {
        if (before !== editor.revision) {
            libraryStatus('当前参数已改变，请重新预览后再套用。');
            return;
        }
        editor.replaceModel(next, editor.projectLocation, true);
        page = availablePages().includes(previousPage) ? previousPage : 2;
        overviewMode = false;
        $('#toggle-view').textContent = '分组总览';
        invalidKeys.clear();
        libraryDialog.close();
        $('#back-input').click();
        refreshModelView();
        render();
        paintProjectState('已套用 ' + title + ' · 未保存');
    });
}
$('#library-import').onclick = () => libraryWork(async () => {
    const ref = await libraryApi().choose_reference_model();
    if (!ref)
        return;
    if ('error' in ref)
        throw Error(ref.error);
    previewVehicle(ref.name, checkOpenedProject(ref.model), !!ref.model.training_case);
});
$('#library-list').onclick = event => libraryWork(async () => {
    const button = event.target.closest('button');
    if (!button)
        return;
    const id = button.dataset.use || button.dataset.remove;
    const item = await libraryApi().library_read(id);
    if (button.dataset.remove) {
        if (item.vehicle_source === 'legacy_reference')
            throw Error('旧库参考不能从这里移除');
        confirmLibrary('从本机资料库移除「' + item.title + '」？', '仅移除此条记录，保留原工程文件。', async () => {
            await libraryApi().library_remove(item.id);
            await refreshLibrary();
            libraryStatus('已移除本机记录。');
        });
    }
    else if (item.kind === 'project') {
        const input = prepareProject(item.model);
        libraryDialog.close();
        await projectAction(async () => {
            if (!await confirmProjectChange('打开工程版本'))
                return;
            await installCopy(input, true);
            paintProjectState('版本副本 · 未保存');
        });
    }
    else
        previewVehicle(item.title, item.model, item.training, item.vehicle_source ?? 'personal');
});
libraryDialog.oncancel = event => {
    if (libraryBusy)
        event.preventDefault();
    else if (!$('#library-confirm').hidden) {
        event.preventDefault();
        $('#library-confirm').hidden = true;
    }
};
const observations = new WeakMap();
async function measurementAction(action, file) {
    const panel = $('#result .measure');
    const status = $('#measure-status');
    const save = $('[data-measure=save]');
    if (!panel || !editor.resultModel || panel.hasAttribute('aria-busy'))
        return;
    if (action === 'open') {
        $('#measured-file').click();
        return;
    }
    panel.setAttribute('aria-busy', 'true');
    const current = editor.resultModel;
    try {
        const stem = projectFileStem(current);
        if (action === 'save') {
            const data = observations.get(panel);
            if (data)
                status.textContent = await saveExport(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), stem + '-实测对照.json');
            return;
        }
        const request = { model: current };
        if (file) {
            save.hidden = true;
            observations.delete(panel);
            $('#measure-table').replaceChildren();
            request.table = await file.text();
        }
        const reply = await WorkbenchApi.post('/api/measure', request);
        const data = await reply.json();
        if (!panel.isConnected || editor.resultModel !== current)
            return;
        if (!reply.ok)
            throw Error(data.error || '实测对照失败');
        if (!file) {
            status.textContent = await saveExport(new Blob(['\ufeff', data.template], { type: 'text/csv;charset=utf-8' }), stem + '-实测模板.csv');
            return;
        }
        observations.set(panel, data);
        save.hidden = false;
        status.textContent = '已对照 ' + data.checks.length + ' 个测点。重新计算前请导出记录。';
        $('#measure-table').innerHTML = `<table><thead><tr><th>测点</th><th>实测</th><th>计算</th><th>差值</th><th>偏差</th><th>记录来源</th></tr></thead><tbody>${data.checks.map((r) => `<tr><th>${esc(r.point)} / ${esc(r.unit)}</th><td>${r.observed}</td><td>${r.predicted.toFixed(4)}</td><td>${r.delta.toFixed(4)}</td><td>${r.relative_pct === null ? '—' : r.relative_pct.toFixed(2) + '%'}</td><td>${esc(r.source)}</td></tr>`).join('')}</tbody></table>`;
    }
    catch (error) {
        status.textContent = String(error.message || error);
    }
    finally {
        panel.removeAttribute('aria-busy');
    }
}
$('#result').addEventListener('click', event => {
    const kind = event.target.closest('[data-measure]')?.dataset.measure;
    if (kind)
        void measurementAction(kind);
});
$('#result').addEventListener('change', event => {
    if (event.target.id !== 'measured-file')
        return;
    const file = event.target.files[0];
    event.target.value = '';
    if (file)
        void measurementAction('compare', file);
});
const toolbarPaths = {
    'open-projects': 'M3 5h7l2 3h9v12H3z M7 12h10M7 16h6',
    'open-vehicles': 'M2 6h12v11H2z M14 10h4l4 4v3h-8 M8 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    'new-model': 'M12 4v16M4 12h16',
    'save': 'M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8',
    'save-as': 'M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8',
    'open-model': 'M3 18V5h7l2 3h8v3M3 20l3-9h16l-3 9z',
    'open-manual': 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14',
    'open-practice': 'M3 9l9-5 9 5-9 5z M6 11v6l6 3 6-3v-6M21 9v7',
    'settings': 'M3 6h6m4 0h8M3 12h11m4 0h3M3 18h4m4 0h10M9 4h4v4H9zM14 10h4v4h-4zM7 16h4v4H7z'
};
for (const [id, d] of Object.entries(toolbarPaths)) {
    $('#' + id).insertAdjacentHTML('afterbegin', `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${d}"/></svg>`);
}
// Size the preview against the actual toolbars, including wrapped route selectors.
function fitDrawingArea() {
    const panel = $('#drawing-card');
    if (panel.hidden || !document.body.classList.contains('results-mode'))
        return;
    const viewport = $('#drawing-viewport').getBoundingClientRect();
    const chrome = viewport.top + window.scrollY + panel.getBoundingClientRect().bottom - viewport.bottom;
    panel.style.setProperty('--drawing-chrome', Math.ceil(chrome + 15) + 'px');
}
const drawingResize = new ResizeObserver(fitDrawingArea);
for (const selector of ['.drawing-head', '.drawing-tabs', '.drawing-caption', '.results-heading', '.result-tabs', '#drawing-export-status']) {
    drawingResize.observe($(selector));
}
window.addEventListener('resize', fitDrawingArea);
// Only a parent with the transferred channel receives the document state.
function connectEmbedded() {
    if (parent === window || new URLSearchParams(location.search).get('embedded') !== '1')
        return;
    document.body.classList.add('hosted');
    function connect(event) {
        if (event.source !== parent || event.data?.type !== 'stability:connect' || !event.ports[0])
            return;
        window.removeEventListener('message', connect);
        const port = event.ports[0];
        document.body.classList.toggle('host-header', event.data.header);
        document.body.classList.toggle('host-nav', event.data.navigation);
        const state = () => ({ model: { ...recoverySnapshot().model, stability_kind: editor.resultModel ? 'case' : 'draft' }, changed: editor.changed,
            revision: editor.editVersion, page, pages: availablePages() });
        const load = (input) => {
            displayProject(input, null);
            return state();
        };
        async function request({ action, value }) {
            switch (action) {
                case 'state': return state();
                case 'load': return load(value);
                case 'page':
                    if (!availablePages().includes(value))
                        throw Error('该参数页不可用');
                    $('#back-input').click();
                    openInputPage(value);
                    return state();
                case 'calculate': {
                    if ($('#calculate').disabled)
                        throw Error('正在计算');
                    const version = editor.editVersion;
                    await run();
                    if (version !== editor.editVersion)
                        throw Error('参数已变化，请重新计算');
                    if (!editor.result)
                        throw Error($('#input-error').hidden ?
                            $('#input-checklist-list').textContent || '请核对输入' : $('#input-error').textContent);
                    return editor.result;
                }
                case 'export': {
                    if (!editor.resultModel)
                        throw Error('请先计算当前工程');
                    if (!/^[a-z_]+$/.test(value.kind))
                        throw Error('导出类型无效');
                    const version = editor.editVersion;
                    const response = await WorkbenchApi.post(exportPath(value.kind, value.circuit, value.section), editor.resultModel);
                    if (!response.ok)
                        throw Error((await response.json()).error);
                    const blob = await response.blob();
                    if (version !== editor.editVersion)
                        throw Error('工程已改变，导出已取消');
                    return blob;
                }
                default: throw Error('不支持的工作台请求');
            }
        }
        try {
            if (event.data.initial != null)
                load(event.data.initial);
            editor.onChange = () => queueMicrotask(() => port.postMessage({ event: 'changed', value: state() }));
            port.onmessage = async ({ data }) => {
                try {
                    port.postMessage({ id: data.id, value: await request(data) });
                }
                catch (e) {
                    port.postMessage({ id: data.id, error: e.message });
                }
            };
            port.postMessage({ id: 0, value: state() });
            window.addEventListener('pagehide', () => { port.close(); clearDrawings(); }, { once: true });
        }
        catch (e) {
            port.postMessage({ id: 0, error: e.message });
        }
    }
    window.addEventListener('message', connect);
}
connectEmbedded();

const $ = (s) => document.querySelector(s);
const fields = [
    { title: '工程信息', desc: '填写项目名称和编制信息。', fields: [['case_name', '项目名称', 'text'], ['case_section', '运输路段', 'text'], ['case_date', '编制日期', 'date'], ['case_author', '编制人', 'text']] },
    { title: '货物参数', desc: '按货物资料填写尺寸、质量和重心。', fields: [['m1_t', '货物质量', 't'], ['cargo_L', '货物长度', 'm'], ['cargo_W', '货物宽度', 'm'], ['cargo_H', '货物高度 / 直径', 'm'], ['hg_m', '货物重心高出车板', 'm', '从车板上表面到货物重心的垂直距离'], ['shape', '货物截面形状', 'select', ['矩形（箱体、变压器等）', '圆形截面（化工反应器、油罐等）']]] },
    { title: '挂车参数', desc: '按车辆说明书填写；不确定时联系车辆提供方。', fields: [['column_count', '悬架纵列数', 'select', ['2纵列', '3纵列', '4纵列'], '三、四纵列的计算正在完善，暂不可用于校核。'], ['m2_t', '挂车质量', 't'], ['d_m', '车板上表面离地高度', 'm'], ['H2_m', '挂车重心离地高度', 'm'], ['H0_m', '稳定面离地高度', 'm'], ['n', '挂车轴数', '轴'], ['a_m', '相邻轴距', 'm'], ['b_m', '左右纵列距', 'm'], ['Nmax_kN', '允许最大轴载', 'kN'], ['D_mm', '液压缸柱塞直径', 'mm'], ['hyd_c', '油压与支承力关系：常数项', 'kN'], ['hyd_lambda', '油压与支承力关系：系数', 'kN/MPa'], ['dmin_m', '无负荷时挂车最低高度', 'm'], ['s_tyre_m', '轮胎最大下沉量', 'm']] },
    { title: '支承与编点', desc: '按实际油路选择编点；两组轴数之和应等于总轴数。', fields: [['mode', '编点方式', 'select', ['三点·一点在前两点在后', '三点·两点在前一点在后']], ['n1', '一点组轴数', '轴'], ['n2', '两点组轴数', '轴'], ['xg_mm', '重心纵向偏移', 'mm', '以挂车轴线中点为零，向前为正。'], ['yg_mm', '重心横向偏移', 'mm', '当前计算方法仅支持重心位于横向中心，请填写 0。'], ['manual', '手工输入合力位置', 'bool'], ...['xA', 'yA', 'xB', 'yB', 'xC', 'yC'].map(x => ['mp_' + x, '合力位置 ' + ({ 'xA': 'A点纵向', 'yA': 'A点横向', 'xB': 'B点纵向', 'yB': 'B点横向', 'xC': 'C点纵向', 'yC': 'C点横向' }[x]), 'mm', '以挂车轴线中点为原点；纵向向前、横向向右为正。'])] },
    { title: '挂车受力与变形', desc: '按两个货物支点计算。刚度和限值须采用整车口径。', fields: [['beam_enabled', '挂车受力与变形计算', 'bool'], ['beam_front_m', '前货物支点位置', 'm', '从前端横梁向后测量；车架计算长度为轴数乘轴距。'], ['beam_rear_m', '后货物支点位置', 'm', '从前端横梁向后测量。'], ['beam_cargo_xg_mm', '货物重心纵向偏移', 'mm', '以挂车轴线中点为零，向前为正；请单独核对货物重心。'], ['beam_e_mpa', '弹性模量', 'MPa'], ['beam_i_mm4', '整车纵梁总惯性矩', 'mm⁴', '填写参与共同受力纵梁的总惯性矩，不能直接填单根梁数据。'], ['beam_positive_limit', '允许正弯矩', 'kN·m', '可留空；留空时只计算，不作限值判定。'], ['beam_negative_limit', '允许负弯矩', 'kN·m', '填写允许负弯矩的绝对值；可留空。'], ['beam_shear_limit', '允许剪力', 'kN', '可留空。'], ['beam_deflection_limit', '允许变形', 'mm', '可留空。']] },
    { title: '轮胎与储能器', desc: '按实际轮胎和储能器参数填写。', fields: [['q_tyre', '单个悬架轮胎数', '个'], ['Kp_mm_per_kN', '轮胎荷载与下沉量的斜率', 'mm/kN'], ['tyre_rated_kN', '轮胎额定荷载', 'kN'], ['acc_on', '液压储能器', 'bool'], ['p0_MPa', '气囊初内压', 'MPa'], ['V0_L', '储能器容积', 'L'], ['i_acc', '共用储能器的悬架数', '个']] },
    { title: '制动与风载', desc: '按车辆和线路条件填写。', fields: [['Mj_kNm', '车轮制动力矩', 'kN·m'], ['mu_road', '道路附着系数', ''], ['r_m', '车轮动力半径', 'm'], ['wind_level', '风力等级', 'select', Array.from({ length: 10 }, (_, i) => (i + 3) + '级')], ['terrain', '地面粗糙度类别', 'select', ['A', 'B', 'C', 'D'], 'A：海岸、沙漠；B：乡村、郊区；C：密集建筑市区；D：高层密集市区']] },
    { title: '道路与计算口径', desc: '填写路线坡度和安全系数，选择计算口径。', fields: [['tan_gamma_pct', '道路纵坡', '%'], ['tan_alpha_pct', '道路横坡', '%'], ['eps_pct', '两侧装载压力误差', '%'], ['k1', '倾覆安全系数', ''], ['k2', '悬架超载安全系数', ''], ['kc', '车辆荷载系数', ''], ['beta1_mode', '轮胎变形角取值口径', 'select', ['原书口径', '严格口径']], ['eval_boundary', '评价边界口径', 'select', ['原书口径', '严格口径']]] }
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
let model = {}, examples = [], page = 0, result = null, revision = 0, resultModel = null, changed = false, modelOrigin = 'example';
const MODEL_FORMAT = 'wenxing-stability-model', MODEL_VERSION = 2;
function todayISO() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }
// 新建模型只预置"结构性"选项，工程数值一律留空，避免误用示例数值直接计算。
function blankModel() {
    return { format: MODEL_FORMAT, schema_version: MODEL_VERSION, case_date: todayISO(),
        column_count: '2纵列', mode: '三点·一点在前两点在后', shape: '矩形（箱体、变压器等）',
        manual: false, beam_enabled: false, acc_on: false, yg_mm: '0',
        beta1_mode: '原书口径', eval_boundary: '原书口径' };
}
// 读入模型后补齐结构性默认值：旧模型可能没有 manual / beam_enabled / acc_on 等键。
function normalizeModel(input) {
    const m = { ...input };
    for (const key of ['manual', 'beam_enabled', 'acc_on'])
        if (typeof m[key] !== 'boolean')
            m[key] = m[key] === true || m[key] === 'true';
    if (!m.column_count)
        m.column_count = '2纵列';
    if (!m.mode)
        m.mode = '三点·一点在前两点在后';
    if (!m.shape)
        m.shape = '矩形（箱体、变压器等）';
    if (m.yg_mm === undefined || m.yg_mm === null || m.yg_mm === '')
        m.yg_mm = '0';
    return m;
}
// ---- 逐页必填校验：没填不给翻页 ----
let invalidKeys = new Set();
const OPTIONAL_KEYS = new Set(['case_section', 'case_author', 'beam_positive_limit', 'beam_negative_limit', 'beam_shear_limit', 'beam_deflection_limit']);
function visibleFields(group) {
    return group.fields.filter(([key]) => (!key.startsWith('mp_') || model.manual === true) && (!key.startsWith('beam_') || key === 'beam_enabled' || model.beam_enabled === true));
}
function isRequired(field) { return !OPTIONAL_KEYS.has(field[0]); }
const signedKeys = new Set(['tan_gamma_pct', 'tan_alpha_pct', 'xg_mm', 'yg_mm', 'beam_cargo_xg_mm', ...['xA', 'yA', 'xB', 'yB', 'xC', 'yC'].map(x => 'mp_' + x)]);
const zeroKeys = new Set(['H0_m', 'hyd_c', 's_tyre_m', 'eps_pct', 'beam_front_m']);
const integerKeys = new Set(['n', 'n1', 'n2', 'q_tyre', 'i_acc']);
function fieldProblem(field) {
    const [key, , type] = field, value = model[key];
    if (type === 'bool')
        return typeof value === 'boolean' ? '' : '请选择';
    if (type === 'select') {
        if (value === undefined || value === null || value === '')
            return '请选择';
        if (key === 'column_count' && value !== '2纵列' && String(value) !== '2')
            return '暂不支持';
        return '';
    }
    if (type === 'text' || type === 'date')
        return String(value ?? '').trim() || !isRequired(field) ? '' : '请填写';
    if (value === undefined || value === null || String(value).trim() === '')
        return isRequired(field) ? '请填写' : '';
    const number = Number(value);
    if (!Number.isFinite(number))
        return '请输入有效数字';
    if (integerKeys.has(key) && !Number.isInteger(number))
        return '请输入整数';
    if (!signedKeys.has(key) && (zeroKeys.has(key) ? number < 0 : number <= 0))
        return zeroKeys.has(key) ? '不能小于零' : '必须大于零';
    if (key === 'yg_mm' && number !== 0)
        return '当前仅支持 0';
    if (key === 'n2' && Number(model.n) > 0 && Number(model.n1) > 0 && Number(model.n1) + number !== Number(model.n))
        return '两组轴数之和应等于总轴数';
    if (key === 'beam_rear_m' && String(model.beam_front_m ?? '').trim() !== '' && number <= Number(model.beam_front_m))
        return '必须大于前货物支点位置';
    return '';
}
function isBlank(field) { return !!fieldProblem(field); }
function unitOf(field) {
    const type = field[2];
    if (type === 'text')
        return '文字';
    if (type === 'date')
        return '日期';
    if (type === 'select' || type === 'bool')
        return '选择';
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
    const missing = missingOf(fields[page]);
    invalidKeys = new Set(missing.map(field => field[0]));
    render();
    showPageError(missing);
    if (missing.length) {
        const first = $('#field-' + missing[0][0]);
        if (first)
            first.focus();
        return false;
    }
    return true;
}
function validateAll() {
    for (let i = 0; i < fields.length; i++) {
        const missing = missingOf(fields[i]);
        if (missing.length) {
            page = i;
            overviewMode = false;
            $('#toggle-view').textContent = '分组总览';
            invalidKeys = new Set(missing.map(field => field[0]));
            render();
            showPageError(missing);
            const first = $('#field-' + missing[0][0]);
            if (first)
                first.focus();
            return i;
        }
    }
    invalidKeys = new Set();
    $('#page-error').hidden = true;
    return -1;
}
const fieldNames = Object.fromEntries(fields.flatMap(group => group.fields.map(field => [field[0], field[1]])));
function plainTitle(title) { return title.replace(/\s+[A-Za-z][A-Za-z0-9_]*(?=\s|（|$)/g, token => /^[ABC]$/.test(token.trim()) ? token : '').replace(/[α-ωΑ-Ω][a-zA-Z0-9]*/g, '').replace(/\s+/g, ' ').trim(); }
function friendlyError(message) {
    const names = { ...fieldNames, manual_points: '手工编点坐标', wind_level: '风力等级', mode: '编点方式', shape: '货物截面形状', terrain: '地面粗糙度', acc_on: '液压储能器', yg_mm: '重心横向偏移' };
    return String(message).replace(/数值必须有限且符合正数要求/g, '请输入大于零的有效数值').replace(/必须是整数/g, '请输入整数').replace(/请填写有效数字/g, '请填写有效数值').replace(/\b[A-Za-z][A-Za-z0-9_]*\b/g, word => names[word] || ({ yg: '重心横向偏移', n1: '一点组轴数', n2: '两点组轴数', yA: 'A点横向坐标', xB: 'B点纵向坐标', xC: 'C点纵向坐标', yB: 'B点横向坐标', yC: 'C点横向坐标' }[word] || word));
}
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function invalidate() { revision++; clearDrawings(); $('#input-error').hidden = true; changed = true; result = null; resultModel = null; $('#status').textContent = '参数已修改'; $('#status').className = 'status'; $('#result').innerHTML = '<div class="empty-icon">↗</div><h3>参数已修改</h3><p>请重新计算，以查看与当前参数对应的结果。</p>'; }
function updateGuide() {
    const visible = visibleFields(fields[page]), required = visible.filter(isRequired);
    const pending = required.filter(f => !!fieldProblem(f));
    $('#guide-req-title').textContent = pending.length ? '待检查 ' + pending.length + ' 项' : '必填项已填写';
    $('#guide-list').innerHTML = visible.map(f => { const problem = fieldProblem(f), status = problem || (!isRequired(f) && !String(model[f[0]] ?? '').trim() ? '选填' : '已填写'); return `<li><button type="button" class="guide-field" data-guide-field="${esc(f[0])}" title="定位到${esc(f[1])}"><span class="nm">${esc(f[1])}</span><em>${esc(unitOf(f))}</em><i class="${problem ? '' : 'opt'}">${esc(status)}</i></button></li>`; }).join('');
}
$('#guide-list').onclick = e => { const b = e.target.closest('[data-guide-field]'); if (b) {
    const input = $('#field-' + b.dataset.guideField);
    if (input) {
        input.focus();
        input.scrollIntoView({ block: 'nearest' });
    }
} };
function pageHint(group, count) {
    if (group.title === '挂车受力与变形' && count <= 2)
        return '<div class="page-hint"><strong>车架受力计算</strong><p>关闭时仅计算稳定性和塌点。启用后，请填写支点位置、货物重心和车架刚度。</p><ul><li>未填允许值时，该项显示「未校核」。</li><li>惯性矩须采用整车口径。</li></ul></div>';
    if (count <= 2)
        return '<div class="page-hint"><strong>本页只有 ' + count + ' 项</strong><p>确认后点击「下一步」继续；其余参数在前面的步骤中填写。</p></div>';
    return '';
}
function fieldHTML([key, label, type, extra, help]) {
    let value = model[key] ?? (key === 'column_count' ? '2纵列' : key === 'beam_enabled' ? false : '');
    let input = type === 'select' ? `<select id="field-${key}" data-key="${key}">${!extra.includes(String(value)) ? '<option value="">请选择</option>' : ''}${extra.map(v => `<option ${String(v) === String(value) ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>` : type === 'bool' ? `<select id="field-${key}" data-key="${key}">${typeof value !== 'boolean' ? '<option value="">请选择</option>' : ''}<option value="true" ${value === true ? 'selected' : ''}>启用</option><option value="false" ${value !== true ? 'selected' : ''}>关闭</option></select>` : `<input id="field-${key}" data-key="${key}" type="${type === 'text' || type === 'date' ? type : 'number'}" ${type !== 'text' && type !== 'date' ? 'step="any"' : ''} value="${esc(value)}">`;
    return `<div class="field${invalidKeys.has(key) ? ' invalid' : ''}" data-field="${key}"><label for="field-${key}">${esc(label)} ${!['select', 'bool', 'text', 'date'].includes(type) && type ? ' · ' + esc(type) : ''}</label>${input}${(typeof extra === 'string' || help) ? `<small>${esc(help || String(extra))}</small>` : ''}</div>`;
}
// 分组总览：沿用老界面「参数分组并列面板」布局，一屏查看/填写全部参数。
// 复用 #form 元素与其 oninput 事件委托，校验仍走 validateAll（出错自动切回分步定位）。
let overviewMode = false;
function renderOverview() {
    $('#form').classList.add('overview');
    $('#form').innerHTML = fields.map((group, i) => {
        const visible = visibleFields(group);
        return `<section class="overview-group"><div class="overview-group-head"><span class="overview-group-no">${String(i + 1).padStart(2, '0')}</span><div><h3>${esc(group.title)}</h3><p>${esc(group.desc)}</p></div></div><div class="overview-fields">${visible.map(fieldHTML).join('')}</div></section>`;
    }).join('');
    $('#step-label').textContent = '分组总览';
    $('#step-title').textContent = '全部参数';
    $('#step-desc').textContent = '按分组一屏查看与填写，适合熟悉老界面的用户逐组核对。';
    $('#guide-title').textContent = '总览填写';
    $('#guide-text').textContent = '所有参数集中在一屏。点击「开始计算」时会逐组校验，如有遗漏将自动定位到对应分组。';
    $('#guide-req-title').textContent = '填写提示';
    $('#guide-list').innerHTML = '<li>数值项请按车辆与货物资料逐项填写。</li><li>enable 开关关闭时，其下属参数无需填写。</li>';
    $('#guide-next').textContent = '可随时切回分步模式，获得逐步填写指引。';
    $('#progress').style.width = '100%';
    $('#counter').textContent = `共 ${fields.length} 组`;
    $('#nav').innerHTML = fields.map((x, i) => `<button type="button" data-page="${i}"><span>${String(i + 1).padStart(2, '0')}</span>${x.title}</button>`).join('');
    $('.form-footer').hidden = true;
    $('#page-error').hidden = true;
}
function render() {
    if (overviewMode) {
        $('#current-project').textContent = model.case_name || '未命名项目';
        renderOverview();
        return;
    }
    let group = fields[page];
    $('#form').classList.remove('overview');
    $('.form-footer').hidden = false;
    const origins = {
        example: ['参考案例', '案例仅供学习，实际计算前请替换全部参数。'],
        imported: ['项目模型', '请核对本次运输方案的参数。'],
        new: ['新建模型', '请按货物、车辆和道路资料填写。']
    };
    const origin = origins[modelOrigin] || origins.imported;
    $('#current-project').textContent = model.case_name || '未命名项目';
    $('#model-origin').textContent = origin[0];
    $('#model-origin-desc').textContent = origin[1];
    $('.notice').classList.toggle('imported', modelOrigin === 'imported');
    $('#progress').style.width = ((page + 1) / fields.length * 100) + '%';
    $('#nav').innerHTML = fields.map((x, i) => `<button type="button" class="${i === page ? 'active' : ''}" data-page="${i}"><span>${String(i + 1).padStart(2, '0')}</span>${x.title}</button>`).join('');
    $('#step-label').textContent = '步骤 ' + String(page + 1).padStart(2, '0');
    $('#step-title').textContent = group.title;
    $('#step-desc').textContent = group.desc;
    $('#guide-title').textContent = guidance[page][0];
    $('#guide-text').textContent = guidance[page][1];
    const visible = visibleFields(group), required = visible.filter(isRequired), optional = visible.filter(f => !isRequired(f));
    $('#guide-req-title').textContent = '本页必填 ' + required.length + ' 项（含单位）';
    updateGuide();
    $('#example-bar').hidden = modelOrigin === 'new';
    $('.aside-help').style.display = modelOrigin === 'new' ? 'none' : '';
    $('#guide-next').textContent = page < fields.length - 1 ? '下一步：' + fields[page + 1].title + '。' : '确认参数后开始计算。';
    $('#counter').textContent = `${page + 1} / ${fields.length}`;
    $('#form').innerHTML = visible.map(fieldHTML).join('');
    $('#form').insertAdjacentHTML('beforeend', pageHint(group, visible.length));
    $('#prev').disabled = page === 0;
    $('#next').textContent = page === fields.length - 1 ? '开始计算 →' : '下一步 →';
}
$('#toggle-view').onclick = () => { overviewMode = !overviewMode; invalidKeys = new Set(); $('#page-error').hidden = true; $('#toggle-view').textContent = overviewMode ? '分步视图' : '分组总览'; render(); };
$('#nav').onclick = e => { let b = e.target.closest('[data-page]'); if (!b)
    return; const target = +b.dataset.page; overviewMode = false; $('#toggle-view').textContent = '分组总览'; if (target > page) {
    for (let i = page; i < target; i++) {
        page = i;
        if (!validatePage())
            return;
    }
} invalidKeys = new Set(); $('#page-error').hidden = true; page = target; render(); };
$('#form').oninput = e => { let key = e.target.dataset.key; if (!key)
    return; model[key] = ['manual', 'acc_on', 'beam_enabled'].includes(key) ? e.target.value === 'true' : e.target.value; invalidate(); if (invalidKeys.has(key)) {
    const field = visibleFields(fields[page]).find(f => f[0] === key);
    if (field && !fieldProblem(field)) {
        invalidKeys.delete(key);
        const wrap = e.target.closest('.field');
        if (wrap)
            wrap.classList.remove('invalid');
    }
    showPageError(visibleFields(fields[page]).filter(f => invalidKeys.has(f[0])));
} if (key === 'case_name')
    $('#current-project').textContent = e.target.value || '未命名项目'; if (key === 'manual' || key === 'beam_enabled')
    render();
else {
    updateGuide();
    if (invalidKeys.size)
        showPageError(visibleFields(fields[page]).filter(f => invalidKeys.has(f[0])));
} };
$('#prev').onclick = () => { invalidKeys = new Set(); $('#page-error').hidden = true; if (page > 0) {
    page--;
    render();
} };
$('#next').onclick = () => { if (!validatePage())
    return; if (page < fields.length - 1) {
    page++;
    render();
}
else {
    run();
} };
function safeName(value) { return String(value || '运输模型').replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').replace(/[. ]+$/g, '') || '运输模型'; }
function download(name, data) { let a = document.createElement('a'); let url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 600000); }
$('#save').onclick = () => download(safeName(model.case_name) + '.stab_model', { ...model, format: MODEL_FORMAT, schema_version: MODEL_VERSION, saved_at: new Date().toISOString() });
function newModel() {
    if (changed && !confirm('新建模型将清空当前填写内容。请先保存需要保留的修改。继续新建吗？'))
        return;
    model = normalizeModel(blankModel());
    modelOrigin = 'new';
    page = 0;
    $('#back-input').click();
    invalidate();
    changed = false;
    $('#status').textContent = '待填写';
    $('#status').className = 'status';
    $('#result').innerHTML = '<div class="empty-icon">＋</div><h3>新建模型</h3><p>从「工程信息」开始逐项填写；填完最后一页后点击「开始计算」。空白的数值项无法计算。</p>';
    render();
    const first = $('#field-case_name');
    if (first)
        first.focus();
}
$('#new-model').onclick = newModel;
$('#file').onchange = async (e) => { if (!e.target.files?.length)
    return; try {
    let parsed = JSON.parse(await e.target.files[0].text());
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object')
        throw Error('模型格式无效');
    if (parsed.format && parsed.format !== MODEL_FORMAT)
        throw Error('这不是本软件的模型文件');
    const version = Number(parsed.schema_version || 1);
    if (!Number.isFinite(version) || version < 1)
        throw Error('模型版本信息无效');
    if (version > MODEL_VERSION)
        throw Error('模型由更新版本的软件保存，请升级软件后再打开');
    if (changed && !confirm('打开模型将替换当前填写内容。请先保存需要保留的修改。继续打开吗？'))
        return;
    model = normalizeModel(parsed);
    modelOrigin = 'imported';
    page = 0;
    $('#back-input').click();
    invalidate();
    changed = false;
    render();
}
catch (err) {
    alert('打开失败：' + err.message);
}
finally {
    e.target.value = '';
} };
function loadExample(pick) { if (examples.length) {
    const index = Number(pick ?? (Number($('#example-choice').value) || 0));
    if (changed && !confirm('载入案例将替换当前填写内容。请先保存需要保留的修改。继续载入吗？'))
        return;
    model = normalizeModel(structuredClone(examples[index]?.model || examples[0].model));
    modelOrigin = 'example';
    page = 0;
    $('#back-input').click();
    invalidate();
    changed = false;
    render();
} }
$('#load-example').onclick = () => loadExample();
$('#apply-example').onclick = () => loadExample();
async function run() {
    if (validateAll() >= 0) {
        $('#status').textContent = '请填写必填项';
        $('#status').className = 'status error';
        $('#back-input').click();
        return;
    }
    let button = $('#calculate'), current = ++revision, snapshot = structuredClone(model);
    clearDrawings();
    button.disabled = true;
    $('#input-error').hidden = true;
    button.textContent = '计算中…';
    $('#status').textContent = '计算中';
    try {
        let res = await fetch('/api/calculate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot) });
        let data = await res.json();
        if (current !== revision)
            return;
        if (!res.ok)
            throw Error(friendlyError(data.error || '计算失败'));
        result = data;
        resultModel = snapshot;
        showResult();
        renderProcess(data.steps);
        startDrawing(snapshot, current);
        renderEngineering(snapshot, current, data.results.structural);
        $('#input-page').hidden = true;
        $('#results-page').hidden = false;
        document.body.classList.add('results-mode');
        window.scrollTo(0, 0);
    }
    catch (err) {
        if (current !== revision)
            return;
        $('#status').textContent = '请检查输入';
        $('#status').className = 'status error';
        const message = String(err.message);
        let index = fields.findIndex(g => g.fields.some(f => message.includes(f[1])));
        if (index < 0 && /纵列/.test(message))
            index = 2;
        if (index < 0 && /编点|合力位置|轴数/.test(message))
            index = 3;
        if (index < 0 && /货物支点|货物重心|受力计算|液压回路支承/.test(message))
            index = 4;
        if (index < 0 && /风力|地面粗糙度/.test(message))
            index = 6;
        if (index < 0 && /口径/.test(message))
            index = 7;
        if (index >= 0) {
            page = index;
            render();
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
function showResult() { let r = result.results; const state = r.level === '不足' ? 'fail' : (r.lateral_ok === false ? 'warn' : 'ok'); const verdict = state === 'ok' ? '稳定性评价已完成' : state === 'warn' ? '需复核横坡' : '稳定性不足'; let metric = (label, key, unit) => `<div class="metric">${label}<strong>${typeof r[key] === 'number' ? r[key].toFixed(2) : '—'} ${unit}</strong></div>`; $('#status').textContent = '计算完成'; $('#status').className = 'status done'; $('#result').innerHTML = `<span class="result-verdict ${state}">${verdict}</span><div class="result-level ${state}"><small>稳定性评价</small><br><strong>${esc(r.level === '不足' ? '稳定性不足' : (r.level || '—') + ' 级')}</strong><p>${esc(r.level_desc || '')}</p></div>${r.lateral_ok === false ? '<div class="warnings"><strong>当前道路横坡未满足计算条件，请检查运输条件并复核方案。</strong></div>' : ''}<div class="metrics">${metric('允许横坡', 'ak_deg', '°')}${metric('允许横倾角', 'psik_deg', '°')}${metric('组合重心高度', 'H_mm', 'mm')}${metric('几何稳定角', 'phi_deg', '°')}${metric('塌点临界重心高度', 'Hp_mm', 'mm')}${metric('塌点后倾斜角', 'theta_deg', '°')}</div><div class="collapse-result ${r.collapse_ok === true ? 'ok' : 'warn'}"><strong>塌点校核：${r.collapse_ok === true ? '满足' : r.collapse_ok === false ? '不满足' : '无法判定'}</strong><span>按原书三点支承、C 点失去支承的工况计算。</span></div>${result.warnings.length ? `<div class="warnings"><strong>计算提示</strong><ul>${result.warnings.map(w => `<li>${esc(friendlyError(w).replace(/β1/g, '轮胎变形角').replace(/β2/g, '储能器倾斜角'))}</li>`).join('')}</ul></div>` : ''}${beamSummary(r.structural)}<div class="result-advice">${(r.level_advice || []).length ? `<strong>控制建议</strong><ul>${r.level_advice.map(a => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}<p>图纸与完整计算过程显示在下方。</p></div><div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="support">导出编点图 ↓</button><button class="text-button" data-export="support_dxf">导出 CAD 图纸 ↓</button><button class="text-button" data-export="geometry">导出几何校核图 ↓</button><button class="text-button" data-export="forces">导出受力图 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`; $('#export-result').onclick = () => download(safeName(resultModel.case_name) + '-计算结果.json', result); document.querySelectorAll('[data-export]').forEach(b => b.onclick = () => exportFile(b)); }
function beamSummary(b) {
    if (!b)
        return '<div class="result-advice"><strong>挂车受力与变形</strong><p>本次未启用计算。可在参数页开启，并填写货物支点及车架刚度。</p></div>';
    const check = (v) => v === null ? '<span class="check na">未校核</span>' : v ? '<span class="check ok">✓ 满足</span>' : '<span class="check bad">✗ 不满足</span>';
    const plot = (key, title, unit) => { const values = b.curve.map((p) => p[key]); const scale = Math.max(...values.map((v) => Math.abs(v)), 1e-9); const points = b.curve.map((p) => `${(30 + 540 * p.x / b.length_m).toFixed(1)},${(70 - 48 * p[key] / scale).toFixed(1)}`).join(' '); return `<div><strong>${title}</strong><svg viewBox="0 0 600 140" role="img" aria-label="${title}" style="width:100%;height:auto"><line x1="30" y1="70" x2="570" y2="70" stroke="#9aaec6"/><polyline points="${points}" fill="none" stroke="#2463b5" stroke-width="2"/><text x="30" y="130" fill="#53657a" font-size="12">前端 0 m</text><text x="470" y="130" fill="#53657a" font-size="12">后端 ${b.length_m.toFixed(2)} m</text><text x="30" y="15" fill="#53657a" font-size="12">纵轴范围 ±${scale.toFixed(2)} ${unit}</text></svg></div>`; };
    return `<div class="result-advice"><strong>挂车受力与变形</strong><p>货物静载、整车纵梁合计；相对端点连线的变形。自重、动载及局部强度需另行校核。</p><div class="metrics"><div class="metric">最大正弯矩<strong>${b.positive_moment_kNm.toFixed(2)} kN·m</strong>${check(b.checks.positive)}</div><div class="metric">最小负弯矩<strong>${b.negative_moment_kNm.toFixed(2)} kN·m</strong>${check(b.checks.negative)}</div><div class="metric">最大绝对剪力<strong>${b.shear_kN.toFixed(2)} kN</strong>${check(b.checks.shear)}</div><div class="metric">最大相对变形<strong>${b.deflection_mm.toFixed(2)} mm</strong>${check(b.checks.deflection)} · 距前端 ${b.deflection_position_m.toFixed(2)} m</div></div><div class="beam-plots">${plot('moment', '纵向弯矩图', 'kN·m')}${plot('deflection', '纵向相对变形图', 'mm')}</div></div>`;
}
async function exportFile(button) { let kind = button.dataset.export, snapshot = structuredClone(resultModel), current = revision; button.disabled = true; $('#export-message').textContent = '正在生成文件，请稍候…'; try {
    let res = await fetch('/api/export/' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot) });
    if (!res.ok) {
        let data = await res.json();
        throw Error(String(data.error || '导出失败').includes('导出需要安装') ? '缺少报告导出组件，请参阅使用说明安装。' : friendlyError(data.error || '导出失败'));
    }
    let blob = await res.blob();
    if (current !== revision)
        return;
    let url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = url;
    a.download = safeName(snapshot.case_name) + ({ 'support': '-编点图.png', 'support_dxf': '-编点图.dxf', 'geometry': '-几何校核图.png', 'forces': '-受力图.png', 'loading': '-装载图.png', 'beam_forces': '-纵梁受力简图.png', 'moment': '-弯矩图.png', 'shear': '-切向力图.png', 'report': '-计算报告.docx' }[kind]);
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 600000);
    $('#export-message').textContent = '';
}
catch (e) {
    if (current === revision)
        $('#export-message').textContent = '导出失败：' + e.message;
}
finally {
    button.disabled = false;
} }
const engineeringKinds = [['loading', '装载图'], ['beam_forces', '受力简图'], ['moment', '弯矩图'], ['shear', '切向力图']];
let engineeringUrls = [];
function clearEngineering() { engineeringUrls.forEach(url => URL.revokeObjectURL(url)); engineeringUrls = []; $('#engineering-content').innerHTML = ''; }
function renderEngineering(snapshot, current, structural) {
    clearEngineering();
    const content = $('#engineering-content');
    if (!structural) {
        content.innerHTML = '<div class="engineering-empty"><strong>尚未计算车架受力</strong><p>返回参数页，在“挂车受力与变形”中启用计算并填写货物支点和车架刚度，即可查看装载图、受力简图、弯矩图和切向力图。</p></div>';
        return;
    }
    content.innerHTML = '<div class="engineering-grid">' + engineeringKinds.map(([kind, title]) => `<article class="engineering-item"><div class="engineering-title"><strong>${title}</strong><button class="text-button" data-beam-export="${kind}">导出 PNG ↓</button></div><div class="engineering-picture"><img alt="${title}" data-beam-image="${kind}" hidden><span data-beam-message="${kind}">正在生成…</span></div></article>`).join('') + '</div><p class="engineering-note">货物静载、整车纵梁合计；装载轮廓为示意。正负号按计算模型约定。</p>';
    content.querySelectorAll('[data-beam-export]').forEach((button) => button.onclick = () => { button.dataset.export = button.dataset.beamExport; exportFile(button); });
    engineeringKinds.forEach(async ([kind]) => { try {
        const response = await fetch('/api/export/' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot) });
        if (!response.ok) {
            const d = await response.json();
            throw Error(d.error || '生成失败');
        }
        const blob = await response.blob();
        if (current !== revision)
            return;
        const url = URL.createObjectURL(blob);
        engineeringUrls.push(url);
        const img = content.querySelector(`[data-beam-image="${kind}"]`);
        img.src = url;
        img.hidden = false;
        content.querySelector(`[data-beam-message="${kind}"]`).hidden = true;
    }
    catch (e) {
        if (current === revision)
            content.querySelector(`[data-beam-message="${kind}"]`).textContent = '生成失败：' + e.message;
    } });
}
let drawingKind = 'support', drawingUrls = {}, drawingToken = 0;
const DRAWING_CAPTION = {
    support: '预览由本次 DXF 图纸渲染；车体外框为示意，不代表实际外形尺寸。',
    geometry: '几何校核图：重心投影 M、稳定线 ME 与支承三角形，用于理解几何稳定角 φ。',
    forces: '受力示意图用于理解计算条件，请结合完整计算书复核。'
};
let drawingScale = 1, drawingX = 0, drawingY = 0, dragging = false, dragStartX = 0, dragStartY = 0;
function clearDrawings() {
    clearEngineering();
    drawingToken++;
    Object.values(drawingUrls).forEach(url => URL.revokeObjectURL(url));
    drawingUrls = {};
    $('#drawing-image').removeAttribute('src');
    $('#drawing-card').hidden = true;
    $('#process-card').hidden = true;
}
function renderProcess(steps) {
    const groups = {};
    for (const step of steps) {
        const name = step.block || '其他';
        (groups[name] || (groups[name] = [])).push(step);
    }
    $('#process-content').innerHTML = Object.entries(groups).map(([name, items], i) => `<details class="process-group" ${i === 0 ? 'open' : ''}><summary>${esc(name)} <span>（${items.length} 项）</span></summary><div class="process-list">${items.map(s => `<div class="process-step"><strong>${esc(plainTitle(s.title))}</strong>${s.formula ? `<div class="process-row"><span>计算公式</span><span>${esc(s.formula)}</span></div>` : ''}${s.substituted ? `<div class="process-row"><span>数值代入</span><span>${esc(s.substituted)}</span></div>` : ''}${s.value !== null ? `<div class="process-row value"><span>计算结果</span><span>${esc(s.value)} ${esc(s.unit)}</span></div>` : ''}${s.note ? `<div class="process-row"><span>说明</span><span>${esc(s.note)}</span></div>` : ''}</div>`).join('')}</div></details>`).join('');
    $('#process-card').hidden = false;
}
function resetView() { drawingScale = 1; drawingX = 0; drawingY = 0; applyView(); }
function applyView() { $('#drawing-image').style.transform = `translate(${drawingX}px,${drawingY}px) scale(${drawingScale})`; }
function setZoom(factor) { drawingScale = Math.max(.5, Math.min(5, drawingScale * factor)); applyView(); }
async function showDrawing(kind, snapshot, token) {
    drawingKind = kind;
    resetView();
    document.querySelectorAll('[data-drawing]').forEach(b => b.classList.toggle('active', b.dataset.drawing === kind));
    $('#drawing-export').hidden = kind !== 'support';
    $('#drawing-caption').textContent = DRAWING_CAPTION[kind];
    $('#drawing-image').removeAttribute('src');
    if (drawingUrls[kind]) {
        $('#drawing-image').src = drawingUrls[kind];
        $('#drawing-message').textContent = '';
        return;
    }
    $('#drawing-message').textContent = '正在生成图纸…';
    try {
        const response = await fetch('/api/export/' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot) });
        if (!response.ok) {
            const data = await response.json();
            throw Error(String(data.error || '生成失败').includes('导出需要安装') ? '缺少绘图组件，请参阅使用说明。' : friendlyError(data.error || '生成失败'));
        }
        const blob = await response.blob();
        if (token !== drawingToken)
            return;
        const url = URL.createObjectURL(blob);
        drawingUrls[kind] = url;
        if (drawingKind === kind) {
            $('#drawing-image').src = url;
            $('#drawing-message').textContent = '';
        }
    }
    catch (error) {
        if (token === drawingToken && drawingKind === kind)
            $('#drawing-message').textContent = '图纸生成失败：' + error.message;
    }
}
function startDrawing(snapshot, current) {
    if (current !== revision)
        return;
    $('#drawing-card').hidden = false;
    drawingToken++;
    showDrawing('support', snapshot, drawingToken);
}
document.querySelectorAll('[data-drawing]').forEach(b => b.onclick = () => { if (resultModel)
    showDrawing(b.dataset.drawing, resultModel, drawingToken); });
$('#zoom-in').onclick = () => setZoom(1.25);
$('#zoom-out').onclick = () => setZoom(.8);
$('#zoom-reset').onclick = resetView;
$('#drawing-png').onclick = () => { const b = $('#drawing-png'); b.dataset.export = drawingKind; exportFile(b); };
$('#drawing-export').dataset.export = 'support_dxf';
$('#drawing-export').onclick = () => exportFile($('#drawing-export'));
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
$('#back-input').onclick = () => { $('#results-page').hidden = true; $('#input-page').hidden = false; document.body.classList.remove('results-mode'); window.scrollTo(0, 0); };
$('#calculate').onclick = run;
// ---- 设置：两级菜单（参考依据 / 示例演示）----
const basisDocs = (window.STABILITY_DOCS || []);
const DEMO_NOTES = {
    '例3-1': '12 轴平板挂车、180 t 货物，两点在前一点在后；按静态几何稳定角校核（Ⅰ2 一般横坡校正）。',
    '例3-3初算': '200 t 货物、重心偏前 300 mm、一点在前并开启储能器；力学分析法的完整校核。',
    '例3-3措施后': '同一货物改为两点在前、关闭储能器后的复核结果，可与初算对比编点与储能器的影响。'
};
function demoNote(name) {
    for (const key in DEMO_NOTES)
        if (name.includes(key))
            return DEMO_NOTES[key];
    return '教材算例，载入后可查看参数与计算过程。';
}
function demoHTML() {
    if (!examples.length)
        return '<p>示例尚未加载完成，请稍后再试。</p>';
    return '<div class="demo-list">' + examples.map((ex, i) => `<article class="demo-item"><div><strong>${esc(ex.name)}</strong><p>${esc(demoNote(ex.name))}</p></div><button class="button primary" type="button" data-demo="${i}">载入</button></article>`).join('') + '</div>';
}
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
function openModal(view) {
    const demo = view === 'demo';
    $('#modal-kicker').textContent = demo ? '设置 · 示例演示' : '使用帮助 · 文档';
    $('#modal-title').textContent = demo ? '内置算例' : '使用手册与参考资料';
    $('#modal-sub').textContent = demo ? '载入后可查看完整计算过程；示例数值仅用于学习。' : '按主题选择文档，可使用目录和搜索定位内容。';
    $('#basis-tabs').hidden = demo;
    $('#doc-tools').hidden = demo;
    $('#doc-toc').hidden = demo;
    $('#doc-layout').classList.toggle('demo-layout', demo);
    lastModalFocus = document.activeElement;
    $('#modal-foot').textContent = demo
        ? '示例参数不代表任何实际车辆或货物，禁止直接用于运输方案。'
        : '实际计算请使用经确认的货物、车辆和路线资料。';
    if (demo)
        $('#basis-body').innerHTML = demoHTML();
    else
        renderBasis();
    $('#basis-modal').hidden = false;
    $('#basis-modal button[data-modal-close]').focus();
}
function closeBasis() { if ($('#basis-modal').hidden)
    return; $('#basis-modal').hidden = true; lastModalFocus?.focus(); }
$('#open-manual').onclick = () => { basisIndex = 0; openModal('basis'); };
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
    openModal(item.dataset.menu);
});
$('#basis-modal').addEventListener('click', e => {
    const target = e.target;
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
    const demo = target.closest('[data-demo]');
    if (demo) {
        closeBasis();
        loadExample(Number(demo.dataset.demo) || 0);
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
fetch('/api/examples').then(r => r.json()).then(data => { examples = data; $('#example-choice').innerHTML = data.map((x, i) => `<option value="${i}">${esc(x.name)}</option>`).join(''); if (data.length) {
    model = normalizeModel(structuredClone(data[0].model));
    render();
} }).catch(() => { $('#status').textContent = '无法加载参考案例'; });
render();

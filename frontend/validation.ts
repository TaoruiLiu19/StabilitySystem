const OPTIONAL_KEYS = new Set(['case_section','case_author',...caseDocumentKeys,'beam_extra_supports','beam_camber_mm','beam_reinforcements','beam_positive_limit','beam_negative_limit','beam_shear_limit','beam_deflection_limit','collapse_gap_mm','collapse_stop_limit_kN','collapse_stop_stiffness_kN_mm','collapse_stop_properties','route_adhesion','route_sections','circuit_suspension_limits_kN','tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve','hydraulic_interconnects','twin_load_share_left','twin_traction_force_kN']);
function visibleFields(group: Group): Field[] {
  const explicit=explicitLayout();
  return group.fields.filter(([key])=>{
   if(accumulatorKeys.has(key)&&editor.model.acc_on!==true)return false;
   if(calibrationKeys.has(key)&&key==='accumulator_pv_curve'&&editor.model.acc_on!==true)return false;
   if(trailerOutlineKeys.has(key))return editor.model.trailer_outline_enabled===true;
   if(twinFieldKeys.has(key)&&key!=='hydraulic_interconnects')return editor.model.twin_trailer_enabled===true;
   if(key==='hydraulic_interconnects')return explicit&&(fourCircuits()||sixCircuits());
   if(key==='column_gaps_m'&&editor.model.twin_trailer_enabled===true)return false;
   if(key==='explicit_layout')return columnCount()===2&&!fourCircuits()&&!sixCircuits();
   if(key==='route_sections')return explicit&&editor.model.route_loads_enabled===true;
   if(routeKeys.has(key))return routeFieldVisible(key);
   if(explicitOnly.has(key))return explicit;
   if(key==='circuit_springs')return explicit&&(fourCircuits()||sixCircuits());
   if(key==='collapse_enabled')return explicit&&!sixCircuits();
   if(key==='collapse_stop_stiffness_kN_mm')return explicit&&fourCircuits()&&editor.model.collapse_enabled===true;
   if(mechanicalStopFields.has(key))return explicit&&editor.model.collapse_enabled===true;
   if(explicit && (conventionalOnly.has(key)||key.startsWith('mp_')) && !explicitGradingKeys.has(key))return false;
   return (!key.startsWith('mp_')||editor.model.manual===true)&&(!key.startsWith('beam_')||key==='beam_enabled'||editor.model.beam_enabled===true);
  });
}
function isRequired(field: Field): boolean {
 const key=field[0];
 if(key==='k1')return false;
 if(OPTIONAL_KEYS.has(key)||(!explicitLayout()&&(key==='n2'||key==='yg_mm')))return false;
 if((key==='Kp_mm_per_kN'&&String(editor.model.tyre_curve??'').trim())||
    ((key==='hyd_c'||key==='hyd_lambda')&&String(editor.model.hydraulic_pressure_curve??'').trim())||
    (key==='p0_MPa'&&String(editor.model.accumulator_pv_curve??'').trim()))return false;
 if(explicitLayout()&&['eps_pct','k1','k2','kc','beta1_mode','eval_boundary','q_tyre','Kp_mm_per_kN','tyre_rated_kN','cargo_L','cargo_W','cargo_H','shape'].includes(key))return false;
 return true;
}
const signedKeys = new Set(['tan_gamma_pct','tan_alpha_pct','xg_mm','yg_mm','beam_cargo_xg_mm','beam_camber_mm','route_brake_mps2','twin_deck_height_mm','twin_traction_force_kN',...['xA','yA','xB','yB','xC','yC'].map(x=>'mp_'+x)]);
const zeroKeys = new Set(['H0_m','hyd_c','s_tyre_m','eps_pct','beam_front_m','collapse_gap_mm','route_wind_height_m',
 'trailer_front_overhang_m','trailer_rear_overhang_m','twin_coupling_vertical_kN_mm','twin_coupling_roll_kNm_per_deg']);
const integerKeys = new Set(['n','n1','n2','q_tyre','i_acc']);
function enteredNumber(key:string):number{
 const value=editor.model[key];
 return String(value??'').trim()===''?NaN:Number(value);
}
function compositeNumber(text:string):number {
 return Number(importedDecimal(text));
}
function columnGaps(value: unknown): number[] {
 return trimDecimal(String(value??'')).split(/[,，\p{White_Space}]+/u).map(compositeNumber);
}
function fieldProblem(field: Field): string {
 const [key,,type]=field, value=fieldValue(key);
 if(type==='stop-properties')return stopPropertiesProblem(value);
 if(type==='circuit-ratings'){
   if(value!==undefined&&value!==null&&(typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(group=>!['A','B','C','D','E','F'].includes(group))))
    return '回路须对应 A 至 '+usableCircuits().slice(-1)+'，可恢复默认额定值';
   for(const group of usableCircuits()){
    const input=value?.[group];
    if(input===undefined||input===null||String(input).trim()==='')continue;
    if(!['string','number'].includes(typeof input)||!Number.isFinite(Number(input))||Number(input)<=0)
     return `${group} 回路须填写大于零的有效数值`;
   }
   return '';
 }
 if(caseDocumentKeys.has(key)&&value!==undefined&&value!==null){
   if(typeof value!=='string'||/[\x00-\x1f\ud800-\udfff\ufffe\uffff]/u.test(value))return '请填写一行文字';
   if([...value.trim()].length>caseDocumentLength)return `最多 ${caseDocumentLength} 个字`;
 }
 if(type==='route-section-list')return routeSectionProblem()?.message??'';
 if(type==='beam-zones')return beamZoneProblem()?.message??'';
 if(key==='column_gaps_m'){
   if(editor.model.twin_trailer_enabled===true)return '';
   const gaps=columnGaps(value);
   return gaps.length===columnCount()-1 && gaps.every(gap=>Number.isFinite(gap)&&gap>0) && gaps.reduce((sum,gap)=>sum+gap,0)<=200?'':'请填写每对相邻纵列的间距';
 }
 if(editor.model.twin_trailer_enabled===true && ['twin_left_track_m','twin_right_track_m','twin_clear_gap_m'].includes(key)){
   const number=Number(value);
   return String(value??'').trim()!==''&&Number.isFinite(number)&&number>0?'':'请填写大于零的纵列距或净距';
 }
 if(key==='twin_load_share_left'&&String(value??'').trim()!==''){
   const number=Number(value);
   if(!Number.isFinite(number)||number<=0||number>=1)return '左车荷载分配比例须在 0 与 1 之间';
 }
 if(type==='grid'){
   const size=layoutSize(), first=firstUnassignedSuspension();
   if(!size)return '请先填写轴线数和纵列数';
   if(first)return `第 ${first.axle+1} 轴线第 ${first.column+1} 纵列待编点`;
   if(!Array.isArray(value)||value.length!==size.axles||value.some(row=>typeof row!=='string'||row.length!==size.columns))return '悬架布置与轴线、纵列数不一致';
   const empty=[...usableCircuits()].filter(group=>!value.some(row=>row.includes(group)));
   return empty.length?`${empty.join('、')} 回路未分配悬架`:'';
 }
 if(type==='springs'){
   for(const group of usableCircuits()){
    const spring=value?.[group];
    const k=Number(spring?.stiffness_kN_mm ?? '');
    if(!Number.isFinite(k)||k<=0)return `${group} 回路须填写大于零的整组刚度`;
    if(!Number.isFinite(Number(spring?.rest_offset_mm??'')))return `${group} 回路高度差须为有效数字`;
   }
   return '';
 }
 if(type==='stop-grid'){
   const rows=Array.isArray(value)?value:[];
   const size=layoutSize();
   if(!size)return '请先填写有效的轴线数和纵列数';
   const {axles:n,columns}=size;
   if(rows.length&&(rows.length!==n||rows.some(row=>!Array.isArray(row)||row.length!==columns)))return '限位表与悬架布置不一致';
   const inherited=String(editor.model.collapse_gap_mm??'').trim()!=='';
   let hasStop=false;
   for(let i=0;i<n;i++)for(let j=0;j<columns;j++){
    if(!usableCircuits().includes(editor.model.suspension_grid?.[i]?.[j]||'—'))continue;
    const cell=String(rows[i]?.[j]??'').trim();
    if(cell==='-')continue;
    if(cell!==''&&(!Number.isFinite(Number(cell))||Number(cell)<0))return `第 ${i+1} 轴线第 ${j+1} 纵列填写非负数或「-」`;
    if(cell!==''||inherited)hasStop=true;
   }
   return hasStop?'':'至少填写一处限位下沉量';
 }
 if(key==='beam_extra_supports' && String(value??'').trim()){
   const entries=String(value).trim().split(/[,，;；\n]/); const seen=new Set<number>();
   if(entries.length>6)return '最多填写 6 个中间托架';
   for(const entry of entries){
     const parts=entry.split(/[:：]/).map(compositeNumber); const x=parts[0];
     if(parts.length>2||!parts.every(Number.isFinite)||x<=Number(editor.model.beam_front_m)||x>=Number(editor.model.beam_rear_m)||seen.has(x))return '请检查托架格式、位置和重复项';
     seen.add(x);
   }
 }
 if(type==='bool') return typeof value==='boolean'?'':'请选择';
 if(key==='shape'&&explicitLayout()&&(value==null||value===''))return '';
 if(type==='select'){return (field[3] as string[]).includes(String(value))?'':'请选择'}
 if(type==='text'||type==='date') return String(value??'').trim()||!isRequired(field)?'':'请填写';
 if(value===undefined||value===null||String(value).trim()==='') return isRequired(field)?'请填写':'';
 const number=Number(value);
 if(typeof value==='boolean'||!Number.isFinite(number)) return '请输入有效数字';
 if((key==='k1'||key==='k2')&&number<1)return '安全系数不得小于 1';
 if(key==='mp_xC'&&enteredNumber('mp_xA')!==number&&editor.model.mode&&Number.isFinite(enteredNumber('mp_xA'))&&
    (enteredNumber('mp_xA')>number)!==(editor.model.mode==='三点·一点在前两点在后'))return '前后方向与编点方式不一致';
 if(integerKeys.has(key)&&!Number.isInteger(number)) return '请输入整数';
 if(!signedKeys.has(key) && (zeroKeys.has(key)?number<0:number<=0)) return zeroKeys.has(key)?'不能小于零':'必须大于零';
 if(trailerOutlineKeys.has(key) && !Number.isFinite(number*1000))return '尺寸超出可绘图范围';
 if(key==='trailer_outline_width_m'){
   const twinTrack=Number(editor.model.twin_left_track_m)+Number(editor.model.twin_clear_gap_m)+Number(editor.model.twin_right_track_m);
   const track=editor.model.twin_trailer_enabled===true&&Number.isFinite(twinTrack)?twinTrack:
     (explicitLayout()?columnGaps(editor.model.column_gaps_m).reduce((sum,gap)=>sum+gap,0):enteredNumber('b_m'));
   if(number<track-1e-9)return '不得小于最外两纵列中心距';
 }
 if(key==='H0_m'){
   const [cargo,trailer,deck,cargoHeight,trailerHeight]=['m1_t','m2_t','d_m','hg_m','H2_m'].map(enteredNumber);
   if(cargo>0&&trailer>0&&(cargo*(deck+cargoHeight)+trailer*trailerHeight)/(cargo+trailer)<=number)
    return '稳定面须低于车货组合重心，请核对各项高度的起算位置';
 }
 if(key==='dmin_m'&&enteredNumber('d_m')-number+enteredNumber('s_tyre_m')<=0)
  return '车板高度减去最低高度再加轮胎下沉量，须大于零';
 if(key==='n' && explicitLayout() && (number<2||number>80))return '须在 2 至 80 条轴线之间';
 if(key==='yg_mm' && !explicitLayout() && Number(importedDecimal(value))!==0) return '当前仅支持 0';
 if(key==='n1'&&!explicitLayout()&&enteredNumber('n')>0&&number>=enteredNumber('n'))return '须小于总轴数，至少为两点组保留 1 轴';
 if(key==='beam_rear_m' && String(editor.model.beam_front_m??'').trim()!=='' && number<=Number(editor.model.beam_front_m))return '必须大于前货物支点位置';
 const frameLength=Number(editor.model.n)*Number(editor.model.a_m);
 if((key==='beam_front_m'||key==='beam_rear_m') && Number.isFinite(frameLength) && frameLength>0 && number>frameLength)return '超出车架计算范围';
 if(key==='beam_cargo_xg_mm' && frameLength>0 && String(editor.model.beam_front_m??'').trim()!=='' && String(editor.model.beam_rear_m??'').trim()!==''){
   const x=frameLength/2-number/1000, front=Number(editor.model.beam_front_m), rear=Number(editor.model.beam_rear_m);
   if(Number.isFinite(front)&&Number.isFinite(rear)&&front<rear&&(x<front||x>rear))return '货物重心应位于两个支点之间';
 }
 return '';
}
function isBlank(field: Field): boolean { return !!fieldProblem(field); }
function unitOf(field: Field): string {
  const type=field[2];
  if(type==='text') return '文字';
  if(type==='date') return '日期';
  if(type==='select'||type==='bool'||type==='grid') return '选择';
  if(type==='stop-grid')return 'mm';
  if(type==='stop-properties')return '表格';
  if(type==='springs')return '刚度';
  if(type==='circuit-ratings')return 'kN';
  if(type==='beam-zones')return '分段';
  if(type==='route-section-list')return '表格';
  return type || '—';
}
function missingOf(group: Group): Field[] { return visibleFields(group).filter(field=>!!fieldProblem(field)); }
function showPageError(fieldsMissing: Field[]): void {
  const box=$('#page-error');
  if(!fieldsMissing.length){ box.hidden=true; return; }
  box.textContent='请检查：'+fieldsMissing.map(field=>field[1]+'（'+fieldProblem(field)+'）').join('、');
  box.hidden=false;
}
function validatePage(): boolean {
  commitAxleCount();
  const missing=missingOf(fields[page]);
  invalidKeys=new Set(missing.map(field=>field[0]));
  render(); showPageError(missing);
  if(missing.length){ focusInvalidField(missing[0][0]); return false }
  return true;
}
function openInputPage(target: number, key?:string){
  if(!availablePages().includes(target))return;
  editor.nextNavigation();
  commitAxleCount();
  overviewMode=false;
  $('#toggle-view').textContent='分组总览';
  page=target;
  const missing=key?missingOf(fields[page]):[];
  invalidKeys=new Set(missing.map(field=>field[0]));
  $('#page-error').hidden=true;
  render();
  if(key){showPageError(missing);focusInvalidField(key)}
  scheduleRecovery();
}
/* Preflight also uses the solver's existing input validators; it never blocks navigation. */
function collectInputIssues():InputIssue[]{
 return availablePages().flatMap(index=>missingOf(fields[index]).map(field=>({
  page:index,key:field[0],label:field[1],message:fieldProblem(field)})));
}
function paintInputIssues(issues:InputIssue[], expand=false){
 const panel=$('#input-checklist') as HTMLDetailsElement;
 panel.hidden=issues.length===0;
 if(!issues.length)return;
 $('#input-checklist-summary').textContent='计算前检查 · '+issues.length+' 项待处理';
 $('#input-checklist-list').innerHTML=availablePages().map(index=>{
  const rows=issues.filter(issue=>issue.page===index);
  return rows.length?`<div><strong>${esc(fields[index].title)}</strong><ul>${rows.map(issue=>
   `<li><button type="button" class="text-button" data-issue-page="${index}" data-issue-key="${esc(issue.key)}">${esc(issue.label)} · ${esc(issue.message)}</button></li>`).join('')}</ul></div>`:'';
 }).join('');
 if(expand){panel.open=true;$('#input-checklist-summary').focus()}
}
async function semanticInputIssues(snapshot:Model):Promise<InputIssue[]>{
 const checks: {path:string;page:number;key:string;label:string}[]=[];
 if(!standardInput(snapshot))checks.push({path:'layout-preview',page:3,key:'suspension_grid',label:'支承与编点'});
 else if(snapshot.manual===true)checks.push({path:'manual-layout-check',page:3,key:'mp_xA',label:'手工编点'});
 if(snapshot.beam_enabled===true)checks.push({path:'beam-input-check',page:4,key:'beam_front_m',label:'挂车受力与变形'});
 const responses=await Promise.all(checks.map(async ({path,...issue})=>{
  try{
   const response=await WorkbenchApi.post('/api/'+path, snapshot);
   const data=await response.json();
   if(response.ok)return null;
   const message=friendlyError(data.error||'输入检查未通过');
   if(issue.key==='suspension_grid'){
    if(/限位/.test(message))issue.key='collapse_stop_grid';
    else if(/刚度/.test(message))issue.key='circuit_springs';
   }
   if(issue.page===4&&/手工合力|手工编点|净扭矩/.test(message))return {...issue,page:3,key:'mp_xA',message};
   return {...issue,message};
  }catch{return {...issue,message:'无法连接计算服务，请重试'};}
 }));
 return responses.filter((item):item is InputIssue=>item!==null);
}
function focusInvalidField(key: string){
 if(key==='suspension_grid'){
   const cell=firstUnassignedSuspension();
   if(cell){
     const input=$(`[data-station="${cell.axle}"][data-column="${cell.column}"]`);
     if(input){
  const details=input.closest('details');
  if(details)details.open=true;
  input.focus();input.scrollIntoView({block:'nearest',inline:'nearest'});return}
   }
 }
 if(key==='route_sections'){
   const problem=routeSectionProblem();
   if(problem){
     const field=$(`[data-route-row="${problem.index}"][data-route-key="${problem.key}"]`);
     if(field){field.focus();return}
   }
 }
 if(key==='beam_reinforcements'){
   const problem=beamZoneProblem();
   const field=problem&&$(`[data-beam-zone="${problem.index}"][data-zone-key="${problem.key}"]`);
   if(field){field.focus();return}
 }
 const input=$('#field-'+key);
 if(input){
  const details=input.closest('details');
  if(details)details.open=true;
  input.focus();input.scrollIntoView({block:'nearest',inline:'nearest'})}
}

const fieldNames: Record<string,string> = Object.fromEntries(fields.flatMap(group=>group.fields.map(field=>[field[0],field[1]])));
function plainTitle(title: string): string { return title.replace(/\s+[A-Za-z][A-Za-z0-9_]*(?=\s|（|$)/g, token => /^[ABC]$/.test(token.trim()) ? token : '').replace(/[α-ωΑ-Ω][a-zA-Z0-9]*/g, '').replace(/\s+/g, ' ').trim(); }
function friendlyError(message: string): string {
  const names: Record<string,string> = {...fieldNames, manual_points:'手工编点坐标', wind_level:'风力等级', mode:'编点方式', shape:'货物截面形状', terrain:'地面粗糙度', acc_on:'液压储能器', yg_mm:'重心横向偏移'};
  return professionalText(message).replace(/数值必须有限且符合正数要求/g,'请输入大于零的有效数值').replace(/必须是整数/g,'请输入整数').replace(/请填写有效数字/g,'请填写有效数值').replace(/\b[A-Za-z][A-Za-z0-9_]*\b/g, word => names[word] || ({yg:'重心横向偏移',n1:'一点组轴数',n2:'两点组轴数',yA:'A点横向坐标',xB:'B点纵向坐标',xC:'C点纵向坐标',yB:'B点横向坐标',yC:'C点横向坐标'}[word] || word));
}

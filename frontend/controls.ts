function updateGuide(){
 const visible=visibleFields(fields[page]);
 const pending=visible.filter(f=>!!fieldProblem(f));
 $('#guide-toggle').textContent='填写指引'+(pending.length?' · '+pending.length:'');
 $('#guide-req-title').textContent=pending.length?'待检查 '+pending.length+' 项':'必填项已填写';
 $('#guide-list').innerHTML=visible.map(f=>{const problem=fieldProblem(f), status=problem||(!isRequired(f)&&!String(editor.model[f[0]]??'').trim()?'选填':'已填写');return `<li><button type="button" class="guide-field" data-guide-field="${esc(f[0])}" title="定位到${esc(f[1])}"><span class="nm">${esc(f[1])}</span><em>${esc(unitOf(f))}</em><i class="${problem?'':status==='已填写'?'filled':'opt'}">${esc(status)}</i></button></li>`}).join('');
}
function updateBeamReference(){
 const panel=$('#beam-reference');if(!panel)return;
 const n=Number(editor.model.n), a=Number(editor.model.a_m), raw=editor.model.beam_cargo_xg_mm;
 if(!Number.isFinite(n)||!Number.isFinite(a)||n<=0||a<=0){panel.textContent='请先填写挂车轴数与相邻轴距，再核对支点坐标。';return}
 const length=n*a;
 const origin=`车架计算长度 ${length.toFixed(2)} m；支点位置从前端横梁起算，向后为正。`;
 if(raw===undefined||raw===null||String(raw).trim()===''||!Number.isFinite(Number(raw))){panel.textContent=origin+' 货物重心偏移以轴线中点为零，向前为正。';return}
 const x=length/2-Number(raw)/1000;
 panel.textContent=origin+` 按当前货物重心偏移换算，重心距前端横梁 ${x.toFixed(2)} m；该值须位于两个支点之间。`;
}
function pageHint(group: Group, count: number): string {
  if(group.title==='挂车受力与变形' && explicitLayout() && !editor.model.beam_enabled)return '<div class="page-hint"><strong>纵梁计算</strong><p>适用于货物横向居中且各轴线货载不产生净扭矩的布置。</p></div>';
  if(group.title==='挂车受力与变形' && editor.model.beam_enabled===true) return '<div class="page-hint"><strong>支点和重心的坐标基准</strong><p id="beam-reference"></p><p>上一步的重心偏移用于稳定性模型；本页填写货物本身的重心偏移。</p></div>';
  if(group.title==='挂车受力与变形' && count<=2) return '<div class="page-hint"><strong>车架受力计算</strong><p>关闭时仅计算稳定性和塌点。启用后，请填写支点位置、货物重心和车架刚度。</p><ul><li>未填允许值时，该项显示「未校核」。</li><li>惯性矩须采用整车口径。</li></ul></div>';
  if(group===fields[3]&&explicitLayout()&&columnCount()===2)return '<div class="page-hint"><strong>二纵列逐悬架编点</strong><p>与三纵列相同：每格可选 A/B/C 回路或停用悬架。需回到按一点/两点组轴数计算时，将上方「逐悬架自选编点」改为关闭。</p></div>';
  if(explicitLayout()&&group===fields[6])return '<div class="page-hint"><strong>适用工况</strong><p>按下一页填写的纵横坡组合计算。单悬架额定值采用挂车参数或编点页填写的回路额定值。附着系数用于整体抗滑筛查。</p></div>';
  if(explicitLayout()&&group===fields[7])return '<div class="page-hint"><strong>坡度方向</strong><p>下坡朝前或朝右时填正数，朝后或朝左时填负数。水平填 0。</p></div>';
  return '';
}
function adhesionReferenceHTML(): string {
 return `<details class="adhesion-ref"><summary>道路附着系数参考取值</summary>`
  +`<table><caption>按实际路面与轮胎状态参考取值，仅作录入辅助</caption><thead><tr><th>路面与状态</th><th>参考 μ</th></tr></thead><tbody>`
  +`<tr><td>干燥、清洁的沥青或混凝土路面</td><td>0.70～0.90</td></tr>`
  +`<tr><td>潮湿的沥青或混凝土路面</td><td>0.40～0.65</td></tr>`
  +`<tr><td>湿滑、泥泞或有浮浆路面</td><td>0.25～0.40</td></tr>`
  +`<tr><td>压实积雪路面</td><td>0.15～0.30</td></tr>`
  +`<tr><td>结冰路面</td><td>0.08～0.20</td></tr>`
  +`<tr><td>油污、浮冰或极低附着</td><td>按实测或专项评估</td></tr>`
  +`</tbody></table>`
  +`<p>参考值不是规范限值：正式校核应取项目实测或经核定的路面资料，并核对轮胎规格、磨损和干湿状态。未实测时留空（当前工况）或填「-」（路段表），软件只显示附着需求并列为待核。</p></details>`;
}
function fieldHTML([key,label,type,extra,help]: Field): string {
  const readOnly=key==='k1'||(!explicitLayout()&&(key==='n2'||key==='yg_mm'));
  let value=fieldValue(key)??(key==='column_count'?'2纵列':key==='beam_enabled'?false:'');
  if(readOnly&&key==='n2')extra='由总轴数减一点组轴数。';
  if(readOnly&&key==='yg_mm'){
   extra='标准三点仅适用横向偏移 0；非零请选逐悬架编点。';
  }
  if(type==='grid')return suspensionGridHTML(label);
  if(type==='stop-grid')return mechanicalStopGridHTML(label);
  if(type==='stop-properties')return stopPropertiesHTML(label);
  if(type==='springs')return circuitSpringsHTML(label);
  if(type==='circuit-ratings')return circuitRatingsHTML(label);
  if(type==='route-section-list')return routeSectionsHTML(label);
  if(type==='beam-zones')return beamZonesHTML(label);
  if(!explicitLayout()&&['tan_alpha_pct','tan_gamma_pct'].includes(key))extra='标准三点按双向最不利幅值核对，正负同值。';
  if(key==='k1'){
   if(value==='')value=FIXED_K1;
   extra=(Number(value)===FIXED_K1?'':'原模型 k1='+value+'，')+'计算和保存均固定采用 '+FIXED_K1+'。';
   value=FIXED_K1;
  }
  if(key==='k2')extra='输入不小于 1 的安全系数。';
  if(key==='beta1_mode')help='严格口径按允许状态的两侧位移差计算，并反算复核平衡解。历史参考口径沿用临界反力取值，仅供对照；可在「轮胎与储能器」中录入实测曲线。';
  if(key==='yg_mm' && explicitLayout())extra='以两侧最外纵列中心的中线为零，向右为正。';
  if(key==='mu_road'||key==='route_adhesion')extra='按实际路面和干湿/冰雪状态填写；正式校核取实测或经核定的资料。未实测可留空（或填「-」），软件只显示附着需求并列为待核。';
  const displayed=typeof value==='string'&&['column_gaps_m','beam_extra_supports'].includes(key)
    ?value.replace(/\r\n?|\n/g,'，'):value;
  let input=type==='select'?`<select id="field-${key}" data-key="${key}">${!(extra as string[]).includes(String(value))?'<option value="">请选择</option>':''}${(extra as string[]).map(v=>`<option value="${esc(v)}" ${String(v)===String(value)?'selected':''}>${esc(professionalText(v))}</option>`).join('')}</select>`:type==='bool'?`<select id="field-${key}" data-key="${key}">${typeof value!=='boolean'?'<option value="">请选择</option>':''}<option value="true" ${value===true?'selected':''}>启用</option><option value="false" ${value===false?'selected':''}>关闭</option></select>`:`<input id="field-${key}" data-key="${key}" type="${type==='text'||type==='date'?type:'number'}" ${type!=='text'&&type!=='date'?'step="any"':''} value="${esc(displayed)}" ${readOnly?'readonly':''}>`;
  const reset=readOnly&&key==='yg_mm'&&Number(importedDecimal(value))!==0?'<button type="button" class="text-button" data-reset-standard-offset>确认设为 0</button>':'';
  const adhesionRef=key==='mu_road'||key==='route_adhesion'?adhesionReferenceHTML():'';
  return `<div class="field${invalidKeys.has(key)?' invalid':''}" data-field="${key}"><label for="field-${key}">${esc(label)} ${!['select','bool','text','date'].includes(type)&&type?' · '+esc(type):''}</label>${input}${(typeof extra==='string'||help)?`<small>${esc(help || String(extra))}</small>`:''}${adhesionRef}${reset}</div>`;
}
function suspensionState(value: unknown): string {
 return typeof value==='string'&&value.length===1&&(usableCircuits()+'-').includes(value)?value:'?';
}
function suspensionCountsHTML(): string {
 const size=layoutSize();
 if(!size)return '';
 const counts:Record<string,number>={};
 for(let i=0;i<size.axles;i++)for(let j=0;j<size.columns;j++){
  const state=suspensionState(editor.model.suspension_grid?.[i]?.[j]);
  counts[state]=(counts[state]??0)+1;
 }
 const chips=[...[...usableCircuits()].map(group=>[group,`${group} 回路`]),['-','停用'],['?','待编点']];
 return chips.map(([state,label])=>`<span data-suspension-state="${state}">${label} <strong>${counts[state]??0}</strong></span>`).join('');
}
const layoutPreviewColours:Record<string,string>={A:'#2362a2',B:'#384f93',C:'#296481',D:'#624f91',E:'#a45b2a',F:'#7a3e8f'};
function renderLayoutPreview(data: LayoutPreview){
 const panel=$('#layout-preview');
 const canvas=panel.querySelector('canvas') as HTMLCanvasElement;
 const ctx=canvas.getContext('2d')!;
 const w=canvas.width, h=canvas.height;
 const xMin=data.station_x_m[data.station_x_m.length-1], xMax=data.station_x_m[0];
 const yMin=data.column_y_m[0], yMax=data.column_y_m[data.column_y_m.length-1];
 const outline=data.trailer_outline_mm;
 const [front,leftSide,rear,rightSide]=outline?[-outline[0]/1000,outline[1]/1000,-outline[2]/1000,outline[3]/1000]:[xMax,yMin,xMin,yMax];
 const scale=Math.min((w-136)/(front-rear),(h-106)/(rightSide-leftSide));
 const map=(x:number,y:number):PreviewPoint=>[w/2+((front+rear)/2-x)*scale,h/2+((leftSide+rightSide)/2-y)*scale];
 const [left,top]=map(front,rightSide), [right,bottom]=map(rear,leftSide);
 const line=(from:PreviewPoint,to:PreviewPoint)=>{
  ctx.beginPath();ctx.moveTo(...from);ctx.lineTo(...to);ctx.stroke();
 };
 ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
 ctx.strokeStyle='#ccd9e8';ctx.lineWidth=1.4;
 for(const x of data.station_x_m)line(map(x,yMin),map(x,yMax));
 for(const y of data.column_y_m)line(map(xMax,y),map(xMin,y));
 ctx.strokeStyle='#171b20';ctx.lineWidth=2;
 const margin=outline?0:10;
 ctx.strokeRect(left-margin,top-margin,right-left+2*margin,bottom-top+2*margin);
 ctx.beginPath();
 data.footprint_m.forEach(([x,y],i)=>{const p=map(x,y);i?ctx.lineTo(...p):ctx.moveTo(...p)});
 ctx.closePath();
 ctx.fillStyle='#3175bb25';ctx.fill();
 ctx.strokeStyle='#285a92';ctx.lineWidth=2.6;ctx.stroke();
 ctx.font='600 17px "Microsoft YaHei", sans-serif';
 ctx.fillStyle='#3c587b';ctx.fillText('← 车头',24,27);
 ctx.fillText('车右',w-65,27);
 ctx.fillText('车左',w-65,h-18);
 for(const circuit of data.circuits){
  const [x,y]=map(circuit.x_m,circuit.y_m);
  ctx.fillStyle=layoutPreviewColours[circuit.group]||'#285a92';
  ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.fill();
  ctx.fillText(circuit.group,x+9,y-9);
 }
 panel.querySelector('tbody').innerHTML=data.circuits.map(circuit=>
  `<tr><th scope="row">${esc(circuit.group)}</th><td>${circuit.count}</td><td>${circuit.x_m.toFixed(3)}</td><td>${circuit.y_m.toFixed(3)}</td></tr>`).join('');
 panel.hidden=false;
 panel.scrollIntoView({block:'nearest'});
}
async function verifyLayout(request: number, showPreview: boolean): Promise<boolean> {
 const current=editor.revision;
 const active=()=>request===editor.navigationId&&current===editor.revision&&page===3&&!overviewMode;
 const status=$('#layout-check-status'), preview=$('#layout-preview');
 status.textContent='正在检查支承布置…';
 preview.hidden=true;
 try{
  const response=await WorkbenchApi.post('/api/layout-preview', editor.model);
  const data=await response.json();
  if(!active())return false;
  if(!response.ok)throw Error(friendlyError(data.error||'编点检查失败'));
  status.textContent='支承几何检查通过';
  if(showPreview)renderLayoutPreview(data);
  return true;
 }catch(error){
  if(!active())return false;
  status.textContent='';
  const box=$('#page-error');
  const message=error instanceof TypeError?'无法连接计算服务，请重新检查。':
    error instanceof Error?error.message:'无法完成编点检查';
  box.textContent=message.includes('共线')?message+'。请核对各回路所属悬架位置。':message;
  box.hidden=false;
  const field=message.includes('限位')?'collapse_stop_grid':message.includes('回路刚度')?'circuit_springs':'suspension_grid';
  focusInvalidField(field);
  return false;
 }
}
function suspensionGridHTML(label: string): string {
 const groups=[...usableCircuits()];
 const options=[['?','待编点'],...groups.map(key=>[key,key+' 回路']),['-','停用']];
 const rowOptions=[...groups.map(key=>[key,`整轴填 ${key} 回路`]),['-','停用整轴'],['?','清空整轴']];
 const summary=layoutSize()?`<div class="suspension-counts" role="status" id="suspension-counts">${suspensionCountsHTML()}</div>`:'';
 const footer=overviewMode?'':`<div class="layout-check-actions">
  <button class="button secondary" type="button" data-check-layout>检查编点</button>
  <span id="layout-check-status" role="status"></span>
 </div><section class="layout-preview" id="layout-preview" hidden>
  <div><h3>支承范围预览</h3><canvas width="600" height="280" role="img" aria-label="回路合力点与支承范围，车头在左"></canvas></div>
  <div class="layout-preview-detail"><p>纵向以首尾轴线中点为零，横向以最外两纵列中点为零。向前、向右为正。</p>
  <table><thead><tr><th scope="col">回路</th><th scope="col">悬架</th><th scope="col">纵向 / m</th><th scope="col">横向 / m</th></tr></thead><tbody></tbody></table></div>
 </section>`;
 return vehicleGrid('suspension_grid',label,'从车头向后数轴线。面对行驶方向，从左向右数纵列。按实际油路逐格选择，也可一次设置整条轴线。',(i,j)=>{
  const state=suspensionState(editor.model.suspension_grid?.[i]?.[j]);
  return `<select ${i===0&&j===0?'id="field-suspension_grid"':''} aria-label="第 ${i+1} 轴线，第 ${j+1} 纵列"
   data-station="${i}" data-column="${j}" data-suspension-state="${state}">${options.map(([key,text])=>`<option value="${key}" ${state===key?'selected':''}>${text}</option>`).join('')}</select>`;
 },{summary,footer,actions:i=>`<select class="suspension-row-select" aria-label="第 ${i+1} 轴线整轴设置" data-suspension-row="${i}">
   <option value="">整轴设置</option>${rowOptions.map(([key,text])=>`<option value="${key}">${text}</option>`).join('')}</select>`});
}
function circuitSpringsHTML(label: string): string {
 const rows=[...usableCircuits()].map(group=>{
  const spring=editor.model.circuit_springs?.[group]||{};
  return `<tr><th scope="row">${group}</th><td><input ${group==='A'?'id="field-circuit_springs"':''} type="number" step="any" aria-label="${group} 回路整组刚度" data-spring="${group}" data-property="stiffness_kN_mm" value="${esc(spring.stiffness_kN_mm??'')}"></td>
   <td><input type="number" step="any" aria-label="${group} 回路支承高度差" data-spring="${group}" data-property="rest_offset_mm" placeholder="0" value="${esc(spring.rest_offset_mm??'')}"></td></tr>`;
 });
 return `<fieldset class="field wide suspension-field ${invalidKeys.has('circuit_springs')?'invalid':''}" data-field="circuit_springs"><legend>${label}</legend>
  <p>填写整组的有效竖向刚度。支承点高于共同基准时填正值，留空按零。数据应来自车辆资料或试验。</p>
  <div class="suspension-table"><table><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>${rows.join('')}</tbody></table></div></fieldset>`;
}
function circuitRatingsHTML(label:string):string {
 const key='circuit_suspension_limits_kN';
 const values=editor.model[key];
 const open=invalidKeys.has(key)||[...usableCircuits()].some(group=>String(values?.[group]??'').trim());
 const fallback=esc(editor.model.suspension_limit_kN??'');
 const fields=[...usableCircuits()].map(group=>`<label class="field">${group} 回路单悬架 / kN
  <input type="number" min="0" step="any" data-circuit-rating="${group}" value="${esc(values?.[group]??'')}" placeholder="${fallback}"></label>`);
 return `<details class="circuit-ratings field wide${invalidKeys.has(key)?' invalid':''}" data-field="${key}" ${open?'open':''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary>
  <p>空白回路采用挂车参数中的额定值。填写单个悬架的允许载荷。</p>
  <div class="circuit-rating-fields">${fields.join('')}</div>
  <button type="button" class="text-button" data-reset-circuit-ratings>恢复默认额定值</button></details>`;
}
function mechanicalStopGridHTML(label: string): string {
 const rows=Array.isArray(editor.model.collapse_stop_grid)?editor.model.collapse_stop_grid:[];
 const gap=String(editor.model.collapse_gap_mm??'').trim();
 let anchor=true;
 return vehicleGrid('collapse_stop_grid',label,'单位 mm。留空采用统一值。确认没有有效限位时填「-」。',(i,j)=>{
  const circuit=editor.model.suspension_grid?.[i]?.[j];
  if(!usableCircuits().includes(circuit||'—'))return circuit==='-'?'停用':'待编点';
  const id=anchor?'id="field-collapse_stop_grid"':'';
  anchor=false;
  return `<div class="stop-cell"><span aria-hidden="true">${circuit}</span><input ${id} type="text" aria-label="第 ${i+1} 轴线第 ${j+1} 纵列限位下沉量，毫米" data-stop-station="${i}" data-column="${j}" value="${esc(rows[i]?.[j]??'')}" placeholder="${esc(gap||'—')}"></div>`;
 });
}
function stopPropertiesProblem(value:unknown):string {
 if(value===null||value===undefined)return '';
 if(!Array.isArray(value))return '限位参数格式有误，可清空这份表格后重新录入';
 const seen=new Set<string>();
 for(const [index,row] of value.entries()){
  const {axle,column}=row??{};
  const label=`第 ${index+1} 行`;
  if(!Number.isInteger(axle)||!Number.isInteger(column)||axle<1||column<1)return `${label}请选择限位位置`;
  const assigned=editor.model.suspension_grid?.[axle-1]?.[column-1]??'—';
  const gap=String(editor.model.collapse_stop_grid?.[axle-1]?.[column-1]??'').trim()||String(editor.model.collapse_gap_mm??'').trim();
  if(!usableCircuits().includes(assigned)||!gap||!Number.isFinite(Number(gap))||Number(gap)<0)
   return `${label}请选择启用悬架且下沉量已知的位置`;
  const id=`${axle}:${column}`;
  if(seen.has(id))return `${label}限位位置重复`;
  seen.add(id);
  const values=fourCircuits()?[row.limit_kN,row.stiffness_kN_mm]:[row.limit_kN];
  if(values.some(number=>number!=null&&String(number).trim()!==''&&
     (!['number','string'].includes(typeof number)||!Number.isFinite(Number(number))||Number(number)<=0)))
   return `${label}的允许载荷和刚度须大于零`;
 }
 return '';
}
function stopPropertiesHTML(label:string):string {
 const key='collapse_stop_properties';
 const value=editor.model[key];
 const rows=Array.isArray(value)?value:[];
 const grid=Array.isArray(editor.model.suspension_grid)?editor.model.suspension_grid:[];
 const options=grid.flatMap((station:string,index:number)=>typeof station==='string'?[...station].flatMap((group,column)=>
  usableCircuits().includes(group)?[{id:`${index+1}:${column+1}`,name:`${index+1} 轴 / ${column+1} 列 · ${group} 回路`}]:[]):[]);
 const column=(row:any,index:number,property:'limit_kN'|'stiffness_kN_mm',name:string,fallback:unknown)=>
  `<td><input type="number" step="any" data-stop-property-row="${index}" data-stop-property-key="${property}" aria-label="第 ${index+1} 行${name}" value="${esc(row?.[property]??'')}" placeholder="${esc(fallback??'—')}"></td>`;
 const table=rows.map((row,index)=>{
  const position=row?.axle&&row?.column?`${row.axle}:${row.column}`:'';
  const stale=position&&!options.some(option=>option.id===position)?`<option selected value="${esc(position)}">${esc(position)} · 当前位置不可用</option>`:'';
  return `<tr><td><select aria-label="第 ${index+1} 行限位位置" data-stop-property-row="${index}" data-stop-property-key="position"><option value="">选择限位位置</option>${stale}${options.map(option=>
   `<option value="${option.id}" ${option.id===position?'selected':''}>${option.name}</option>`).join('')}</select></td>
   ${column(row,index,'limit_kN','允许载荷',editor.model.collapse_stop_limit_kN)}
   ${fourCircuits()?column(row,index,'stiffness_kN_mm','等效刚度',editor.model.collapse_stop_stiffness_kN_mm):''}
   <td><button type="button" class="text-button" data-remove-stop-property="${index}" aria-label="移除第 ${index+1} 行限位参数">移除</button></td></tr>`;
 }).join('');
 const open=rows.length||invalidKeys.has(key);
 return `<details class="case-documents stop-properties field wide${invalidKeys.has(key)?' invalid':''}" data-field="${key}" ${open?'open':''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary><p>填写与默认值不同的位置。下沉量仍在上方的限位表中填写。</p>
  ${rows.length?`<div class="suspension-table"><table><thead><tr><th scope="col">限位位置</th><th scope="col">允许载荷 / kN</th>${fourCircuits()?'<th scope="col">等效刚度 / kN/mm</th>':''}<th scope="col">操作</th></tr></thead><tbody>${table}</tbody></table></div>`:''}
  ${value!=null&&!Array.isArray(value)?'<button type="button" class="text-button" data-reset-stop-properties>清空表格</button>':''}
  <button type="button" class="button secondary" data-add-stop-property>添加限位位置</button></details>`;
}
function vehicleGrid(key: string, label: string, help: string, cell: (i:number,j:number)=>string,
                     extra?: {summary:string; footer:string; actions:(i:number)=>string}): string {
 const size=layoutSize();
 let grid='<p>请先填写挂车轴数和纵列数。</p>';
 if(size){
  const {axles,columns}=size;
  const headers=Array.from({length:columns},(_,j)=>{
   const side=j===0?' · 左侧':j===columns-1?' · 右侧':'';
   return `<th scope="col">纵列 ${j+1}${side}</th>`;
  }).join('');
  const rows=Array.from({length:axles},(_,i)=>`<tr><th scope="row">${i+1}</th>${Array.from({length:columns},(_,j)=>`<td>${cell(i,j)}</td>`).join('')}${extra?`<td>${extra.actions(i)}</td>`:''}</tr>`).join('');
  grid=`<div class="vehicle-direction"><span>↑ 车头</span></div><div class="suspension-table vehicle-matrix ${extra?'with-axis-actions':''}" style="--vehicle-columns:${columns}" tabindex="0" role="region" aria-label="${esc(label)}">
   <table><thead><tr><th scope="col">轴线</th>${headers}${extra?'<th scope="col">整轴操作</th>':''}</tr></thead><tbody>${rows}</tbody></table>
   </div><div class="vehicle-direction vehicle-rear"><span>车尾 ↓</span></div>`;
 }
 return `<fieldset class="field wide suspension-field ${invalidKeys.has(key)?'invalid':''}" data-field="${key}"><legend>${label}</legend><p>${help}</p>${extra?.summary??''}${grid}${extra?.footer??''}</fieldset>`;
}

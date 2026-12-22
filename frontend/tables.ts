const routeSectionFields=[['longitudinal_pct','纵坡 / %'],['cross_pct','横坡 / %'],['brake_mps2','制动减速度 / m/s²'],
 ['wind_kN','侧风合力 / kN'],['wind_height_m','风力作用高 / m'],['adhesion','附着系数']];
function routeRows(): Model[]{return Array.isArray(editor.model.route_sections)?editor.model.route_sections:[]}
function routeSectionProblem(rows=editor.model.route_sections): {index:number;key:string;message:string}|undefined {
 if(rows==null)return;
 if(!Array.isArray(rows))return {index:0,key:'name',message:'请按行录入路段工况'};
 const names=new Set<string>();
 for(let index=0;index<rows.length;index++){
  const row=rows[index];
  const error=(key:string,message:string)=>({index,key,message:`第 ${index+1} 路段${message}`});
  const name=typeof row?.name==='string'?row.name.trim().replace(/\s+/g,' ').toLowerCase():'';
  if(!name)return error('name','须填写名称');
  if(names.has(name))return error('name','名称重复');
  names.add(name);
  for(const [key,label] of routeSectionFields){
   const value=String(row[key]??'').trim();
   if(!value){if(key==='longitudinal_pct'||key==='cross_pct')return error(key,`须填写${label.split(' / ')[0]}`);continue}
   if(key==='adhesion'&&['-','未测'].includes(value))continue;
   const number=Number(value);
   if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value)||!Number.isFinite(number))return error(key,`${label.split(' / ')[0]}须填写有效数值`);
   if((key==='wind_kN'||key==='wind_height_m')&&number<0)return error(key,`${label.split(' / ')[0]}不能为负数`);
   if(key==='adhesion'&&number<=0)return error(key,'附着系数须大于零，未测填「-」');
  }
  if(Number(row.wind_kN)>0&&editor.model.route_wind_mode===windMethods[0]&&!String(row.wind_height_m??'').trim())
   return error('wind_height_m','有侧风时须填写作用高');
 }
}
function routeSectionsHTML(label: string): string {
 const rows=routeRows().map((s,index)=>{
  const labelId=`route-${index}`;
  const input=(key:string,name:string,mandatory=false)=>`<label for="${labelId}-${key}">${esc(name)}<input id="${labelId}-${key}" data-route-row="${index}" data-route-key="${key}" ${key==='name'?'':'inputmode="decimal"'} value="${esc(s?.[key]??'')}" ${mandatory?'':'placeholder="沿用当前工况"'}></label>`;
  return `<article class="route-input-row"><div class="route-input-head">${input('name','路段名称',true)}<button type="button" class="text-button" data-route-remove="${index}" aria-label="移除第 ${index+1} 路段">移除</button></div><div class="route-input-grid">${routeSectionFields.map(([key,name])=>input(key,name,key.endsWith('_pct'))).join('')}</div></article>`;
 });
 return `<fieldset class="field wide route-input ${invalidKeys.has('route_sections')?'invalid':''}" data-field="route_sections"><legend>${esc(label)}</legend>
 <p>有多个勘测点时，分别填写名称、纵坡和横坡。其他项留空沿用当前工况，附着未测可填「-」，侧风填 0 表示无侧风。</p>
 <div class="route-input-actions"><button type="button" class="button secondary" id="field-route_sections" data-route-add>添加路段</button>
 <button type="button" class="button secondary" data-route-import>导入 CSV</button>
 <a class="text-button" href="/api/route-table-template" download="勘测路段模板.csv">下载勘测表模板 ↓</a></div>${rows.join('')}</fieldset>`;
}
const beamZoneFields=[['start_m','起点 / m'],['end_m','终点 / m'],['added_ei_kNm2','新增抗弯刚度 / kN·m²']];
function beamZoneRows(): Model[]{
 if('beam_reinforcements' in editor.model)return Array.isArray(editor.model.beam_reinforcements)?editor.model.beam_reinforcements:[];
 const values=[editor.model.beam_reinforcement_front_m,editor.model.beam_reinforcement_rear_m,editor.model.beam_reinforcement_ei];
 return values.some(value=>String(value??'').trim())?[Object.fromEntries(beamZoneFields.map(([key],i)=>[key,values[i]]))]:[];
}
function beamZoneProblem(): {index:number;key:string;message:string}|undefined{
 const error=(index:number,key:string,message:string)=>({index,key,message:`第 ${index+1} 段${message}`});
 if('beam_reinforcements' in editor.model&&!Array.isArray(editor.model.beam_reinforcements))
  return {index:0,key:'start_m',message:'须按行填写加强区'};
 const pitch=Number(editor.model.a_m), length=Number(editor.model.n)*pitch;
 const snap=(value:number)=>{
  if(pitch<=0||!Number.isFinite(pitch))return value;
  const station=Math.round(value/pitch)*pitch;
  return Math.abs(station-value)<=1e-10?station:value;
 };
 const sections=[];
 for(const [index,row] of beamZoneRows().entries()){
  for(const [key,label] of beamZoneFields){
   const value=row?.[key];
   if(typeof value==='boolean'||!String(value??'').trim()||!Number.isFinite(Number(value)))
    return error(index,key,`须填写有效的${label.split(' / ')[0]}`);
  }
  const start=snap(Number(row.start_m)),end=snap(Number(row.end_m));
  if(start<0||start>=length)return error(index,'start_m','起点须在车架计算范围内');
  if(end<=start||end>length)return error(index,'end_m','终点须大于起点，且在车架范围内');
  if(Number(row.added_ei_kNm2)<=0)return error(index,'added_ei_kNm2','新增抗弯刚度须大于零');
  sections.push({index,start,end});
 }
 sections.sort((a,b)=>a.start-b.start||a.end-b.end);
 for(let i=1;i<sections.length;i++){
  if(sections[i].start<sections[i-1].end)
   return error(sections[i].index,'start_m',`与第 ${sections[i-1].index+1} 段重叠，请拆成相邻区间`);
 }
}
function setBeamZoneRows(rows:Model[]){
 editor.model.beam_reinforcements=rows;
 for(const key of ['beam_reinforcement_front_m','beam_reinforcement_rear_m','beam_reinforcement_ei'])delete editor.model[key];
}
function beamZonesHTML(label:string):string{
 const rows=beamZoneRows().map((row,index)=>`<tr><th scope="row">${index+1}</th>${beamZoneFields.map(([key,name])=>
  `<td><input type="number" step="any" min="0" data-beam-zone="${index}" data-zone-key="${key}" aria-label="第 ${index+1} 段${esc(name)}" value="${esc(row?.[key]??'')}"></td>`).join('')}
  <td><button class="text-button" type="button" data-zone-remove="${index}" aria-label="移除第 ${index+1} 段">移除</button></td></tr>`);
 const table=rows.length?`<div class="suspension-table"><table><thead><tr><th scope="col">段</th>
  ${beamZoneFields.map(([,name])=>`<th scope="col">${esc(name)}</th>`).join('')}<th scope="col">操作</th></tr></thead>
  <tbody>${rows.join('')}</tbody></table></div>`:'';
 return `<fieldset class="field wide route-input beam-zones ${invalidKeys.has('beam_reinforcements')?'invalid':''}" data-field="beam_reinforcements">
  <legend>${esc(label)}</legend><p>有分载梁时，填距前端横梁的起点、终点和该段新增的等效抗弯刚度。各段可相邻，区间须互不重叠。</p>
  ${table}<button type="button" class="button secondary" id="field-beam_reinforcements" data-zone-add>添加加强段</button></fieldset>`;
}
// 分组总览：沿用老界面「参数分组并列面板」布局，一屏查看/填写全部参数。
// 复用 #form 元素与其 oninput 事件委托，校验仍走 validateAll（出错自动切回分步定位）。

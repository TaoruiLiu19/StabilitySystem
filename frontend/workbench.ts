// The same assessment rows are used by Word and the comparison service.
function assessmentStyle(state:string){
 return state==='不满足'?'fail':state==='待核'?'warn':state==='满足'?'ok':'off';
}
function setVerdict(summary:Model){
 $('#status').textContent='已核项目 · '+(summary.rating ?? summary.state);
 $('#status').className='status '+assessmentStyle(summary.state);
}
function assessmentHTML(summary:Model){
 const order=['不满足','待核','满足','未启用'];
 const ordered=[...summary.rows].sort((a,b)=>order.indexOf(a.state)-order.indexOf(b.state));
 const rows=ordered.map((row:Model)=>`<tr data-state="${esc(row.state)}" data-check="${esc(row.key)}">
   <th scope="row">${esc(row.label)}</th><td>${esc(row.detail)}</td>
   <td><span class="status ${assessmentStyle(row.state)}">${esc(row.rating ?? row.display)}</span></td></tr>`).join('');
 const followups=ordered.filter((row:Model)=>row.action);
 const followupHTML=followups.length?`<section class="assessment-followup"><h3>整改与核定事项</h3><ul>${followups.map((row:Model)=>`<li><strong>${esc(row.state==='不满足'?'整改':'核定')} · ${esc(row.label)}</strong><p>${esc(row.detail)}</p><p>${esc(row.action)}</p></li>`).join('')}</ul></section>`:'';
 return `<section class="assessment"><header><span>${summary.failed.length} 项不合格 · ${summary.pending.length} 项待核定 · ${ordered.filter(row=>row.state==='满足').length} 项合格</span>
   ${summary.failed.length+summary.pending.length?'<label><input type="checkbox" id="issues-only"> 仅看不合格和待核定</label>':''}</header>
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
function scheduleCheck(){
 const current=++checkRequest;
 window.clearTimeout(checkTimer);
 const box=$('#live-check');
 box.hidden=true;
 checkTimer=window.setTimeout(async()=>{
  const message=(text:string,state:string)=>{
   if(current!==checkRequest)return;
   box.hidden=false;box.className=state;box.textContent=text;
  };
  if(!changed)return;
  const issues=fields.flatMap(group=>missingOf(group));
  const error=issues.find(f=>String(model[f[0]]??'').trim()!=='');
  if(error){message(error[1]+' · '+fieldProblem(error),'warn');return}
  if(!explicitLayout()&&!model.manual){
   const [n,n1,n2,pitch,x]=['n','n1','n2','a_m','xg_mm'].map(enteredNumber);
   if(model.mode&&n1+n2===n&&n1>0&&n2>0&&pitch>0&&Number.isFinite(x)){
    const sign=model.mode==='三点·一点在前两点在后'?1:-1;
    const limits=[sign*n2*pitch*500,-sign*n1*pitch*500].sort((a,b)=>a-b);
    if(x<=limits[0]||x>=limits[1]){
     message(`重心投影不在支承内部 · 纵向偏移应在 ${limits[0]} 与 ${limits[1]} mm 之间`,'fail');return;
    }
   }
  }
  if(issues.length){message('全工程还有 '+issues.length+' 项待填或核实 · '+issues[0][1],'off');return}
  try{
   const reply=await fetch('/api/calculate-presentation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(calculationInput())});
   const data=await reply.json();
   if(!reply.ok){message(friendlyError(data.error),'fail');return}
   const a=data.results.assessment;
   message(['实时预检',a.rating ?? a.state,...a.failed,...a.pending].join(' · '),assessmentStyle(a.state));
  }catch{message('实时预检暂不可用，请点击开始计算核对。','warn')}
 },420);
}

type VehicleSource='legacy_reference'|'personal'|'project_file';
type LibraryEntry={id:string;kind:string;title:string;revision:string;created:string;training:boolean;details:string;
 vehicle_source?:VehicleSource;filled_vehicle_keys?:string[];missing_vehicle_keys?:string[]};
type LibraryApi=ProjectBridge & {
 library_list():Promise<{records:LibraryEntry[];vehicle_keys:string[]}>;
 library_read(key:string):Promise<LibraryEntry & {model:Model}>;
 library_add(kind:string,title:string,model:Model):Promise<string>;
 library_remove(key:string):Promise<void>;
};
const libraryDialog=$('#library') as HTMLDialogElement;
let libraryKind='project', libraryKeys:string[]=[], libraryEntries:LibraryEntry[]=[];
let libraryBusy=false;
let vehicleFilter='all';
function libraryApi():LibraryApi{
 const api=desktopProjects() as LibraryApi;
 if(!api?.library_list)throw Error('本机资料库请在桌面版使用。');
 return api;
}
function libraryStatus(text:string){$('#library-status').textContent=text}
async function libraryWork(work:()=>Promise<void>){
 if(libraryBusy)return;
 libraryBusy=true;
 libraryDialog.setAttribute('aria-busy','true');
 try{await work()}catch(error){libraryStatus(friendlyError(error.message||String(error)))}
 finally{libraryBusy=false;libraryDialog.removeAttribute('aria-busy')}
}
function renderLibrary(){
 const q=$('#library-query').value.trim().toLowerCase();
 const rows=libraryEntries.filter(e=>e.kind===libraryKind&&
  (libraryKind!=='vehicle'||vehicleFilter==='all'||(e.vehicle_source??'personal')===vehicleFilter)&&
  [e.title,e.revision,e.details].join(' ').toLowerCase().includes(q));
 document.querySelectorAll<HTMLButtonElement>('[data-vehicle-filter]').forEach(button=>
  button.setAttribute('aria-pressed',String(button.dataset.vehicleFilter===vehicleFilter)));
 $('#library-list').innerHTML=rows.map(e=>`<article>
<div><strong>${e.training?'练习 · ':''}${esc(e.title)}</strong> <small>${esc(e.revision)}</small>
 ${libraryKind==='vehicle'?`<span class="vehicle-kind" data-kind="${e.vehicle_source??'personal'}">${e.vehicle_source==='legacy_reference'?'旧库车型参考':'我的实车配置'}</span>`:''}
 <p>${esc(e.details)}</p>
 ${e.missing_vehicle_keys?.length?`<small>未填：${esc(e.missing_vehicle_keys.map(key=>fieldNames[key]||key).join('、'))}</small>`:
  `<small>${new Date(e.created).toLocaleString('zh-CN',{hour12:false})}</small>`}</div>
 <button type="button" class="button secondary" data-use="${esc(e.id)}">${libraryKind==='vehicle'?'查看并套用':'打开副本'}</button>
 ${e.vehicle_source==='legacy_reference'?'':`<button type="button" class="text-button" data-remove="${esc(e.id)}">移除</button>`}</article>`).join('')||
 '<p class="library-empty">'+(q?'未找到匹配记录。':'暂无记录。可将当前参数保存到本机资料库。')+'</p>';
}
async function refreshLibrary(){
 const data=await libraryApi().library_list();
 libraryKeys=data.vehicle_keys;libraryEntries=data.records;
 renderLibrary();
}
function openLibrary(kind:string){
 if(projectBusy||libraryBusy||libraryDialog.open)return;
 const vehicle=kind==='vehicle';
 libraryKind=kind;
 vehicleFilter='all';
 $('#library-vehicle-filter').hidden=!vehicle;
 $('#library-title').textContent=vehicle?'车辆参数库':'工程版本';
 $('#library-note').textContent=vehicle?'旧库车型只供参考。请用已核过的轴数、整车质量和标定数据另存实车配置。套用不改变本工程的货物、重心或路线。':'各版本独立保存在本机。打开版本会创建副本，原文件保持不变。';
 $('#library-name').value=vehicle?String(model.vehicle_name||''):String(model.case_name||'');
 $('#library-label').textContent=vehicle?'车型与配置名称':'工程版本名称';
 $('#library-query').value='';$('#library-confirm').hidden=true;
 $('#library-save').textContent=vehicle?'另存我的实车配置':'保存新版本';
 $('#library-import').hidden=!vehicle;
 $('#library-list').innerHTML='';libraryStatus('');
 libraryDialog.showModal();
 void libraryWork(refreshLibrary);
}
$('#open-projects').onclick=()=>openLibrary('project');
$('#open-vehicles').onclick=()=>openLibrary('vehicle');
$('#library-query').oninput=renderLibrary;
$('#library-vehicle-filter').onclick=(e:MouseEvent)=>{
 const target=(e.target as Element).closest<HTMLButtonElement>('[data-vehicle-filter]');
 if(target){vehicleFilter=target.dataset.vehicleFilter!;renderLibrary()}
};
$('#library-save').onclick=()=>libraryWork(async()=>{
 commitAxleCount();
 const title=$('#library-name').value.trim();
 if(!title)throw Error('请填写名称');
 const snapshot:Model={...calculationInput(),format:MODEL_FORMAT,schema_version:MODEL_VERSION};
 if(libraryKind==='vehicle')snapshot.vehicle_name=title;
 await libraryApi().library_add(libraryKind,title,snapshot);
 if(libraryKind==='vehicle')vehicleFilter='personal';
 $('#library-query').value='';
 await refreshLibrary();
 libraryStatus('已保存本机副本 · '+title+'。原工程文件未更新。');
});
function confirmLibrary(question:string,detail:string,apply:()=>Promise<void>){
 $('#library-question').textContent=question;
 $('#library-detail').textContent=detail;
 $('#library-confirm').hidden=false;
 $('#library-cancel').focus();
 $('#library-accept').onclick=()=>libraryWork(async()=>{
   $('#library-confirm').hidden=true;
   await apply();
 });
}
$('#library-cancel').onclick=()=>{$('#library-confirm').hidden=true};
function previewVehicle(title:string,source:Model,training:boolean,category:VehicleSource='project_file'){
 // The library whitelist is authoritative. Applying a profile never copies project data.
 const before=revision, previousPage=overviewMode?0:page;
 const candidate:Model={...model};
 for(const key of libraryKeys){
  delete candidate[key];
  if(Object.prototype.hasOwnProperty.call(source,key))candidate[key]=structuredClone(source[key]);
 }
 if(!candidate.vehicle_name)candidate.vehicle_name=title.slice(0,160);
 candidate.vehicle_reference_kind=category;
 candidate.vehicle_reference_training=training;
 const next=normalizeModel(candidate);
 const format=(value:any)=>{
  if(value===undefined||value===null||String(value).trim()==='')return '未填';
  if(typeof value==='boolean')return value?'开启':'关闭';
  const text=typeof value==='object'?JSON.stringify(value):String(value);
  return text.length>145?text.slice(0,144)+'…':text;
 };
 const changes=libraryKeys.filter(k=>JSON.stringify(model[k])!==JSON.stringify(next[k]))
  .map(key=>`${fieldNames[key]||key}　${format(model[key])} → ${format(next[key])}`);
 const missing=['n','m2_t','a_m','d_m','H2_m','H0_m'].filter(key=>format(next[key])==='未填');
 const notes=[
  category==='legacy_reference'?'旧库只供参考。没有记录的轴数、整车质量等不会从当前车辆继承。':'只替换车辆参数，不改货物、重心、路线，也不改库里任何已保存的记录。',
  training?'资料来自练习；使用前请用实车参数核对。':'',
  source.case_vehicle_source?'资料来源：'+source.case_vehicle_source:'',
  missing.length?'套用后仍缺：'+missing.map(key=>fieldNames[key]).join('、')+'。':'',
  '以下是当前工程的变化；「→ 未填」表示清空原车辆字段。',
  changes.join('\n')||'车辆参数相同。'
 ];
 confirmLibrary('套用车型「'+title+'」并替换当前车辆配置？',notes.filter(Boolean).join('\n'),async()=>{
   if(before!==revision){libraryStatus('当前参数已改变，请重新预览后再套用。');return}
   model=next;axleCountPending=false;
   page=availablePages().includes(previousPage)?previousPage:2;
   overviewMode=false;$('#toggle-view').textContent='分组总览';
   invalidKeys.clear();navigationId++;
   libraryDialog.close();$('#back-input').click();invalidate();render();
   paintProjectState('已套用 '+title+' · 未保存');
 });
}
$('#library-import').onclick=()=>libraryWork(async()=>{
 const ref=await libraryApi().choose_reference_model();
 if(!ref)return;
 if('error' in ref)throw Error(ref.error);
 previewVehicle(ref.name,checkOpenedProject(ref.model),!!ref.model.training_case);
});
$('#library-list').onclick=event=>libraryWork(async()=>{
 const button=event.target.closest('button');
 if(!button)return;
 const id=button.dataset.use||button.dataset.remove;
 const item=await libraryApi().library_read(id);
 if(button.dataset.remove){
  if(item.vehicle_source==='legacy_reference')throw Error('旧库参考不能从这里移除');
  confirmLibrary('从本机资料库移除「'+item.title+'」？','仅移除此条记录，保留原工程文件。',async()=>{
   await libraryApi().library_remove(item.id);await refreshLibrary();libraryStatus('已移除本机记录。');
  });
 }else if(item.kind==='project'){
  const input=checkOpenedProject(item.model);
  libraryDialog.close();
  await projectAction(async()=>{
   if(!await confirmProjectChange('打开工程版本'))return;
   await libraryApi().clear_project();
   displayProject(input,null);invalidate();paintProjectState('版本副本 · 未保存');
  });
 }else previewVehicle(item.title,item.model,item.training,item.vehicle_source??'personal');
});
libraryDialog.oncancel=event=>{
 if(libraryBusy)event.preventDefault();
 else if(!$('#library-confirm').hidden){event.preventDefault();$('#library-confirm').hidden=true}
};

const observations=new WeakMap<HTMLElement,Model>();
async function measurementAction(action:string,file?:File){
 const panel=$('#result .measure') as HTMLElement;
 const status=$('#measure-status');
 const save=$('[data-measure=save]');
 if(!panel||!resultModel||panel.hasAttribute('aria-busy'))return;
 if(action==='open'){$('#measured-file').click();return}
 panel.setAttribute('aria-busy','true');
 const current=resultModel;
 try{
  const stem=projectFileStem(current);
  if(action==='save'){
   const data=observations.get(panel);
   if(data)status.textContent=await saveExport(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),stem+'-实测对照.json');
   return;
  }
  const request:Model={model:current};
  if(file){
   save.hidden=true;observations.delete(panel);
   $('#measure-table').replaceChildren();
   request.table=await file.text();
  }
  const reply=await fetch('/api/measure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
  const data=await reply.json();
  if(!panel.isConnected||resultModel!==current)return;
  if(!reply.ok)throw Error(data.error||'实测对照失败');
  if(!file){
   status.textContent=await saveExport(new Blob(['\ufeff',data.template],{type:'text/csv;charset=utf-8'}),stem+'-实测模板.csv');
   return;
  }
  observations.set(panel,data);
  save.hidden=false;
  status.textContent='已对照 '+data.checks.length+' 个测点。重新计算前请导出记录。';
  $('#measure-table').innerHTML=`<table><thead><tr><th>测点</th><th>实测</th><th>计算</th><th>差值</th><th>偏差</th><th>记录来源</th></tr></thead><tbody>${data.checks.map((r:Model)=>`<tr><th>${esc(r.point)} / ${esc(r.unit)}</th><td>${r.observed}</td><td>${r.predicted.toFixed(4)}</td><td>${r.delta.toFixed(4)}</td><td>${r.relative_pct===null?'—':r.relative_pct.toFixed(2)+'%'}</td><td>${esc(r.source)}</td></tr>`).join('')}</tbody></table>`;
 }catch(error){status.textContent=String(error.message||error)}
 finally{panel.removeAttribute('aria-busy')}
}
$('#result').addEventListener('click',event=>{
 const kind=event.target.closest('[data-measure]')?.dataset.measure;
 if(kind)void measurementAction(kind);
});
$('#result').addEventListener('change',event=>{
 if(event.target.id!=='measured-file')return;
 const file=event.target.files[0];event.target.value='';
 if(file)void measurementAction('compare',file);
});

const toolbarPaths:Record<string,string>={
 'open-projects':'M3 5h7l2 3h9v12H3z M7 12h10M7 16h6',
 'open-vehicles':'M2 6h12v11H2z M14 10h4l4 4v3h-8 M8 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 'new-model':'M12 4v16M4 12h16',
 'save':'M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8',
 'save-as':'M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8',
 'open-model':'M3 18V5h7l2 3h8v3M3 20l3-9h16l-3 9z',
 'open-manual':'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14',
 'open-practice':'M3 9l9-5 9 5-9 5z M6 11v6l6 3 6-3v-6M21 9v7',
 'settings':'M3 6h6m4 0h8M3 12h11m4 0h3M3 18h4m4 0h10M9 4h4v4H9zM14 10h4v4h-4zM7 16h4v4H7z'
};
for(const [id,d] of Object.entries(toolbarPaths)){
 $('#'+id).insertAdjacentHTML('afterbegin',`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${d}"/></svg>`);
}
// Size the preview against the actual toolbars, including wrapped route selectors.
function fitDrawingArea(){
 const panel=$('#drawing-card');
 if(panel.hidden||!document.body.classList.contains('results-mode'))return;
 const viewport=$('#drawing-viewport').getBoundingClientRect();
 const chrome=viewport.top+window.scrollY+panel.getBoundingClientRect().bottom-viewport.bottom;
 panel.style.setProperty('--drawing-chrome',Math.ceil(chrome+15)+'px');
}
const drawingResize=new ResizeObserver(fitDrawingArea);
for(const selector of ['.drawing-head','.drawing-tabs','.drawing-caption','.results-heading','.result-tabs','#drawing-export-status']){
 drawingResize.observe($(selector));
}
window.addEventListener('resize',fitDrawingArea);

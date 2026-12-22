const routeImportDialog=document.querySelector<HTMLDialogElement>('#route-import')!;
const routeImportFile=document.querySelector<HTMLInputElement>('#route-import-file')!;
const routeImportMode=document.querySelector<HTMLSelectElement>('#route-import-mode')!;
const routeImportStatus=document.querySelector<HTMLElement>('#route-import-status')!;
const routeImportApply=document.querySelector<HTMLButtonElement>('#route-import-apply')!;
let routeImportRequest=0;
let routeImport: (RouteImportPreview&{modelRevision:number})|null=null;
function showRouteImportStatus(message='',error=false){
 routeImportStatus.textContent=message;
 routeImportStatus.classList.toggle('error',error);
}
function resetRouteImport(){
 routeImportRequest++;
 routeImport=null;
 $('#route-import-preview').hidden=true;
 routeImportApply.disabled=true;
 showRouteImportStatus();
}
function openRouteImport(){
 resetRouteImport();
 routeImportFile.value='';
 routeImportMode.value='append';
 routeImportApply.textContent='追加路段';
 routeImportDialog.showModal();
}
function routeImportDraft(): {rows:Model[];first:number}|undefined {
 if(!routeImport||routeImport.modelRevision!==editor.revision||!routeImportDialog.open)return;
 const replacing=routeImportMode.value==='replace';
 if(!replacing&&editor.model.route_sections!=null&&!Array.isArray(editor.model.route_sections)){
  showRouteImportStatus('现有路段格式有误，请改用替换方式。',true);
  return;
 }
 const existing=replacing?[]:routeRows();
 const rows=[...existing,...routeImport.rows.map(row=>row.values)];
 const modelSize=new TextEncoder().encode(JSON.stringify({...editor.model,route_sections:rows})).byteLength;
 if(modelSize>routeImport.max_model_bytes){
  showRouteImportStatus('写入后将超出单个模型的容量。可拆分勘测表，分别保存和计算。',true);
  return;
 }
 const problem=routeSectionProblem(rows);
 if(problem){
  const incoming=routeImport.rows[problem.index-existing.length];
  const fieldMessage=problem.message.replace(/^第 \d+ 路段/,'路段');
  showRouteImportStatus(incoming?`CSV 第 ${incoming.line} 行：${fieldMessage}`:`现有${problem.message}。修正后再追加，或改用替换方式。`,true);
  return;
 }
 const count=routeImport.rows.length;
 showRouteImportStatus(replacing?`将用表中 ${count} 个路段替换现有 ${routeRows().length} 个路段。`:`将追加 ${count} 个路段，合计 ${rows.length} 个。`);
 return {rows,first:existing.length};
}
function updateRouteImportMode(){
 routeImportApply.textContent=routeImportMode.value==='replace'?'替换路段':'追加路段';
 routeImportApply.disabled=!routeImportDraft();
}
routeImportMode.onchange=updateRouteImportMode;
routeImportFile.onchange=async ()=>{
 resetRouteImport();
 const file=routeImportFile.files?.[0];
 if(!file)return;
 const request=routeImportRequest, current=editor.revision;
 const active=()=>request===routeImportRequest&&current===editor.revision&&routeImportDialog.open;
 showRouteImportStatus('正在读取勘测表…');
 try{
  const response=await fetch('/api/route-table',{method:'POST',headers:{'Content-Type':'text/csv'},body:file});
  const data=await response.json() as RouteImportPreview&{error?:string};
  if(!active())return;
  if(!response.ok)throw Error(data.error||'无法读取勘测表');
  const values=(row:Model)=>routeSectionFields.map(([key])=>`<td>${esc(row[key]==='-'?'未测':row[key]??'沿用')}</td>`).join('');
  $('#route-import-preview tbody').innerHTML=data.rows.map(({line,values:row})=>
   `<tr><td>${line}</td><th scope="row">${esc(row.name)}</th>${values(row)}</tr>`).join('');
  $('#route-import-preview').hidden=false;
  routeImport={rows:data.rows,max_model_bytes:data.max_model_bytes,modelRevision:current};
  updateRouteImportMode();
 }catch(error){
  if(active())showRouteImportStatus(error instanceof TypeError?'暂时无法连接计算服务。':String(error.message||'无法读取勘测表'),true);
 }
};
routeImportApply.onclick=()=>{
 const draft=routeImportDraft();
 if(!draft)return;
 invalidKeys.delete('route_sections');
 routeImportDialog.close();
 applyEdit({...editor.model,route_sections:draft.rows});
 render();
 showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
 $(`[data-route-row="${draft.first}"][data-route-key="name"]`)?.focus();
};

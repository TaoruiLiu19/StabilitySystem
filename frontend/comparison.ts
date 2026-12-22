// 方案对比、基准模型选择与对比表导出。
type ComparisonReference={name:string;model:Model};
type ComparisonValue=number|string|null;
type ComparisonRow={key:string;label:string;unit:string;digits:number;baseline:ComparisonValue;current:ComparisonValue;
 baseline_note:string;current_note:string;delta:number|null};
type ComparisonResult={baseline_name:string;current_name:string;notices:string[];groups:{title:string;rows:ComparisonRow[]}[]};
const comparisonChoose=document.querySelector<HTMLButtonElement>('#comparison-choose')!;
const comparisonExample=document.querySelector<HTMLSelectElement>('#comparison-example')!;
const comparisonFile=document.querySelector<HTMLInputElement>('#comparison-file')!;
const comparisonExport=document.querySelector<HTMLButtonElement>('#comparison-export')!;
const comparisonContent=document.querySelector<HTMLElement>('#comparison-content')!;
const comparisonStatus=document.querySelector<HTMLElement>('#comparison-status')!;
let comparisonRequest=0;
let comparisonResult:ComparisonResult|null=null;
let comparisonLabels={baseline:'',current:''};

function setComparisonStatus(message='',error=false){
 comparisonStatus.textContent=message;
 comparisonStatus.classList.toggle('error',error);
}
function setComparisonBusy(busy:boolean){
 comparisonChoose.disabled=comparisonExample.disabled=comparisonExport.disabled=busy;
}
function clearComparison(){
 comparisonRequest++;
 comparisonResult=null;
 comparisonContent.replaceChildren();
 comparisonExample.value='';
 comparisonExport.hidden=true;
 setComparisonBusy(false);
 setComparisonStatus();
}
function comparisonRating(value:ComparisonValue):ComparisonValue{
 return value==='不满足'?'不合格':value==='待核'?'待核定':value==='满足'?'合格':value;
}
function comparisonLabel(row:ComparisonRow){
 return row.key==='failed'?'不合格项目':row.key==='pending'?'待核定项目':row.label;
}
function formatComparison(value:ComparisonValue,digits:number,signed=false){
 if(value===null)return '—';
 if(typeof value==='string')return esc(professionalText(value));
 const rounded=Number(value.toFixed(digits));
 return (signed&&rounded>0?'+':'')+rounded.toFixed(digits);
}
function exampleProjectName(value:string):string{
 return value==='教材例4-1 · 四托架与纵梁加强'?'算例 4-1 · 四托架与纵梁加强':value;
}
function comparisonPracticeTitle(input:Model):string {
 return examples.find(example=>example.name===input.training_case)?.lesson?.title||'';
}
function renderComparison(data:ComparisonResult,labels:{baseline:string;current:string}){
 const plan=(side:'baseline'|'current',heading:string)=>{
  const name=side==='baseline'?data.baseline_name:data.current_name;
  const label=labels[side];
  return `<div><small>${heading}</small><strong>${esc(name)}</strong>${label&&label!==name?`<small>${esc(label)}</small>`:''}</div>`;
 };
 const groups=data.groups.map(group=>{
  const rows=group.rows.map(row=>{
   const cell=(side:'baseline'|'current')=>{
    const value=row[side];
    const fail=value==='不满足'||value==='支承范围外'||value==='超过额定载荷'||value==='回路卸载并超载';
    return `<td${fail?' class="comparison-failure"':''}>${formatComparison(row.key==='verdict'?comparisonRating(value):value,row.digits)}${row[`${side}_note`]?`<small class="comparison-cell-note">${esc(row[`${side}_note`])}</small>`:''}</td>`;
   };
   return `<tr data-comparison-metric="${esc(row.key)}"><th scope="row">${esc(comparisonLabel(row))}${row.unit?` / ${esc(row.unit)}`:''}</th>${cell('baseline')}${cell('current')}<td>${formatComparison(row.delta,row.digits,true)}</td></tr>`;
  });
  return `<div class="comparison-table-wrap"><table class="comparison-table"><caption>${esc(group.title)}</caption><thead><tr><th scope="col">项目</th><th scope="col">基准</th><th scope="col">当前</th><th scope="col">变化</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
 });
 comparisonContent.innerHTML=`<div class="comparison-plans">${plan('baseline','基准方案')}${plan('current','当前方案')}</div>
  <p class="comparison-explanation">变化量为当前值减基准值，百分数之差按百分点读取。横线表示该项无有效结果或无可比差值。</p>
  ${data.notices.map(message=>`<p class="comparison-notice">${esc(message)}</p>`).join('')}${groups.join('')}`;
}
async function chooseComparison(load:()=>Promise<ComparisonReference|null>){
 if(!editor.resultModel||comparisonChoose.disabled)return;
 const snapshot=editor.resultModel, calculation=editor.revision, request=++comparisonRequest;
 const active=()=>request===comparisonRequest&&editor.revision===calculation;
 const source=comparisonPracticeTitle(snapshot)||editor.projectLocation?.name||'';
 const label=[source,editor.changed?'含未保存修改':''].filter(Boolean).join(' · ');
 setComparisonBusy(true);
 setComparisonStatus();
 try{
  const reference=await load();
  if(!reference||!active())return;
  setComparisonStatus('正在复算基准方案…');
  const response=await fetch('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({baseline:reference.model,current:snapshot})});
  const data=await response.json();
  if(!active())return;
  if(!response.ok)throw Error(friendlyError(data.error||'无法比较这两份方案。'));
  const displayName=(name:string,input:Model)=>name==='示例'?comparisonPracticeTitle(input)||name:name;
  comparisonResult={...data,baseline_name:displayName(data.baseline_name,reference.model),
   current_name:displayName(data.current_name,snapshot)};
  comparisonLabels={baseline:reference.name,current:label};
  renderComparison(comparisonResult,comparisonLabels);
  comparisonExport.hidden=false;
  setComparisonStatus();
 }catch(error){
  if(active())setComparisonStatus(error instanceof TypeError?'无法连接计算服务，请重试。':String(error.message||error),true);
 }finally{
  if(active())setComparisonBusy(false);
 }
}
comparisonChoose.onclick=()=>{
 const api=desktopProjects();
 if(!api?.choose_reference_model){comparisonFile.click();return}
 void chooseComparison(async()=>{
  const selected=await api.choose_reference_model();
  if(selected&&'error' in selected)throw Error(selected.error);
  return selected as ComparisonReference|null;
 });
};
comparisonFile.onchange=()=>{
 const file=comparisonFile.files?.[0];
 comparisonFile.value='';
 if(file)void chooseComparison(async()=>({name:file.name,model:JSON.parse((await file.text()).replace(/^\ufeff/,''))}));
};
comparisonExample.onchange=()=>{
 const example=examples.find(item=>item.name===comparisonExample.value);
 comparisonExample.value='';
 if(example)void chooseComparison(async()=>({name:example.lesson?.title||example.name,model:example.model}));
};
comparisonExport.onclick=async()=>{
 if(!comparisonResult||comparisonExport.disabled)return;
 const compared=comparisonResult, request=comparisonRequest;
 const csvValue=(value:ComparisonValue)=>{
  if(value===null)return '';
  if(typeof value==='number')return String(value);
  const literal=/^[\s\u0000-\u001f]*[=+\-@＝＋－＠]/.test(value)||/^[\t\r\n]/.test(value)?"'"+value:value;
  return '"'+literal.replace(/"/g,'""')+'"';
 };
 const rows:ComparisonValue[][]=[['基准方案',compared.baseline_name,comparisonLabels.baseline],
  ['当前方案',compared.current_name,comparisonLabels.current],['变化量为当前值减基准值，百分数之差按百分点读取。'],
  ...compared.notices.map(message=>[message]),['分组','项目','单位','基准','基准工况','当前','当前工况','变化']];
 for(const group of compared.groups)for(const row of group.rows)
  rows.push([group.title,comparisonLabel(row),row.unit,row.key==='verdict'?comparisonRating(row.baseline):row.baseline,row.baseline_note,row.key==='verdict'?comparisonRating(row.current):row.current,row.current_note,row.delta]);
 setComparisonBusy(true);
 try{
  const blob=new Blob(['\ufeff',rows.map(row=>row.map(csvValue).join(',')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});
  const status=await saveExport(blob,projectFileStem(editor.resultModel)+'-方案对比.csv');
  if(request===comparisonRequest)setComparisonStatus(status);
 }catch(error){
  if(request===comparisonRequest)setComparisonStatus('导出失败，'+String(error.message||error),true);
 }finally{
  if(request===comparisonRequest)setComparisonBusy(false);
 }
};

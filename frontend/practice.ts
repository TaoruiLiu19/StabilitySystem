const practiceDialog=document.querySelector<HTMLDialogElement>('#practice-dialog')!;
let practiceIndex=0, practiceError='';
function trainingModel(input:Model|null): boolean{
 return typeof input?.training_case==='string'&&!!input.training_case.trim();
}
function currentPractice(input:Model|null): PracticeExample|undefined{
 return examples.find(example=>example.name===input?.training_case);
}
function exampleTitle(example:PracticeExample):string{
 return example.lesson?.title||exampleProjectName(String(example.model.case_name||example.name));
}
function formatLessonValue(value:unknown,check:LessonCheck):string{
 if(typeof value==='boolean')return value?'满足':'未满足';
 if(typeof value==='string')return value;
 if(typeof value!=='number'||!Number.isFinite(value))return '未计算';
 const digits=check.digits??0;
 const number=value.toLocaleString('zh-CN',{minimumFractionDigits:digits,maximumFractionDigits:digits});
 return check.unit?number+' '+check.unit:number;
}
function lessonValues(lesson:Lesson, calculated?:Model):string{
 const rows=lesson.checks.map(check=>{
  const expected=formatLessonValue(check.value,check);
  let value:any=calculated;
  if(calculated)for(const key of check.path)value=value?.[key];
  if(typeof value==='number')value*=check.factor??1;
  const actual=formatLessonValue(value,check);
  return `<tr><th scope="row">${esc(check.label)}</th><td>${esc(expected)}</td>${
    calculated?`<td class="${actual===expected?'':'practice-difference'}">${esc(actual)}</td>`:''}</tr>`;
 }).join('');
 return `<table class="practice-values"><thead><tr><th scope="col">指标</th><th scope="col">原案例</th>${
  calculated?'<th scope="col">本次计算</th>':''}</tr></thead><tbody>${rows}</tbody></table>`;
}
function renderPracticeNotice(){
 const active=trainingModel(editor.model), example=currentPractice(editor.model);
 $('#practice-notice').hidden=!active;
 $('#practice-notice-title').textContent=example?exampleTitle(example):String(editor.model.case_name||'练习模型');
 $('#practice-input-help').hidden=!example;
}
function renderPracticeResult(calculated:Model){
 const active=trainingModel(editor.resultModel), lesson=currentPractice(editor.resultModel)?.lesson;
 $('#practice-result').open=false;
 $('#practice-result').hidden=!active;
 $('#practice-result-help').hidden=!lesson;
 $('#practice-result-note').textContent=lesson?.title||'本次计算基于练习模型。';
 $('#practice-result-values').innerHTML=lesson?lessonValues(lesson,calculated):'';
}
function renderPracticeDetail(){
 const item=examples[practiceIndex], lesson=item?.lesson;
 $('#practice-load').disabled=!item;
 $('#practice-list').querySelectorAll('button[data-practice]').forEach(button=>{
  button.setAttribute('aria-pressed',String(Number(button.dataset.practice)===practiceIndex));
 });
 const detail=$('#practice-detail');
 if(!item){
  detail.textContent=practiceError||'正在读取练习案例…';
 }else if(!lesson){
  detail.innerHTML=`<h3>${esc(exampleTitle(item))}</h3><p>载入后可按填写步骤查看参数、计算和出图。</p>`;
 }else{
  const preview=lesson.preview;
  const summary=preview?`<section class="practice-preview" data-state="${esc(preview.state)}">
    <strong>预期综合判定 · ${esc(preview.state)}</strong><b>${esc(preview.topic)}</b>
    <p>${esc(professionalText(preview.reason))}</p></section>`:'';
  detail.innerHTML=`<h3>${esc(lesson.title)}</h3>${summary}<p>${esc(professionalText(lesson.intro))}</p>
    <h4>操作步骤</h4><ol>${lesson.steps.map(step=>`<li>${esc(professionalText(step))}</li>`).join('')}</ol>
    <h4>结果对照</h4>${lessonValues(lesson)}
    <p class="practice-basis">方法来源 · ${esc(professionalText(lesson.basis))}</p>`;
 }
 detail.scrollTop=0;
}
function renderPractice(){
 const groups=new Map<string, string[]>();
 const ordered=Array.from(examples.entries()).sort(([,a],[,b])=>
  Number(b.lesson?.preview?.state==='满足')-Number(a.lesson?.preview?.state==='满足'));
 for(const [index,item] of ordered){
  const category=item.lesson?.category||'其他练习';
  if(!groups.has(category))groups.set(category,[]);
  const state=item.lesson?.preview?.state;
  const badge=state?`<small data-state="${esc(state)}">${esc(state)}</small>`:'';
  groups.get(category)!.push(`<button type="button" data-practice="${index}" aria-pressed="false">${esc(exampleTitle(item))}${badge}</button>`);
 }
 $('#practice-list').innerHTML=[...groups].map(([category,items])=>`<h3>${esc(category)}</h3>${items.join('')}`).join('');
 renderPracticeDetail();
}
function openPractice(){
 if(editor.projectBusy||practiceDialog.open)return;
 const selected=examples.findIndex(example=>example.name===editor.model.training_case);
 if(selected>=0)practiceIndex=selected;
 renderPractice();
 practiceDialog.showModal();
 $('#practice-list [data-practice="'+practiceIndex+'"]')?.focus();
}
$('#open-practice').onclick=openPractice;
$('#practice-input-help').onclick=openPractice;
$('#practice-result-help').onclick=openPractice;
$('#practice-list').onclick=event=>{
 const button=(event.target as HTMLElement).closest<HTMLButtonElement>('[data-practice]');
 if(!button)return;
 practiceIndex=Number(button.dataset.practice);
 renderPracticeDetail();
};
$('#practice-load').onclick=()=>projectAction(async()=>{
 const item=examples[practiceIndex];
 if(!item||!practiceDialog.open)return;
 practiceDialog.close();
 if(!await confirmProjectChange('载入练习')){
  practiceDialog.showModal();
  $('#practice-load').focus();
  return;
 }
 await desktopProjects()?.clear_project();
 displayProject({...structuredClone(item.model),training_case:item.name},null);
 $('#field-case_name')?.focus();
});

function loadExamples() {
  fetch('/api/examples').then(async response=>{
   const data=await response.json();
   if(!response.ok||!Array.isArray(data)||!data.length)throw Error(data.error||'未找到练习案例，请检查项目文件是否齐全。');
   examples=data;
   comparisonExample.append(...examples.map(example=>{
    const state=example.lesson?.preview?.state;
    return new Option((example.lesson?.title||example.name)+(state?' · 预期'+state:''),example.name);
   }));
   comparisonExample.hidden=false;
   renderPracticeNotice();
   if(practiceDialog.open)renderPractice();
   if(editor.resultModel&&editor.result?.results&&!$('#results-page').hidden)renderPracticeResult(editor.result.results);
  }).catch(error=>{
   practiceError=error instanceof TypeError?'无法读取练习案例。':String(error.message);
   if(practiceDialog.open)renderPractice();
  });
}

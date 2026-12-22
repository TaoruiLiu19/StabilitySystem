const resultTabs = Array.from(document.querySelectorAll<HTMLButtonElement>('#result-tabs [data-result-tab]'));
const openedResultPanels = new Set<ResultPanel>();
function openResultPanel(panel: ResultPanel, drawing?: DrawingSelection & {kind: DrawingKind}){
 if(!editor.resultModel)return;
 const activeTab=resultTabs.find(tab=>tab.dataset.resultTab===panel && !tab.hidden);
 if(!activeTab)return;
 for(const tab of resultTabs){
  const active=tab===activeTab;
  tab.setAttribute('aria-selected',String(active));
  tab.tabIndex=active?0:-1;
  document.getElementById(tab.getAttribute('aria-controls')!)!.hidden=!active;
 }
 const firstVisit=!openedResultPanels.has(panel);
 openedResultPanels.add(panel);
 if(panel==='drawings')requestAnimationFrame(fitDrawingArea);
 if(panel==='drawings'&&(firstVisit||drawing))void showDrawing(drawing?.kind??'support',editor.resultModel,drawingCache.token,drawing);
 if(panel==='engineering'&&firstVisit)renderEngineering(editor.resultModel,editor.revision,editor.result.results.structural);
 if(panel==='process'&&firstVisit)renderProcess(editor.result.steps,editor.result.results.calculation_basis);
 window.scrollTo(0,0);
 activeTab.focus({preventScroll:true});
}
for(const tab of resultTabs)tab.addEventListener('click',()=>openResultPanel(tab.dataset.resultTab as ResultPanel));
$('#result-tabs').addEventListener('keydown',(event:KeyboardEvent)=>{
 const tabs=resultTabs.filter(tab=>!tab.hidden);
 const current=tabs.indexOf(event.target as HTMLButtonElement);
 const offset=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:0;
 if(current<0||(!offset&&event.key!=='Home'&&event.key!=='End'))return;
 event.preventDefault();
 const index=offset?(current+offset+tabs.length)%tabs.length:event.key==='Home'?0:tabs.length-1;
 openResultPanel(tabs[index].dataset.resultTab as ResultPanel);
});
async function run(){
 const button=$('#calculate');
 if(button.disabled)return;
 editor.nextNavigation();
 commitAxleCount();
 syncDerivedStandard();
 inputIssuesRequested=true;
 const issues=collectInputIssues();
 if(issues.length){paintInputIssues(issues,true);return}
 paintInputIssues([]);
 const current=editor.beginCalculation(), snapshot=calculationInput(structuredClone(editor.model));
 clearDrawings();
 button.disabled=true;
 $('#input-error').hidden=true;
 button.textContent='检查输入…';
 try{
  const preflight=await semanticInputIssues(snapshot);
  if(current!==editor.revision)return;
  if(preflight.length){paintInputIssues(preflight,true);return}
  button.textContent='计算中…';
  const response=await WorkbenchApi.post('/api/calculate-presentation', snapshot);
  const data=await response.json();
  if(current!==editor.revision)return;
  if(!response.ok)throw Error(friendlyError(data.error||'计算失败'));
  inputIssuesRequested=false;
  if(!editor.acceptCalculation(current, snapshot, data))return;
  showResult();
  prepareDrawings();
  $('#result-project-name').textContent=[exampleProjectName(snapshot.case_name||'未命名项目'),snapshot.vehicle_name].filter(Boolean).join(' · ');
  $('#result-tab-engineering').hidden=!data.results.structural;
  $('#input-page').hidden=true;
  $('#results-page').hidden=false;
  document.body.classList.add('results-mode');
  openResultPanel('overview');
 }catch(err){
  if(current!==editor.revision)return;
  const message=String(err.message);
  let index=/第 \d+ 路段|路段工况/.test(message)?7:fields.findIndex(group=>group.fields.some(field=>message.includes(field[1])));
  if(index<0 && /纵列/.test(message))index=2;
  if(/组合重心位于支承|手工编点/.test(message))index=3;
  if(index<0 && /编点|悬架布置|合力点|合力位置|轴数/.test(message))index=3;
  if(index<0 && /货物支点|货物重心|受力计算|液压回路支承/.test(message))index=4;
  if(index<0 && /风力|地面粗糙度/.test(message))index=6;
  if(index<0 && /口径/.test(message))index=7;
  if(index>=0){
   const target=visibleFields(fields[index]).find(field=>message.includes(field[1]));
   const fallback=index===3?(explicitLayout()?'suspension_grid':editor.model.manual?'mp_xA':'xg_mm'):
     visibleFields(fields[index])[0]?.[0];
   paintInputIssues([{page:index,key:target?.[0]??fallback??'',label:target?.[1]??fields[index].title,message}],true);
   return;
  }
  $('#input-error').textContent='无法完成计算：'+message;
  $('#input-error').hidden=false;
  window.scrollTo(0,0);
 }finally{
  button.disabled=false;
  button.innerHTML='开始计算 <span>→</span>';
 }
}

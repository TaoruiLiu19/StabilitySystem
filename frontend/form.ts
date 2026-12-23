function navigation(active?: number): string {
 const pages=availablePages();
 return pages.map((value,i)=>`<button type="button" class="${value===active?'active':''}" aria-current="${value===active?'step':'false'}" data-page="${value}"><span>${String(i+1).padStart(2,'0')}</span>${fields[value].title}</button>`).join('');
}
function updateStepStates(){
 const steps=document.querySelectorAll<HTMLButtonElement>('#nav [data-page]');
 let done=0;
 steps.forEach(el=>{
  const group=fields[Number(el.dataset.page)];
  const count=missingOf(group).length;
  const disabled=group===fields[4]&&!editor.model.beam_enabled;
  const complete=!disabled&&!count&&visibleFields(group).some(f=>editor.model[f[0]]!==undefined);
  el.classList.toggle('optional',disabled);
  if(complete)done++;
  el.classList.toggle('complete',complete);
  el.title=group.title+' · '+(disabled?'未启用':count?'待检查 '+count+' 项':'已填写');
 });
 $('#nav-total').textContent='已填 '+done+' 组';
 $('#nav-total').title='仅统计启用的参数组，填写完成不表示校核通过';
}
function showGuide(show:boolean){
 $('#guide-toggle').setAttribute('aria-expanded',String(show));
 $('#guide-panel').classList.toggle('is-open',show);
}
function groupDescription(i: number): string {return explicitLayout()&&i===3?'按实际油路标出每个悬架所属的回路。':explicitLayout()&&i===7?'填写当前工况的纵横坡，可另行录入多个路段。':fields[i].desc}
function beamCoordinateTool(group: Group): string {
 if(group!==fields[4]||editor.model.beam_enabled!==true)return '';
 return '<div class="beam-coordinate-tool field wide"><span>原资料以货物重心或车组中点为起点时，可先换算托架位置。</span><button class="button secondary" type="button" data-open-support-conversion>换算托架坐标</button></div>';
}
const profileStatusFields=['n','m2_t','a_m','column_count','b_m','d_m','H0_m','H2_m','tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve'];
function vehicleReferenceHTML(early:boolean):string{
 const statusKey=editor.model.vehicle_reference_kind;
 const category=statusKey==='legacy_reference'?'旧库车型参考':statusKey==='personal'?'我的实车配置':
   statusKey==='project_file'?'工程车型参考':'未选择车型';
 const vehicle=String(editor.model.vehicle_name??'').trim();
 const source=String(editor.model.case_vehicle_source??'').trim();
 const isFilled=(key:string)=>String(editor.model[key]??'').trim()!=='';
 const present=profileStatusFields.filter(isFilled);
 const needed=['n','m2_t','a_m','d_m','H2_m','H0_m'].filter(key=>!isFilled(key));
 const note=vehicle||statusKey?
   `<p>已填：${esc(present.map(k=>fieldNames[k]||k).join('、')||'暂无')}。</p>
    <p>${needed.length?'仍缺：'+esc(needed.map(k=>fieldNames[k]||k).join('、'))+'。':'车辆基础项已填，其他项目见计算前检查。'}</p>`:
   '<p>可先套用旧库车型参考或我的实车配置，也可稍后手填。</p>';
 return `<section class="field wide vehicle-reference" data-vehicle-reference="${early?'early':'profile'}">
  <header><strong>${esc(vehicle||'先选车型或车组')}</strong><span>${esc(category)}</span>
   <button type="button" class="button secondary" data-open-vehicles>${vehicle?'查看或切换':'选择车型或车组'}</button></header>
  ${source?`<p>资料来源：${esc(source)}</p>`:''}${note}</section>`;
}
function updateVehicleReferences(){
 document.querySelectorAll<HTMLElement>('[data-vehicle-reference]').forEach(node=>{
  node.outerHTML=vehicleReferenceHTML(node.dataset.vehicleReference==='early');
 });
}
function groupInputHTML(group:Group,visible:Field[]):string {
 if(group===fields[2])return vehicleReferenceHTML(false)+visible.map(fieldHTML).join('');
 if(group!==fields[0])return beamCoordinateTool(group)+visible.map(fieldHTML).join('');
 const open=caseDocumentFields.some(([key])=>invalidKeys.has(key))||(!overviewMode&&matchMedia('(min-height:810px) and (min-width:1150px)').matches);
 return vehicleReferenceHTML(true)+visible.filter(([key])=>!caseDocumentKeys.has(key)).map(fieldHTML).join('')+
  `<details class="case-documents field wide" ${open?'open':''}><summary>方案与资料出处 <small>选填</small></summary>
   <div class="case-document-fields">${caseDocumentFields.map(fieldHTML).join('')}</div></details>`;
}
const SCHEMATIC_PAGES = new Set([1,2,4,5]);
function schematicProblems(): Set<string>{
 const problems=new Set<string>();
 if(overviewMode)return problems;
 for(const field of visibleFields(fields[page])){
  if(fieldProblem(field))problems.add(field[0]);
 }
 return problems;
}
function syncSchematicFocus(){
 const host=$('#page-schematic'); if(!host)return;
 const active=document.activeElement as HTMLElement|null;
 const key=active&&active.dataset?active.dataset.key:undefined;
 host.querySelectorAll('.sch-part.is-focus').forEach((el:any)=>el.classList.remove('is-focus'));
 if(!key)return;
 host.querySelectorAll(`.sch-part[data-sch-field="${key}"]`).forEach((el:any)=>el.classList.add('is-focus'));
}
function updateSchematic(){
 const host=$('#page-schematic'); if(!host)return;
 const art=$('#transport-art');
 const show=!overviewMode&&SCHEMATIC_PAGES.has(page);
 if(art)art.style.display=show?'none':'';
 host.hidden=!show;
 const workspace=document.querySelector('.input-workspace');
 if(workspace)workspace.classList.toggle('has-schematic',show);
 if(!show){host.innerHTML='';return}
 host.innerHTML='<div class="sch-cap"><span>本页示意</span><em>点标注定位参数</em></div>'+renderSchematic(page,editor.model,schematicProblems());
 syncSchematicFocus();
}
function renderOverview(){
  $('#form').classList.add('overview');
  $('#form').innerHTML=fields.map((group,i)=>{
    const visible=visibleFields(group);
    if(!visible.length)return '';
    return `<section class="overview-group" id="group-${i}"><div class="overview-group-head"><span class="overview-group-no">${String(i+1).padStart(2,'0')}</span><div><h3>${esc(group.title)}</h3><p>${esc(groupDescription(i))}</p></div></div><div class="overview-fields">${groupInputHTML(group,visible)}</div></section>`;
  }).join('');
  $('#step-label').textContent='分组总览';$('#step-title').textContent='全部参数';$('#step-desc').textContent='点击左侧步骤可直接定位到对应参数组。';
  $('#guide-title').textContent='总览填写';$('#guide-text').textContent='所有参数集中在一屏。点击「开始计算」时会逐组校验，如有遗漏将自动定位到对应分组。';
  $('#guide-req-title').textContent='填写提示';$('#guide-list').innerHTML='<li>数值项请按车辆与货物资料逐项填写。</li><li>相关计算关闭时，其下属参数无需填写。</li>';
  $('#guide-next').textContent='可随时切回分步模式，获得逐步填写指引。';
  $('#progress').style.width='100%';$('#counter').textContent=`共 ${availablePages().length} 组`;
  $('#nav').innerHTML=navigation(0);updateStepStates();
  $('#form').dispatchEvent(new Event('scroll'));
  $('.form-footer').hidden=true;$('#page-error').hidden=true;
  updateSchematic();
}
const incompleteNumber='数字未输入完整';
function render(){
  renderInputs();
  // A number control sanitizes an invalid saved value to an empty display.
  // Do not show an inherited rating while the field still needs correction.
  for(const input of Array.from(document.querySelectorAll<HTMLInputElement>('#form input[type=number]'))){
    if(input.defaultValue!==incompleteNumber)continue;
    const fallback=input.placeholder;
    input.placeholder=incompleteNumber;
    // The sanitized control is already empty, so deletion emits no native input.
    const clear=(event:KeyboardEvent)=>{
      if(!['Backspace','Delete'].includes(event.key)||event.isComposing||input.value||input.validity.badInput)return;
      event.preventDefault();
      input.dispatchEvent(new Event('input',{bubbles:true}));
    };
    input.addEventListener('keydown',clear);
    input.addEventListener('input',()=>{
      input.removeEventListener('keydown',clear);
      input.placeholder=fallback;
    },{once:true});
  }
}
function renderInputs(){
  showGuide(false);
  $('#input-page').dataset.page=overviewMode?'all':String(page);
  $('#pick-vehicle').hidden=overviewMode||![0,2].includes(page);
  if($('#form').dataset.step!==$('#input-page').dataset.page)$('#form').scrollTop=0;
  $('#form').dataset.step=$('#input-page').dataset.page;
  $('#step-check-status').textContent='';
  renderPracticeNotice();
  scheduleCheck();
  if(overviewMode){$('#current-project').textContent=exampleProjectName(editor.model.case_name||'未命名项目');renderOverview();return}
  const pages=availablePages(), step=pages.indexOf(page)+1, next=pages[step];
  const group=fields[page]; $('#form').classList.remove('overview'); $('.form-footer').hidden=false;
  $('#current-project').textContent=exampleProjectName(editor.model.case_name||'未命名项目'); $('#progress').style.width=(step/pages.length*100)+'%';$('#nav').innerHTML=navigation(page);updateStepStates();$('#step-label').textContent='步骤 '+String(step).padStart(2,'0');$('#step-title').textContent=explicitLayout()&&page===7?'道路坡度':group.title;$('#step-desc').textContent=groupDescription(page);$('#guide-title').textContent=guidance[page][0];$('#guide-text').textContent=explicitLayout()&&page===3?'向车辆操作人员确认回路；停用悬架不分配荷载。':guidance[page][1];const visible=visibleFields(group),required=visible.filter(isRequired);$('#guide-req-title').textContent='本页必填 '+required.length+' 项（含单位）';updateGuide();$('#guide-next').textContent=next===undefined?'确认参数后开始计算。':'下一步：'+fields[next].title+'。';$('#counter').textContent=`${step} / ${pages.length}`;
$('#form').innerHTML=groupInputHTML(group,visible);$('#form').insertAdjacentHTML('beforeend',pageHint(group,visible.length));updateBeamReference();$('#prev').disabled=step===1;$('#next').textContent=next===undefined?'开始计算 →':'下一步 →';updateSchematic();}
function markGroup(index:string){
 document.querySelectorAll<HTMLButtonElement>('#nav button').forEach(el=>{
  const current=el.dataset.page===index;
  el.classList.toggle('active',current);
  el.setAttribute('aria-current',current?'step':'false');
 });
}

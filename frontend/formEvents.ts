function bindFormEvents(editor:WorkbenchSession) {
$('#input-checklist-list').onclick=(e:MouseEvent)=>{
 const entry=(e.target as Element).closest<HTMLButtonElement>('[data-issue-page]');
 if(!entry)return;
 ($('#input-checklist') as HTMLDetailsElement).open=false;
 openInputPage(Number(entry.dataset.issuePage),entry.dataset.issueKey);
};
$('#guide-list').onclick=e=>{const b=(e.target as HTMLElement).closest('[data-guide-field]') as HTMLElement|null;if(b){showGuide(false);focusInvalidField(b.dataset.guideField!)}};
$('#pick-vehicle').onclick=()=>openLibrary('vehicle');
$('#guide-toggle').onclick=()=>showGuide(!$('#guide-panel').classList.contains('is-open'));
$('#close-guide').onclick=()=>{showGuide(false);$('#guide-toggle').focus()};
document.addEventListener('click',event=>{
 if(!(event.target as Element).closest('#guide-toggle,#guide-panel'))showGuide(false);
});
document.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&$('#guide-panel').classList.contains('is-open'))$('#close-guide').click();
});
$('#toggle-view').onclick=()=>{editor.nextNavigation();overviewMode=!overviewMode;invalidKeys=new Set();$('#page-error').hidden=true;$('#toggle-view').textContent=overviewMode?'分步视图':'分组总览';render()};
$('#form').addEventListener('focusin',()=>syncSchematicFocus());
$('#form').addEventListener('focusout',()=>syncSchematicFocus());
$('#page-schematic').onclick=(e:MouseEvent)=>{
 const target=(e.target as Element).closest?.('[data-sch-field]');
 if(!target)return;
 const wrapper=$(`#form [data-field="${target.getAttribute('data-sch-field')}"]`);
 if(!wrapper)return;
 wrapper.scrollIntoView({block:'center'});
 const input=wrapper.querySelector('input,select,textarea') as HTMLElement|null;
 if(input)input.focus({preventScroll:true});
};
$('#form').addEventListener('scroll',()=>{
 if(!overviewMode)return;
 const form=$('#form');
 const top=form.getBoundingClientRect().top;
 const groups=Array.from(form.querySelectorAll('.overview-group')) as HTMLElement[];
 const atEnd=form.scrollTop+form.clientHeight>=form.scrollHeight-1;
 const selected=atEnd?groups[groups.length-1]:groups.find(el=>el.getBoundingClientRect().bottom>top+12);
 if(selected)markGroup(selected.id.slice(6));
},{passive:true});
$('#nav').onclick=e=>{
 const button=e.target.closest('[data-page]');
 if(!button)return;
 if(overviewMode){
  const group=$('#group-'+button.dataset.page);
  group?.scrollIntoView({block:'start'});
  markGroup(button.dataset.page);
  return;
 }
 void openInputPage(Number(button.dataset.page));
};
const twinGapKeys=['twin_left_track_m','twin_clear_gap_m','twin_right_track_m'];
$('#form').oninput=e=>{
 const next:Model={...editor.model};
 let key=e.target.dataset.key;
 // Number controls report "" for both a deliberate clear and unfinished
 // exponent/sign input. Keep the latter invalid across renders and drafts.
 const valueText=e.target.validity?.badInput && key!=='n' && key!=='n1'
   ?incompleteNumber:e.target.value;
 if(e.target.dataset.beamZone!==undefined){
  key='beam_reinforcements';
  const rows=[...beamZoneRows()], i=Number(e.target.dataset.beamZone);
  rows[i]={...rows[i],[e.target.dataset.zoneKey]:valueText};
  setBeamZoneRows(next,rows);
 }else if(e.target.dataset.routeRow!==undefined){
  key='route_sections';
  const rows=[...routeRows()], i=Number(e.target.dataset.routeRow);
  rows[i]={...rows[i],[e.target.dataset.routeKey]:e.target.value};
  next[key]=rows;
 }else if(e.target.dataset.circuitRating!==undefined){
  key='circuit_suspension_limits_kN';
  const value=next[key];
  const ratings=value&&typeof value==='object'&&!Array.isArray(value)?value:{};
  next[key]={...ratings,[e.target.dataset.circuitRating]:valueText};
 }else if(e.target.dataset.spring!==undefined){
  key='circuit_springs';
  const group=e.target.dataset.spring,property=e.target.dataset.property;
  const current=next[key]||{};
  next[key]={...current,[group]:{...current[group],[property]:valueText}};
 }else if(e.target.dataset.stopPropertyRow!==undefined){
  key='collapse_stop_properties';
  const rows=[...next[key]], index=Number(e.target.dataset.stopPropertyRow);
  const property=e.target.dataset.stopPropertyKey;
  if(property==='position'){
   const [axle,column]=e.target.value.split(':').map(Number);
   rows[index]={...rows[index],axle:axle||0,column:column||0};
  }else rows[index]={...rows[index],[property]:valueText};
  next[key]=rows;
 }else if(e.target.dataset.stopStation!==undefined){
  key='collapse_stop_grid';
  const n=Number(next.n), columns=columnCount(), station=Number(e.target.dataset.stopStation), column=Number(e.target.dataset.column);
  const current=Array.isArray(next[key])?next[key]:[];
  const rows=Array.from({length:n},(_,i)=>Array.isArray(current[i])&&current[i].length===columns?[...current[i]]:Array(columns).fill(null));
  rows[station][column]=String(e.target.value).trim();
  next[key]=rows;
 }else if(e.target.dataset.station!==undefined||e.target.dataset.suspensionRow!==undefined){
  const size=layoutSize();
  const assignment=e.target.value;
  if(!size||!assignment)return;
  key='suspension_grid';
  const {axles,columns}=size, batch=e.target.dataset.suspensionRow!==undefined;
  const station=Number(batch?e.target.dataset.suspensionRow:e.target.dataset.station);
  const current=Array.isArray(next[key])?next[key]:[];
  const rows=Array.from({length:axles},(_,i)=>typeof current[i]==='string'?current[i].slice(0,columns).padEnd(columns,'?'):'?'.repeat(columns));
  if(batch)rows[station]=assignment.repeat(columns);
  else{
   const column=Number(e.target.dataset.column), row=rows[station];
   rows[station]=row.slice(0,column)+assignment+row.slice(column+1);
  }
  next[key]=rows;
  document.querySelectorAll<HTMLSelectElement>(`[data-station="${station}"]`).forEach(select=>{
   const state=suspensionState(rows[station][Number(select.dataset.column)]);
   select.value=state;
   select.dataset.suspensionState=state;
  });
  if(batch)e.target.value='';
 }else{
  if(!key)return;
  const previous=next[key];
  // Refuse the transition before resizing the grid or discarding any stops.
  if(next.twin_trailer_enabled&&(key==='column_count'||key==='circuit_count')&&
     e.target.value!==twinLayout[key]){
    e.target.value=previous;
    paintProjectState('横向拼车需要四纵列、六回路。请先关闭横向拼车，再调整布置。',true);
    return;
  }
  next[key]=['manual','acc_on','beam_enabled','explicit_layout','collapse_enabled','route_loads_enabled','trailer_outline_enabled','twin_trailer_enabled'].includes(key)?e.target.value==='true':valueText;
  if(key==='twin_trailer_enabled'&&next[key]===true){
    // On an explicit mode change use the three visible, valid spacings.
    // Opening a contradictory saved twin model still goes through the solver check.
    const gaps=columnGaps(next.column_gaps_m);
    if(gaps.length===3&&gaps.every(v=>Number.isFinite(v)&&v>0))
      twinGapKeys.forEach((name,i)=>next[name]=gaps[i]);
    Object.assign(next,twinLayout); next.explicit_layout=true;
    if(!next.hydraulic_interconnects)next.hydraulic_interconnects='';
    alignLayoutRows(next);
  }
  // Only an explicit geometry edit supersedes a legacy redundant measurement.
  if(next.twin_trailer_enabled&&twinGapKeys.includes(key)){
    const gaps=twinGapKeys.map(k=>next[k]);
    if(gaps.every(v=>Number.isFinite(Number(v))&&Number(v)>0))
      next.column_gaps_m=gaps.join('，');
  }
  if(key==='circuit_count'&&next[key]==='6回路'){next.column_count='4纵列';next.explicit_layout=true;alignLayoutRows(next);}
  if(key==='n'&&Number(previous)!==Number(next.n))editor.axleCountPending=true;
  if(key==='column_count'&&previous!==next[key]){
    alignLayoutRows(next);
    const prevColumns=Number(String(previous??'').replace(/[^0-9]/g,''));
    if(next.column_count==='2纵列'&&prevColumns>2)next.explicit_layout=true;
  }
  if(key==='collapse_gap_mm')document.querySelectorAll<HTMLInputElement>('[data-stop-station]').forEach(input=>input.placeholder=e.target.value||'—');
 }
 // A previously ignored placeholder must not become a hidden invalid
 // required field when switching from an explicit grid to standard support.
 if(!standardInput(editor.model)&&standardInput(next)&&next.n1!=null)
   next.n1=importedDecimal(next.n1)??'';
 syncDerivedStandard(next);
 if(!standardInput(next)&&next.route_loads_enabled&&!windMethods.includes(next.route_wind_mode))
   next.route_wind_mode=pendingWind;
 applyEdit(next);
 if(key==='suspension_grid'){
  $('#suspension-counts').innerHTML=suspensionCountsHTML();
  const stopGrid=$('[data-field="collapse_stop_grid"]');
  if(stopGrid)stopGrid.outerHTML=mechanicalStopGridHTML('逐悬架限位下沉量');
  const stopProperties=$('[data-field="collapse_stop_properties"]');
  if(stopProperties)stopProperties.outerHTML=stopPropertiesHTML('分位置填写限位参数');
 }
 const derived=$('#field-n2') as HTMLInputElement|null;
 if(derived&&!explicitLayout())derived.value=String(editor.model.n2??'');

 $('#step-check-status').textContent='';
 const layoutPreview=$('#layout-preview');
 if(layoutPreview){layoutPreview.hidden=true;$('#layout-check-status').textContent=''}
 const visible=visibleFields(fields[page]);
 for(const field of visible){
  const changedField=field[0];
  if(invalidKeys.has(changedField)&&!fieldProblem(field)){
   invalidKeys.delete(changedField);
   $(`[data-field="${changedField}"]`)?.classList.remove('invalid');
  }
 }
 showPageError(visible.filter(f=>invalidKeys.has(f[0])));
 if(key==='case_name')$('#current-project').textContent=e.target.value||'未命名项目';
 updateVehicleReferences();
 if(['manual','acc_on','beam_enabled','column_count','explicit_layout','collapse_enabled','route_loads_enabled','route_wind_mode','circuit_count','trailer_outline_enabled','twin_trailer_enabled'].includes(key))render();
 else {if(!overviewMode)updateGuide();updateBeamReference();updateSchematic()}
};
$('#form').onclick=e=>{
 if(e.target.closest('[data-open-vehicles]')){openLibrary('vehicle');return}
 const next:Model={...editor.model};
 if(e.target.closest('[data-reset-standard-offset]')){
  if(standardInput(editor.model)){delete next.yg_mm;invalidKeys.delete('yg_mm');applyEdit(next);render();$('#field-yg_mm')?.focus()}
  return;
 }
 const addStop=e.target.closest('[data-add-stop-property]'), removeStop=e.target.closest('[data-remove-stop-property]');
 const clearStops=e.target.closest('[data-reset-stop-properties]');
 if(addStop||removeStop||clearStops){
  const key='collapse_stop_properties';
  const rows=Array.isArray(editor.model[key])?[...editor.model[key]]:[];
  if(addStop)rows.push({});
  else if(removeStop)rows.splice(Number(removeStop.dataset.removeStopProperty),1);
  next[key]=clearStops?[]:rows;
  invalidKeys.delete(key);
  applyEdit(next);render();
  $('[data-field="collapse_stop_properties"]').open=true;
  if(addStop)$(`[data-stop-property-row="${rows.length-1}"][data-stop-property-key="position"]`)?.focus();
  else $('[data-add-stop-property]')?.focus();
  return;
 }
 if(e.target.closest('[data-reset-circuit-ratings]')){
  delete next.circuit_suspension_limits_kN;
  invalidKeys.delete('circuit_suspension_limits_kN');
  applyEdit(next);render();
  $('#field-circuit_suspension_limits_kN')?.focus();
  return;
 }
 if(e.target.closest('[data-route-import]')){
  openRouteImport();
  return;
 }
 if(e.target.closest('[data-open-support-conversion]')){
  openSupportConversion();
  return;
 }
 if(e.target.closest('[data-check-layout]')){
  const request=editor.nextNavigation();
  if(validatePage())void verifyLayout(request,true);
  return;
 }
 const addZone=e.target.closest('[data-zone-add]'),removeZone=e.target.closest('[data-zone-remove]');
 if(addZone||removeZone){
  const rows=[...beamZoneRows()];
  if(addZone)rows.push({start_m:'',end_m:'',added_ei_kNm2:''});
  else rows.splice(Number(removeZone.dataset.zoneRemove),1);
  setBeamZoneRows(next,rows);
  applyEdit(next);
  if(!beamZoneProblem())invalidKeys.delete('beam_reinforcements');
  render();
  showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
  (addZone?$(`[data-beam-zone="${rows.length-1}"][data-zone-key="start_m"]`):$('#field-beam_reinforcements'))?.focus();
  return;
 }
 const add=e.target.closest('[data-route-add]'), remove=e.target.closest('[data-route-remove]');
 if(!add&&!remove)return;
 const rows=[...routeRows()];
 if(add)rows.push({name:'',longitudinal_pct:'',cross_pct:''});
 else rows.splice(Number(remove.dataset.routeRemove),1);
 next.route_sections=rows;
 invalidKeys.delete('route_sections');
 applyEdit(next);render();
 showPageError(visibleFields(fields[page]).filter(f=>invalidKeys.has(f[0])));
 if(add)$(`[data-route-row="${rows.length-1}"][data-route-key="name"]`)?.focus();
 else $('#field-route_sections')?.focus();
};
$('#form').onchange=e=>{
 if(e.target.dataset.key!=='n'||!editor.axleCountPending)return;
 commitAxleCount();
 if(overviewMode&&explicitLayout())render();
};
$('#prev').onclick=()=>{const previous=availablePages().filter(i=>i<page).pop();if(previous!==undefined)void openInputPage(previous)};
$('#next').onclick=()=>{
 const next=availablePages().find(i=>i>page);
 if(next!==undefined)openInputPage(next);
 else void run();
};
}
bindFormEvents(editor);

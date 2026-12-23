function showResult(){
 $('#review-export').disabled=false;
 $('#review-export-status').textContent='';
 const r=editor.result.results;
 renderPracticeResult(r);
 if(r.hydraulic){showHydraulicResult(r);return}
 const state=assessmentStyle(r.assessment.state);
 let metric=(label,key,unit)=>`<div class="metric" data-result-key="${esc(key)}">${label}<strong>${typeof r[key]==='number'?r[key].toFixed(2):'—'} ${unit}</strong></div>`;setVerdict(r.assessment);$('#result').innerHTML=`${assessmentHTML(r.assessment)}<div class="result-level ${state}"><small>稳定性评价</small><br><strong>${esc(r.level==='不足'?'稳定性不足':(r.level||'—')+' 级')}</strong><p>${esc(professionalText(r.level_desc))}</p></div>${r.lateral_ok===false?'<div class="warnings"><strong>当前道路横坡未满足计算条件，请检查运输条件并复核方案。</strong></div>':''}<div class="metrics">${metric('允许横坡','ak_deg','°')}${metric('允许横倾角','psik_deg','°')}${metric('给定横坡下实际ψ','actual_psi_deg','°')}${metric('β1','beta1_deg','°')}${metric('β2','beta2_deg','°')}${metric('组合重心高度','H_mm','mm')}${metric('几何稳定角','phi_deg','°')}${metric('塌点临界重心高度','Hp_mm','mm')}${metric('塌点后倾斜角','theta_deg','°')}</div>${r.beta_calibration_note?`<p class="axle-load-note">横坡倾角标定：${esc(professionalText(r.beta_calibration_note))}（口径：${esc(professionalText(r.lateral_beta_mode||'—'))}）</p>`:''}${r.actual_lateral?`<p class="axle-load-note">给定横坡下：α=${r.actual_lateral.alpha_deg?.toFixed(3)??'—'}°，β1=${r.actual_lateral.beta1_deg?.toFixed(3)??'—'}°，β2=${r.actual_lateral.beta2_deg?.toFixed(3)??'—'}°，ψ实际=${r.actual_lateral.psi_deg?.toFixed(3)??'—'}°，实际车板倾角（不含β0）=${r.actual_lateral.deck_tilt_deg?.toFixed(3)??'—'}°</p>`:''}<div class="collapse-result ${r.collapse_ok===true?'ok':'warn'}"><strong>塌点校核：${r.collapse_ok===true?'满足':r.collapse_ok===false?'不满足':'无法判定'}</strong><span>按 C 回路外端第 ${r.collapse_axle} 轴右侧限位假设计算。</span></div>${editor.result.warnings.length?`<div class="warnings"><strong>计算提示</strong><ul>${editor.result.warnings.map(w=>`<li>${esc(friendlyError(w).replace(/β1/g,'轮胎变形角').replace(/β2/g,'储能器倾斜角'))}</li>`).join('')}</ul></div>`:''}${beamOverview(r.structural)}<div class="result-advice">${(r.level_advice||[]).length?`<strong>控制建议</strong><ul>${r.level_advice.map(a=>`<li>${esc(professionalText(a))}</li>`).join('')}</ul>`:''}</div><div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;$('#export-result').onclick=saveCalculationData;document.querySelectorAll<HTMLButtonElement>('#result [data-export]').forEach(b=>b.onclick=()=>exportFile(b))}
function supportTable(supports: BeamSupport[]): string {
 if(!supports?.length)return '';
 return `<div class="support-table"><table><caption>货物托架反力</caption><thead><tr><th scope="col">托架</th><th scope="col">距前端 / m</th><th scope="col">反力 / kN</th><th scope="col">间隙 / mm</th><th scope="col">状态</th></tr></thead><tbody>${supports.map((s,i)=>`<tr><th scope="row">${i+1}</th><td>${s.x_m.toFixed(3)}</td><td>${s.force_kN.toFixed(2)}</td><td>${s.gap_mm.toFixed(3)}</td><td>${s.force_kN>1e-6?'承载':s.gap_mm>1e-6?'脱空':'零载'}</td></tr>`).join('')}</tbody></table></div>`;
}
function circuitRating(hydraulic:CircuitRating,group:string):number {
 return hydraulic.circuit_limits_kN?.[group]??hydraulic.limit_kN;
}
function hydraulicStabilityPanel(h:any): string {
 const g=h.stability;
 if(!g)return '';
 const a=g.actual||{};
 const low=g.low_side||{};
 const side=g.side||{};
 const fmt=(v:unknown,n=2)=>typeof v==='number'?v.toFixed(n):'—';
 const limits=g.directional_limits;
 const directions=limits?['左','右'].map(key=>key+'坡 '+fmt(limits[key].ak_deg,4)+'°').join('，')+'。'+esc(g.slope_direction_basis):'';
 const psiActual=typeof a.psi_deg==='number'?`${a.psi_deg.toFixed(3)}°`:(a.state||'未求得');
 const loaded=(low.loaded_circuits||[]).map((x:any)=>`${esc(x.group)} ${fmt(x.force_kN,1)} kN（${(x.share*100).toFixed(1)}%）`).join('、');
 const cal=(g.calibration&&g.calibration.notes||[]).join('；');
 const twin=g.twin&&g.twin.enabled?`<p class="axle-load-note">拼车：${esc(g.twin.assumptions?.[0]||'')} ${esc(g.twin.assumptions?.[1]||'')}</p>`:'';
 return `<section class="road-result" aria-label="横坡附加倾斜分级" data-export-scope>
  <div class="road-result-head"><div><h3>横坡附加倾斜分级（αk / ψk）</h3>
   <p>口径：${esc(g.mode||'—')} · 控制：${esc(g.main_mode||'—')} · 等级 ${esc(g.level||'—')}</p></div>
   <span class="status ${g.lateral_ok?'done':'error'}">${g.lateral_ok?'给定横坡满足':'给定横坡不满足'}</span></div>
  <div class="metrics">
   <div class="metric">允许横坡 αk<strong>${fmt(g.ak_deg)}°</strong></div>
   <div class="metric">允许横倾角 ψk<strong>${fmt(g.psik_deg)}°</strong></div>
   <div class="metric">给定横坡下实际 ψ实际<strong>${psiActual}</strong></div>
   <div class="metric">实际车板倾角（不含β0）<strong>${typeof a.deck_tilt_deg==='number'?a.deck_tilt_deg.toFixed(3)+'°':'—'}</strong></div>
   <div class="metric">β1 / β2<strong>${fmt(g.beta1_deg)}° / ${fmt(g.beta2_deg)}°</strong></div>
   <div class="metric">实际 β0 装载误差角<strong>${fmt(a.beta0_deg)}°</strong></div>
  </div>
  <p class="axle-load-note">${directions}</p>
  <p class="axle-load-note">等效左右受力点：左 ${esc(JSON.stringify(side.left_point_m||[]))} m（${fmt(side.left_count,0)} 架），右 ${esc(JSON.stringify(side.right_point_m||[]))} m（${fmt(side.right_count,0)} 架），等效 b=${fmt(side.b_eff_mm,1)} mm</p>
  ${g.triangle_points_m?`<p class="axle-load-note">回路合力点 / 支承三角形：${Object.entries(g.triangle_points_m).map(([k,p]:any)=>`${esc(k)}(${Number(p[0]).toFixed(3)}, ${Number(p[1]).toFixed(3)}) m`).join('；')}</p>`:''}
  <p class="axle-load-note">几何低侧：${esc(low.slope_low_side||'—')}；实际重载侧：${esc(low.acting_low_side||'—')}；承载最大回路：${esc(low.heaviest_circuit||'—')}${loaded?`；反力排序：${loaded}`:''}</p>
  <p class="axle-load-note">${esc(low.rule||'')}</p>
  ${cal?`<p class="axle-load-note">倾角标定：${esc(cal)}</p>`:''}
  ${twin}
  ${h.twin_response?.route?`<p class="axle-load-note">车组连接响应（给定坡面）：相对竖向 ${Number(h.twin_response.route.relative_vertical_mm).toFixed(3)} mm，相对俯仰 ${Number(h.twin_response.route.relative_pitch_deg).toFixed(4)}°，相对扭转 ${Number(h.twin_response.route.relative_roll_deg).toFixed(4)}°</p>`:''}
 </section>`;
}
function showHydraulicResult(r: any){
 const h=r.hydraulic;
 const safe=r.assessment.state==='满足';
 const groups=h.circuits.map((c:any)=>String(c.group));
 const screeningIssues=h.failure_cases.filter((c:any)=>c.state!=='剩余三点静载满足');
 const noContactOverload=h.collapse.filter((c:any)=>c.state==='载荷转移完成，未触限位'&&c.remaining_state==='剩余回路超载');
 const afterContactOverload=h.collapse.filter((c:any)=>c.settled?.overloaded_circuits?.length||c.settled?.overloaded_stops?.length);
 setVerdict(r.assessment);
 const angleRows=h.geometry.map((entry:any)=>`<tr><th scope="row">${esc(entry.direction)}</th><td>${entry.angle_deg===null?'—':entry.angle_deg.toFixed(2)+'°'}</td><td>${esc(entry.unloads??'—')}</td></tr>`).join('');
 const force=(value:number,phase:'level'|'route')=>h.states[phase]==='支承范围外'?'—':Math.max(0,value).toFixed(2);
 const circuits=h.circuits.map((c:any)=>`<tr><th scope="row">${esc(c.group)}</th><td>${c.count}</td><td>${c.x_m.toFixed(3)} / ${c.y_m.toFixed(3)}</td><td>${force(c.level_kN,'level')}</td><td>${force(c.route_kN,'route')}</td><td>${force(c.route_per_suspension_kN,'route')}</td><td data-circuit-rated="${esc(c.group)}">${circuitRating(h,c.group).toFixed(2)}</td></tr>`).join('');
 const ratingNote=h.circuit_limits_kN?'按回路核对额定值':`单悬架额定 ${h.limit_kN.toFixed(2)} kN`;
 $('#result').innerHTML=`${assessmentHTML(r.assessment)}<div class="result-level ${safe?'ok':'warn'}"><small>${groups.length} 回路支承静载</small><br><strong>${esc(h.states.route)}</strong><p>水平工况 ${esc(h.states.level)} · ${h.columns} 纵列 · ${ratingNote}</p></div>
  ${h.route_sections?routeSectionsSummary(h.route_sections,groups):''}
  ${screeningIssues.length?`<div class="settled-alert screening-alert"><div><strong>剩余回路筛查 · 未计机械限位</strong><ul>${screeningIssues.map((c:any)=>`<li>${esc(c.group)} 回路失压 · ${esc(c.state)}</li>`).join('')}</ul></div><a href="#fault-results">查看筛查明细</a></div>`:''}
  ${noContactOverload.length?`<div class="settled-alert"><strong>${noContactOverload.map((c:any)=>esc(c.group)).join('、')} 回路失压后未触限位，剩余回路超载</strong><a href="#first-contact-cases">查看首触分析</a></div>`:''}
  ${afterContactOverload.length?`<div class="settled-alert"><strong>${afterContactOverload.map((c:any)=>esc(c.group)).join('、')} 回路完全失压后有支承超载</strong><a href="#settled-cases">查看静载明细</a></div>`:''}
  <div class="metrics"><div class="metric">组合重心高出稳定面<strong>${h.height_m.toFixed(3)} m</strong></div><div class="metric">给定坡面法向荷载<strong>${h.normal_kN.toFixed(2)} kN</strong></div><div class="metric">坡面投影 · 纵向 / 横向<strong>${h.projected_x_m.toFixed(3)} / ${h.projected_y_m.toFixed(3)} m</strong></div></div>
  ${hydraulicStabilityPanel(h)}
  <div class="support-table"><table><caption>回路合力与悬架载荷</caption><thead><tr><th scope="col">回路</th><th scope="col">启用悬架</th><th scope="col">合力坐标 / m</th><th scope="col">水平反力 / kN</th><th scope="col">坡面反力 / kN</th><th scope="col">坡面单悬架 / kN</th><th scope="col">单悬架额定 / kN</th></tr></thead><tbody>${circuits}</tbody></table></div>
  ${axleLoadPanel(h)}
  ${h.road_loads?roadLoadSummary(h.road_loads,groups):''}
  <div class="hydraulic-detail"><div class="support-table"><table><caption>单方向几何临界角</caption><thead><tr><th scope="col">朝向</th><th scope="col">临界角</th><th scope="col">边界时卸载回路</th></tr></thead><tbody>${angleRows}</tbody></table></div>
  ${(groups.length===4||groups.length===6)?fourCircuitInputs(h.circuits):`<div class="support-table"><table><caption>单回路失压静态筛查</caption><thead><tr><th scope="col">失压回路</th><th scope="col">投影距剩余支承线段 / mm</th></tr></thead><tbody>${Object.entries<number>(h.loss_distance_m).map(([key,v])=>`<tr><th scope="row">${esc(key)}</th><td>${(v*1000).toFixed(1)}</td></tr>`).join('')}</tbody></table></div>`}</div>
  ${(groups.length===4||groups.length===6)?fourCircuitFailure(h.failure_cases,groups):''}
  ${collapseSummary(h)}
  <div class="warnings"><strong>计算范围</strong><ul>${editor.result.warnings.map((message:string)=>`<li>${esc(professionalText(message))}</li>`).join('')}</ul></div>
  ${beamOverview(r.structural)}
  <div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;
 $('#export-result').onclick=saveCalculationData;
 document.querySelectorAll<HTMLButtonElement>('#result [data-export="report"]').forEach(button=>button.onclick=()=>exportFile(button));
 const routeExport=document.querySelector<HTMLButtonElement>('[data-export="route_csv"]');
 if(routeExport)routeExport.onclick=()=>exportFile(routeExport);
 $('#axle-load-phase').onchange=(event:Event)=>{
  const phase=(event.target as HTMLSelectElement).value as 'level'|'route';
  $('#axle-load-phase-status').textContent=h.states[phase]==='支承范围外'?'支承范围外 · 无有效静载':'';
  $('#axle-load-data').innerHTML=axleLoadTable(h.axle_loads,phase);
 };
 $('#export-axle-loads').onclick=()=>exportFile($('#export-axle-loads'));
 document.querySelectorAll<HTMLButtonElement>('#result [data-export="settled_csv"]').forEach(button=>{
  button.onclick=()=>exportFile(button,button.dataset.circuit);
 });
 document.querySelectorAll<HTMLButtonElement>('#result [data-fault-drawing]').forEach(button=>button.onclick=()=>{
  openResultPanel('drawings',{kind:button.dataset.faultDrawing as DrawingKind,circuit:button.dataset.circuit});
 });
}
function axleLoadPanel(hydraulic:{states:Record<AxleLoadPhase,string>;axle_loads:AxleLoads}):string{
 const status=hydraulic.states.route==='支承范围外'?'支承范围外 · 无有效静载':'';
 return `<details class="axle-load-panel" data-export-scope>
  <summary>逐轴与逐悬架静载 <span>车货合计</span></summary>
  <div class="axle-load-tools"><label>工况 <select id="axle-load-phase"><option value="route">给定坡面</option><option value="level">水平面</option></select></label>
   <span id="axle-load-phase-status" role="status">${status}</span>
   <button type="button" class="button secondary" id="export-axle-loads" data-export="axle_csv">导出载荷明细</button></div>
  <div class="axle-load-scroll" id="axle-load-data" role="region" aria-label="轴线与悬架载荷表" tabindex="0">${axleLoadTable(hydraulic.axle_loads,'route')}</div>
  <p class="axle-load-note">坐标以车组中点为零，向前、向右为正。载荷单位 kN。</p>
  <p class="axle-load-note" role="status" data-export-status></p></details>`;
}
function axleLoadTable(data:AxleLoads,phase:AxleLoadPhase):string{
 const format=(value:number|null)=>value===null?'—':value.toFixed(2);
 return `<table><thead><tr><th scope="col">轴线</th><th scope="col">纵向 / m</th>
  ${data.columns_m.map((y,i)=>`<th scope="col">第 ${i+1} 纵列<small>${y.toFixed(3)} m</small></th>`).join('')}
  <th scope="col">轴线合计</th></tr></thead><tbody>${data.rows.map(row=>`<tr>
   <th scope="row">第 ${row.axle} 轴线</th><td>${row.x_m.toFixed(3)}</td>
   ${row.cells.map(cell=>{
    const load=cell[phase], risk=load.state==='超过额定载荷';
    const label=cell.group===null?'停用':load.state==='卸载'?`${cell.group} · 卸载`:`${cell.group} 回路`;
    return `<td class="${risk?'axle-load-over':cell.group===null?'axle-load-off':''}"><span>${format(load.force_kN)}</span><small>${label}${risk?' · 超载':''}</small></td>`;
   }).join('')}<td class="axle-load-total">${format(row[phase].force_kN)}</td></tr>`).join('')}</tbody>
  <tfoot><tr><th colspan="${data.columns_m.length+2}" scope="row">全车合计</th><td>${format(data.total_kN[phase])}</td></tr></tfoot></table>`;
}
function fourCircuitInputs(circuits: CircuitSpring[]): string {
 return `<div class="support-table"><table><caption>多回路支承参数</caption><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>
 ${circuits.map(c=>`<tr><th scope="row">${esc(c.group)}</th><td>${c.stiffness_kN_mm.toFixed(3)}</td><td>${c.rest_offset_mm.toFixed(2)}</td></tr>`).join('')}</tbody></table></div>`;
}
function fourCircuitFailure(cases: FailureCase[],groups: string[]): string {
 return `<div class="support-table" id="fault-results"><table><caption>单回路失压后的剩余回路 · 单悬架载荷 / kN</caption><thead><tr><th scope="col">失压回路</th>${groups.map(group=>`<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">判定</th><th scope="col">图纸</th></tr></thead>
 <tbody>${cases.map(c=>`<tr><th scope="row">${esc(c.group)}</th>${groups.map(group=>`<td>${c.per_suspension_kN[group]?.toFixed(2)??'—'}</td>`).join('')}<td>${esc(c.state)}</td><td>${groups.length===4?faultDrawingButton('failure',c.group,'看筛查图'):'—'}</td></tr>`).join('')}</tbody></table></div>`;
}
function faultDrawingButton(kind: DrawingKind, circuit: string, label: string): string {
 return `<button type="button" class="text-button fault-drawing-link" data-fault-drawing="${kind}" data-circuit="${esc(circuit)}" aria-label="${esc(circuit)} 回路 · ${esc(label)}">${esc(label)}</button>`;
}
function roadLoadSummary(road: any,groups: string[],detailed=false): string {
 const demand=Math.max(...road.cases.map((c:any)=>c.adhesion_required));
 const issue=road.cases.filter((c:any)=>c.support_state!=='悬架反力满足'||c.adhesion_state==='整体附着不足').length;
 const rows=road.cases.map((c:any)=>{
  const supportClass=c.support_state==='悬架反力满足'?'':'attn';
  const adhesionClass=c.adhesion_state==='整体附着不足'?'attn':'';
  return `<tr><th scope="row">${esc(c.name)}</th>${groups.map(group=>`<td>${c.support_state==='支承范围外'?'—':c.per_suspension_kN[group].toFixed(2)}</td>`).join('')}
    <td class="${supportClass}">${esc(c.support_state)}</td><td>${c.adhesion_required.toFixed(3)}</td><td class="${adhesionClass}">${esc(c.adhesion_state)}</td></tr>`;
 }).join('');
 const thresholds=road.wind_thresholds.map((item:any)=>`<div class="metric"><span>${esc(item.direction)}侧风 · 首次边界</span>
   <strong>${item.wind_kN===null?'—':item.wind_kN.toFixed(2)+' kN'}</strong>${esc(item.reason)}</div>`).join('');
 const caption=detailed?`<p class="route-case-conditions">法向荷载 ${road.normal_kN.toFixed(2)} kN · 制动 ${road.brake_mps2.toFixed(2)} m/s² · 侧风 ${road.wind_kN.toFixed(2)} kN${road.wind_kN>0?` · 作用高 ${road.wind_height_m.toFixed(2)} m`:''}</p>`:
  `<div class="road-result-head"><div><h3>当前坡面力学校核</h3><p>制动惯性力 ${Math.abs(road.brake_kN).toFixed(2)} kN${road.brake_kN>0?' 向前':road.brake_kN<0?' 向后':''} · 侧风 ${road.wind_kN.toFixed(2)} kN · ${esc(road.wind_mode)}</p></div>
   <span class="status ${issue?'error':'done'}">${issue?`${issue} 项工况需复核`:road.adhesion===null?'附着待核':'所列工况通过静力筛查'}</span></div>`;
 return `<section class="road-result ${detailed?'route-case-detail':''}" aria-label="坡面力学校核">${caption}
  <div class="support-table"><table><caption>各工况单悬架载荷 / kN</caption><thead><tr><th scope="col">工况</th>${groups.map(group=>`<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">支承判定</th><th scope="col">附着需求</th><th scope="col">整体附着</th></tr></thead><tbody>${rows}</tbody></table></div>
  <div class="metrics"><div class="metric">最大附着需求<strong>${demand.toFixed(3)}</strong>${road.adhesion===null?'未填写道路附着系数':'给定附着系数 '+road.adhesion.toFixed(3)}</div>${thresholds}</div>
  ${thresholds?'<p>侧风边界按给定制动工况计算，未计安全系数。</p>':''}</section>`;
}
function routeSectionsSummary(route:any, groups:string[]): string {
 const {geometry,load,adhesion,alert_count,unchecked_count}=route.summary;
 const ratio=(value:number)=>`${(100*value).toFixed(1)}%`;
 const context=(m:any)=>m?`${m.section} · ${m.case}${m.group?` · ${m.group} 回路`:''}`:'';
 const figureFor=(name:string)=>route.sections.findIndex((section:any)=>section.name===name)+1;
 const controls=[
  ['最小边线余量',`${(geometry.margin_m*1000).toFixed(1)} mm`,context(geometry),geometry.margin_m<=0,figureFor(geometry.section)],
  ['最高单悬架利用率',load?ratio(load.ratio):'—',load?`${load.load_kN.toFixed(2)} kN${load.limit_kN!==undefined?` / 额定 ${load.limit_kN} kN`:''} · ${context(load)}`:'未取得有效支承载荷',load?.ratio>1,figureFor(load?.section)],
  ['最高附着利用率',adhesion?ratio(adhesion.ratio):'未校核',adhesion?context(adhesion):'各路段均未填附着系数',adhesion?.ratio>1,figureFor(adhesion?.section)],
 ];
 const active=route.sections.find((s:any)=>s.summary.alerts.length)??route.sections[0];
 const details=route.sections.map((section:any,index:number)=>{
  const findings=[...section.summary.alerts];
  if(section.adhesion===null)findings.push('附着待核');
  const load=section.summary.load;
  return `<details class="route-review-item" ${section===active?'open':''}>
  <summary><span><strong>${esc(section.name)}</strong><small>纵坡 ${section.longitudinal_pct.toFixed(2)}% · 横坡 ${section.cross_pct.toFixed(2)}%</small></span>
    <span class="route-detail-load">${load?`${load.load_kN.toFixed(2)} kN · ${ratio(load.ratio)}`:'—'}</span>
    <span class="route-detail-state ${section.summary.alerts.length?'route-alert':''}">${esc(findings.join('、')||'静力筛查满足')}</span></summary>
  <div class="route-figure-action">${routeDrawingButton(index+1,section.name)}</div>${roadLoadSummary(section,groups,true)}</details>`;
 });
 return `<section class="route-overview" data-export-scope><div class="route-overview-head"><div><h3>多路段工况对比</h3><p>共 ${route.sections.length} 个路段，${alert_count} 个需复核，${unchecked_count} 个附着待核。</p></div>
 <button type="button" class="button secondary" data-export="route_csv">导出 CSV</button></div>
 <div class="route-metrics">${controls.map(([label,value,detail,risk,section])=>`<div class="metric ${risk?'route-alert':''}">${label}<strong>${value}</strong><span>${esc(detail)}</span>${section?routeDrawingButton(Number(section),route.sections[Number(section)-1].name):''}</div>`).join('')}</div>
 <div class="route-list">${details.join('')}</div><p class="route-export-status" role="status" data-export-status></p></section>`;
}
function routeDrawingButton(index:number,name:string):string{
 return `<button type="button" class="text-button route-figure-link" data-route-drawing="${index}" aria-label="查看 ${esc(name)} 的力学工况图">查看工况图</button>`;
}
function collapseSummary(hydraulic:any): string {
 const scenarios=hydraulic.collapse as any[];
 if(!scenarios.length)return '';
 const cards=scenarios.map(s=>{
  const points=s.contacts.map((point:any)=>`第 ${point.axle} 轴线 · 第 ${point.column} 纵列`).join('、');
  const partial=s.unknown_stops?.length>0;
  const rotating=s.pivot?.length===2&&s.stage;
  const values: [string,string][]=[];
  if(s.stage)values.push(['阶段',s.stage]);
  if(points)values.push([partial?'按已知限位求得的首触点':'首触限位',points]);
  if(s.angle_deg!==undefined)values.push([partial?'按已知限位的接触转角':s.stage?'绕轴附加转角':'首次接触转角',s.angle_deg.toFixed(3)+'°']);
  if(s.margin_m!==undefined)values.push(['最小边线余量',(s.margin_m*1000).toFixed(1)+' mm']);
  if(s.stop_kN!==undefined)values.push([rotating?'按首触支承估算的限位静反力':'限位静反力',s.stop_kN.toFixed(2)+' kN']);
  if(s.stop_kN!==undefined&&hydraulic.stop_property_overrides){
   const rating=s.contacts[0]?.limit_kN??hydraulic.stop_limit_kN;
   values.push(['该处限位允许载荷',rating==null?'待核':`${rating} kN`]);
  }
  if(s.release_fraction!==undefined)values.push([rotating?'开始绕轴时已释放的反力比例':'已释放的初始反力比例',(s.release_fraction*100).toFixed(1)+'%']);
  if(s.failed_remaining_kN!==undefined)values.push([partial?'按已知限位求得的失压回路总反力':'首触时失压回路剩余总反力',s.failed_remaining_kN.toFixed(2)+' kN']);
  if(s.remaining_state)values.push(['转移完成后',s.remaining_state]);
  if(s.unknown_stops?.length)values.push(['待确认位置',s.unknown_stops.map((p:any)=>`${p.axle} 轴 / ${p.column} 列`).join('、')]);
  if(s.per_suspension_kN)values.push(['剩余回路单悬架',Object.entries<number>(s.per_suspension_kN).map(([group,v])=>`${group} · ${v.toFixed(2)} kN`).join(' / ')]);
  if(s.transfer_per_suspension_kN)values.push(['首触时单悬架',Object.entries<number>(s.transfer_per_suspension_kN).map(([group,v])=>`${group} · ${v.toFixed(2)} kN`).join(' / ')]);
  const height=s.height_range_m;
  if(height){
   const low=height.min_m.toFixed(3), high=height.max_m===null?'以上':`至 ${height.max_m.toFixed(3)} m`;
   values.push(['重心高度几何区间',`${low}${height.max_m===null?' m ': ' '}${high}`]);
  }
  return `<article class="collapse-card ${s.state==='静力条件满足'?'':'needs-review'}"><div class="collapse-card-head"><h4>${esc(s.group)} 回路失压</h4>${faultDrawingButton('collapse',s.group,'看首触图')}</div><strong>${esc(s.state)}</strong>
    <dl>${values.map(([label,value])=>`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl></article>`;
 });
 const settledCases=scenarios.flatMap(s=>{
  if(s.settled)return [s];
  if(s.state!=='载荷转移完成，未触限位')return [];
  const screen=hydraulic.failure_cases.find(item=>item.group===s.group);
  if(!screen||!Object.keys(screen.per_suspension_kN).length)return [];
  return [{...s,settled:{state:'未触限位 · '+screen.state,per_suspension_kN:screen.per_suspension_kN,
   contacts:[],overloaded_stops:[],reengaged_circuits:[],
   overloaded_circuits:Object.entries<number>(screen.per_suspension_kN)
    .filter(([group,load])=>load>circuitRating(hydraulic,group)+1e-9*hydraulic.normal_kN).map(([group])=>group)}}];
 });
 const expanded=settledCases.find(s=>s.settled.overloaded_circuits?.length||s.settled.overloaded_stops?.length)??settledCases[0];
 const counts=Object.fromEntries(hydraulic.circuits.map(c=>[c.group,c.count]));
 const settled=settledCases.map(s=>settledSummary(s.group,s.settled,s===expanded,counts,hydraulic.normal_kN,Boolean(hydraulic.stop_property_overrides)));
 return `<section class="collapse-summary" id="first-contact-cases"><h3>失压后首次机械接触</h3><p>逐个回路筛查。边线余量为负时，重心投影超出接触后的支承范围。</p><div class="collapse-cards ${cards.length===4?'four-collapse-cards':''}">${cards.join('')}</div></section>${settled.length?`<section class="collapse-summary" id="settled-cases" data-export-scope>
  <div class="settled-heading"><div><h3>完全失压后的静态承载</h3><p>展开回路，查看每组悬架的合力及各处限位反力。</p></div>
  <button class="button secondary" type="button" data-export="settled_csv">导出静载明细</button></div>
  ${settled.join('')}<p class="settled-export-status" role="status" data-export-status></p>
 </section>`:''}`;
}
function settledSummary(group: string, s: any, expanded: boolean,counts:Record<string,number>,normal:number,individual:boolean): string {
 const format=(load:number)=>load.toFixed(2)+' kN';
 const residual=(value:number,unit:string)=>value<.001?`小于 0.001 ${unit}`:`${value.toFixed(3)} ${unit}`;
 const stand=s.per_suspension_kN;
 const circuits=stand?Object.entries<number>(stand).map(([key,load])=>{
  const state=s.overloaded_circuits.includes(key)?'超载':s.reengaged_circuits.includes(key)?'恢复承压':load<=1e-8?'卸载':'';
  return {name:`${key} 回路`,count:String(counts[key]),unitLoad:load.toFixed(2),force:load*counts[key],compression:'—',state,stiffness:'—',capacity:'—'};
 }):[];
 const limits=stand?s.contacts.map((p:any)=>{
  const state=s.overloaded_stops.some((stop:any)=>stop.axle===p.axle&&stop.column===p.column)?'超载':individual&&p.limit_kN==null?'载荷待核':'';
  return {name:`限位 · ${p.axle} 轴 / ${p.column} 列`,count:'—',unitLoad:'—',force:p.force_kN,compression:p.compression_mm.toFixed(2),state,
   stiffness:p.stiffness_kN_mm??'—',capacity:p.limit_kN??'—'};
 }):[];
 const rows=[...circuits,...limits];
 const table=rows.length?`<div class="settled-table-scroll" role="region" aria-label="失压后支承法向力明细" tabindex="0">
  <table class="settled-table"><thead><tr><th scope="col">支承位置</th><th scope="col">悬架数</th><th scope="col">单悬架 / kN</th><th scope="col">合力 / kN</th><th scope="col">限位压缩 / mm</th>${individual?'<th scope="col">限位刚度 / kN/mm</th><th scope="col">限位允许载荷 / kN</th>':''}</tr></thead><tbody>
  ${rows.map(row=>`<tr><th scope="row">${esc(row.name)}${row.state?` <span class="${row.state==='超载'?'settled-overload':'settled-reengaged'}">${row.state}</span>`:''}</th>
    <td>${row.count}</td><td>${row.unitLoad}</td><td>${row.force.toFixed(2)}</td><td>${row.compression}</td>${individual?`<td>${row.stiffness}</td><td>${row.capacity}</td>`:''}</tr>`).join('')}</tbody></table></div>`:'';
 const reference=s.reference==='first_contact'?'首触后附加转角':'相对运输姿态转角';
 const attention=!stand||s.overloaded_circuits.length||s.overloaded_stops.length||s.state.includes('待核');
 const total=rows.reduce((sum,row)=>sum+row.force,0);
 const contact=typeof s.tilt_deg==='number';
 return `<details class="settled-reactions" data-export-scope ${expanded?'open':''}><summary><span>${esc(group)} 回路完全失压</span><strong class="${attention?'settled-overload':''}">${esc(s.state.replace(/^完全失压后/,''))}</strong></summary>
  ${table}${stand?`<p class="settled-balance">法向力合计 <b>${format(total)}</b> · 目标 ${format(normal)}${contact?` · 求解力矩残差 ${residual(s.moment_residual_kNm,'kN·m')}`:''}</p>`:''}
  ${contact?`<p>限位合计 ${format(s.total_stops_kN)} · 最小边线余量 ${(s.margin_m*1000).toFixed(1)} mm · ${reference} ${s.tilt_deg.toFixed(3)}°</p>`:''}
  <div class="settled-actions">${stand?faultDrawingButton(contact?'settled':'failure',group,contact?'看静载图':'看剩余三点图'):''}
   <button class="text-button" type="button" data-export="settled_csv" data-circuit="${esc(group)}">导出本回路明细</button></div>
  <p class="settled-export-status" role="status" data-export-status></p>
 </details>`;
}
function beamOverview(beam: BeamResult | undefined): string {
 if(!beam)return '';
 const checks=Object.values(beam.checks);
 const exceeded=checks.filter(value=>value===false).length;
 const missing=checks.filter(value=>value===null).length;
 const finding=exceeded?`${exceeded} 项超过输入限值`:checks.every(value=>value===true)?'各项均满足输入限值':'已计算纵梁内力和变形';
 return `<section class="beam-overview ${exceeded?'warn':''}"><div><strong>挂车受力与变形</strong><p>${finding}${missing?` · ${missing} 项未填写限值`:''}</p></div>
  <button class="button secondary" type="button" data-open-engineering>查看车架分析</button></section>`;
}
$('#result').addEventListener('click',(event:MouseEvent)=>{
 const target=event.target as HTMLElement;
 if(target.closest('[data-open-engineering]'))openResultPanel('engineering');
 const route=target.closest<HTMLButtonElement>('[data-route-drawing]');
 if(route)openResultPanel('drawings',{kind:'route_forces',section:Number(route.dataset.routeDrawing)});
});
function beamSummary(b: BeamResult): string {
 const check = (v: boolean | null) => v===null?'<span class="check na">未校核</span>':v?'<span class="check ok">✓ 满足</span>':'<span class="check bad">✗ 不满足</span>';
 const extremes=b.extremes;
 const governingShear=extremes.shear.filter(entry=>Math.abs(Math.abs(entry.value)-b.shear_kN)<1e-8);
 const positions=(entries:BeamExtreme[],includeZero=false)=>{
  const visible=entries.filter(entry=>includeZero||Math.abs(entry.value)>1e-8);
  const text=visible.flatMap(beamRegions).map(([lo,hi])=>lo===hi?lo.toFixed(3):`${lo.toFixed(3)}–${hi.toFixed(3)}`).join('、');
  return text?`<small class="beam-location">距前端 ${text} m</small>`:'';
 };
 const sectionLink=(entry?:BeamExtreme)=>entry?
  `<button type="button" class="text-button beam-location-link" data-show-beam-station="${entry.x_m}">定位截面</button>`:'';
 const metric=(label:string,value:number,unit:string,status:boolean|null,entries:BeamExtreme[])=>
  `<div class="metric">${label}<strong>${value.toFixed(2)} ${unit}</strong>${check(status)}${positions(entries)}
    ${Math.abs(value)>1e-8?sectionLink(entries[0]):''}</div>`;
 const profile=extremes.loaded_profile?.map((entry:BeamExtreme,index:number)=>`<div><strong>${index===0?'线形最高点':'线形最低点'}</strong>
    <span>${entry.value.toFixed(3)} mm</span>${positions([entry],true)}${sectionLink(entry)}</div>`).join('');
 const profileSummary=profile?`<div class="beam-profile-summary">${profile}<p>线形包含预拱。变形限值按弹性位移比较。</p></div>`:'';
 const sections=b.rigidity_sections?.length?`<details class="details beam-rigidity"><summary>查看分段抗弯刚度</summary><div class="support-table"><table>
  <thead><tr><th scope="col">距前端起点 / m</th><th scope="col">距前端终点 / m</th><th scope="col">合计抗弯刚度 / kN·m²</th></tr></thead>
  <tbody>${b.rigidity_sections.map(s=>`<tr><td>${s.start_m.toFixed(3)}</td><td>${s.end_m.toFixed(3)}</td><td>${s.ei_kNm2.toFixed(2)}</td></tr>`).join('')}</tbody></table></div></details>`:'';
 return `<div class="beam-analysis-summary"><p>计算货物静载作用下的纵梁合计内力。位移以车架两端连线为基准。</p><div class="metrics">
  ${metric('最大正弯矩',b.positive_moment_kNm,'kN·m',b.checks.positive,extremes.moment.slice(0,1))}
  ${metric('最小负弯矩',b.negative_moment_kNm,'kN·m',b.checks.negative,extremes.moment.slice(1))}
  ${metric('最大绝对剪力',b.shear_kN,'kN',b.checks.shear,governingShear)}
  ${metric('最大弹性位移',b.deflection_mm,'mm',b.checks.deflection,extremes.deflection)}
  </div>${profileSummary}${supportTable(b.supports)}${sections}</div>`;
}

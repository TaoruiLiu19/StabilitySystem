let engineeringUrls: string[] = [];
const engineeringPreview = document.querySelector<HTMLDialogElement>('#engineering-preview')!;
const previewImage = engineeringPreview.querySelector<HTMLImageElement>('img')!;
const engineeringDownload = document.querySelector<HTMLButtonElement>('#engineering-preview-dxf')!;
const engineeringPng = document.querySelector<HTMLAnchorElement>('#engineering-preview-png')!;
engineeringDownload.onclick=()=>exportFile(engineeringDownload);
$('#review-export').onclick=()=>exportFile($('#review-export'));
engineeringPreview.addEventListener('close',()=>{
 previewImage.removeAttribute('src');
 engineeringPng.removeAttribute('href');
});
function clearEngineering(){
 if(engineeringPreview.open)engineeringPreview.close();
 engineeringUrls.forEach(url=>URL.revokeObjectURL(url));
 engineeringUrls=[];
 $('#engineering-content').innerHTML='';
}
function beamRegions(entry:BeamExtreme):[number,number][]{
 return entry.regions_m??[[entry.x_m,entry.x_m]];
}
function beamSectionDetails(beam: {
 shear_steps:{x:number;left_kN:number;right_kN:number}[];
 curve:{x:number;moment:number;deflection:number;loaded_profile_mm:number}[];
 extremes:{deflection:BeamExtreme[];loaded_profile?:BeamExtreme[]};
}): string {
 const points=new Map(beam.curve.map(point=>[point.x,point]));
 const display=(value:number)=>(Math.abs(value)<.0005?0:value).toFixed(3);
 const controlPoints=new Set([...beam.extremes.deflection,...beam.extremes.loaded_profile??[]].flatMap(beamRegions).flat());
 const stations=[...new Set([...beam.shear_steps.map(step=>step.x),...controlPoints])].sort((a,b)=>a-b);
 let previous=0;
 const rows=stations.map(x=>{
  while(beam.shear_steps[previous+1]?.x<=x)previous++;
  const step=beam.shear_steps[previous], point=points.get(x)!;
  const before=step.x===x?step.left_kN:step.right_kN;
  const values=[point.moment,before,step.right_kN,point.deflection,point.loaded_profile_mm];
  const mark=controlPoints.has(x)?'<span class="beam-section-mark">变形控制点</span>':'';
  return `<tr data-beam-station="${x}" tabindex="-1"><th scope="row" title="${x} m">${display(x)}${mark}</th>${values.map(value=>`<td>${display(value)}</td>`).join('')}</tr>`;
 }).join('');
 return `<details class="beam-sections" data-export-scope>
  <summary>纵梁截面明细 <span>${stations.length} 处</span></summary>
  <div class="beam-section-tools"><p>含横梁、托架、刚度变化处和变形控制点。位移向上为正。</p>
    <button type="button" class="button secondary" data-export="beam_csv">导出 CSV</button></div>
  <div class="beam-section-scroll" tabindex="0" role="region" aria-label="纵梁截面数据"><table>
    <thead><tr><th scope="col">距前端横梁 / m</th><th scope="col">弯矩 / kN·m</th>
      <th scope="col">前侧切向力 / kN</th><th scope="col">后侧切向力 / kN</th>
      <th scope="col">弹性变形 / mm</th><th scope="col">加载后线形 / mm</th></tr></thead><tbody>${rows}</tbody></table>
  </div><p class="engineering-export-status" role="status" data-export-status></p>
 </details>`;
}
function renderEngineering(snapshot: Model, current: number, structural: any){
 clearEngineering();
 const content=document.querySelector<HTMLElement>('#engineering-content')!;
 if(!structural){content.innerHTML='<div class="engineering-empty"><strong>尚未计算车架受力</strong><p>返回参数页，在“挂车受力与变形”中启用计算，填写货物支点和车架刚度后重新计算。</p></div>';return}
 const cards=engineeringKinds.map(([kind,title])=>`<article class="engineering-item ${kind==='deflection'?'engineering-wide':''}" data-beam-chart="${kind}" data-export-scope>
 <div class="engineering-title"><strong>${title}</strong><div class="engineering-actions">
 <button class="text-button" type="button" aria-label="放大${title}" data-beam-preview disabled>放大</button>
 <a class="text-button" aria-label="导出${title} PNG" data-beam-export hidden>PNG</a>
 <button class="text-button" type="button" aria-label="导出${title} DXF" data-export="${kind}_dxf" data-beam-dxf>DXF</button></div></div>
 <div class="engineering-picture"><img alt="${title}" hidden><span role="status" data-preview-status>正在生成…</span></div>
 <p class="engineering-export-status" role="status" data-export-status></p></article>`);
 content.innerHTML=`${beamSummary(structural)}${beamSectionDetails(structural)}<div class="engineering-grid">${cards.join('')}</div><p class="engineering-note">预览由 DXF 图纸渲染。图中荷载为货物静载，装载轮廓为示意。</p>`;
 const sectionsExport=content.querySelector<HTMLButtonElement>('[data-export="beam_csv"]')!;
 sectionsExport.onclick=()=>exportFile(sectionsExport);
 const table=content.querySelector<HTMLDetailsElement>('.beam-sections')!;
 content.querySelectorAll<HTMLButtonElement>('[data-show-beam-station]').forEach(button=>{
  button.onclick=()=>{
   const row=table.querySelector<HTMLTableRowElement>(`[data-beam-station="${button.dataset.showBeamStation}"]`);
   if(!row)return;
   table.open=true;
   row.focus({preventScroll:true});
   row.scrollIntoView({block:'nearest',inline:'nearest'});
  };
 });
 engineeringKinds.forEach(async ([kind,title])=>{
  const card=content.querySelector<HTMLElement>(`[data-beam-chart="${kind}"]`)!;
  const message=card.querySelector<HTMLElement>('[data-preview-status]')!;
  const cad=card.querySelector<HTMLButtonElement>('[data-beam-dxf]')!;
  cad.onclick=()=>exportFile(cad);
  try{
   const response=await WorkbenchApi.post('/api/export/'+kind, snapshot);
   if(!response.ok){const data=await response.json();throw Error(data.error||'生成失败')}
   const blob=await response.blob();
   if(current!==revision)return;
   const url=URL.createObjectURL(blob);
   engineeringUrls.push(url);
   const image=card.querySelector<HTMLImageElement>('img')!;
   image.src=url;
   image.hidden=false;
   message.hidden=true;
   const exportLink=card.querySelector<HTMLAnchorElement>('[data-beam-export]')!;
   const filename=`${projectFileStem(snapshot)}-${title}.png`;
   linkPreview(exportLink,url,filename);
   exportLink.hidden=false;
   const preview=card.querySelector<HTMLButtonElement>('[data-beam-preview]')!;
   preview.onclick=()=>{
    $('#engineering-preview-title').textContent=title;
    previewImage.alt=title;
    previewImage.src=url;
    linkPreview(engineeringPng,url,filename);
    engineeringDownload.dataset.export=kind+'_dxf';
    engineeringPreview.querySelector<HTMLElement>('[data-export-status]')!.textContent='';
    engineeringPreview.showModal();
   };
   preview.disabled=false;
  }catch(e){if(current===revision)message.textContent='生成失败：'+friendlyError(e.message)}
 });
}

function drawingSpec(kind: string): DrawingSpec|undefined {
  return result?.drawing_catalog?.find(entry=>entry.kind===kind);
}
let drawingKind: DrawingKind = 'support', drawingCircuit='', drawingSection=0;
let drawingUrls: Record<string,string> = {}, drawingToken=0;
const drawingCircuitSelect=document.querySelector<HTMLSelectElement>('#drawing-circuit')!;
const drawingRouteSelect=document.querySelector<HTMLSelectElement>('#drawing-route')!;
const displayedDrawings=new Map<string,Promise<Blob>>();
const drawingImage=document.querySelector<HTMLImageElement>('#drawing-image')!;
const drawingPng=document.querySelector<HTMLButtonElement>('#drawing-png')!;
const retryDrawing=document.querySelector<HTMLButtonElement>('#retry-drawing')!;
function drawingGroups(kind: DrawingKind): string[] {
 const hydraulic=result?.results.hydraulic;
 if(!hydraulic)return [];
 if(kind==='failure')return hydraulic.failure_cases.map((c:{group:string})=>c.group);
 if(kind==='collapse'||kind==='settled')return hydraulic.collapse.map((c:{group:string})=>c.group);
 return [];
}
function drawingKey(kind: DrawingKind, circuit: string, section: number): string {return `${kind}:${circuit}:${section}`}
function routeFigureName(index:number): string {return `路段${String(index).padStart(2,'0')}-力学工况图`}
let drawingScale=1, drawingX=0, drawingY=0, dragging=false, dragStartX=0, dragStartY=0;
function clearDrawings(){
  openedResultPanels.clear();
  clearComparison();
  clearEngineering();
  drawingToken++; Object.values(drawingUrls).forEach(url=>URL.revokeObjectURL(url)); drawingUrls={};
  displayedDrawings.clear();
  drawingCircuit='';
  drawingSection=0;
  drawingImage.removeAttribute('src');
  drawingPng.disabled=true;
  $('#drawing-card').hidden=true;
  $('#process-card').hidden=true;
  $('#process-content').replaceChildren();
  $('#drawing-export-status').textContent='';
}
function resetView(){drawingScale=1;drawingX=0;drawingY=0;applyView()}
function applyView(){ $('#drawing-image').style.transform=`translate(${drawingX}px,${drawingY}px) scale(${drawingScale})` }
function setZoom(factor: number){drawingScale=Math.max(.5,Math.min(5,drawingScale*factor));applyView()}
async function requestDrawing(kind: DrawingKind, circuit: string, section:number, snapshot: Model):Promise<Blob>{
 const response=await WorkbenchApi.post(exportPath(kind,circuit,section), snapshot);
 if(!response.ok){
  const {error}=await response.json();
  throw Error(String(error||'生成失败').includes('导出需要安装')?'缺少绘图组件，请参阅使用手册。':friendlyError(error||'生成失败'));
 }
 return response.blob();
}
function displayDrawing(url:string){
 drawingImage.src=url;
 drawingPng.disabled=false;
 $('#drawing-message').textContent='';
}
async function showDrawing(kind: DrawingKind, snapshot: Model, token: number,
 selection:DrawingSelection={circuit:drawingCircuit, section:drawingSection}){
  const spec=drawingSpec(kind);
  if(!spec){
    $('#drawing-message').textContent='图纸目录未加载，请重新打开软件后计算。';
    return;
  }
  const groups=drawingGroups(kind);
  const h=result?.results.hydraulic;
  const routeSections=kind==='route_forces'?h?.route_sections?.sections??[]:[];
  drawingKind=kind;
  drawingCircuit=groups.includes(selection.circuit??'')?selection.circuit!:'';
  drawingSection=routeSections[(selection.section??0)-1]?selection.section!:0;
  const selectedCircuit=drawingCircuit, selectedSection=drawingSection;
  const key=drawingKey(kind,selectedCircuit,selectedSection);
  drawingCircuitSelect.parentElement!.hidden=!groups.length;
  drawingCircuitSelect.replaceChildren(new Option('全部回路',''),...groups.map(group=>new Option(`${group} 回路`,group)));
  drawingCircuitSelect.value=selectedCircuit;
  drawingRouteSelect.parentElement!.hidden=!routeSections.length;
  drawingRouteSelect.replaceChildren(new Option('给定坡面','0'),
   ...routeSections.map((row:{name:string},index:number)=>new Option(row.name,String(index+1))));
  drawingRouteSelect.value=String(selectedSection);
  resetView();
  document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(button=>{
    const active=button.dataset.drawing===kind;
    button.classList.toggle('active',active);
    button.setAttribute('aria-pressed',String(active));
  });
  $('#drawing-export').hidden=!spec.cad;
  $('#drawing-card').classList.toggle('cad-sheet',spec.cad);
  const route=routeSections[selectedSection-1];
  const detail=route?`第 ${selectedSection} 路段 · ${route.name}`:
    '给定坡面 · 力学工况';
  $('#drawing-description').textContent=kind==='forces'?'水平回路静载 · 单悬架法向荷载':kind==='route_forces'?detail:
    spec.cad?'预览由 DXF 图纸渲染，可导出 DXF 或 PNG。':'可缩放查看并导出 PNG。';
  $('#drawing-caption').textContent=kind==='support'&&snapshot.trailer_outline_enabled===true
      ? '黑线按输入绘制挂车外廓。外侧尺寸线标注挂车总长与总宽。' : spec.caption;
  $('#drawing-title').textContent=spec.label;
  $('#drawing-export-status').textContent='';
  drawingImage.removeAttribute('src');
  drawingImage.alt=(selectedCircuit?`${selectedCircuit} 回路 · `:'')+$('#drawing-title').textContent;
  drawingPng.disabled=true;
  retryDrawing.hidden=true;
  if(drawingUrls[key]){displayDrawing(drawingUrls[key]);return}
  $('#drawing-message').textContent='正在生成图纸…';
  const pending=displayedDrawings.get(key)??requestDrawing(kind,selectedCircuit,selectedSection,snapshot);
  displayedDrawings.set(key,pending);
  try{
    const blob=await pending;
    if(token!==drawingToken)return;
    const url=drawingUrls[key]??=URL.createObjectURL(blob);
    if(drawingKey(drawingKind,drawingCircuit,drawingSection)===key)displayDrawing(url);
  }catch(error){
    if(token===drawingToken&&drawingKey(drawingKind,drawingCircuit,drawingSection)===key){
      $('#drawing-message').textContent='图纸生成失败：'+error.message;
      retryDrawing.hidden=false;
    }
  }finally{
    if(displayedDrawings.get(key)===pending)displayedDrawings.delete(key);
  }
}
function prepareDrawings(){
  const loss=result.results.hydraulic;
  $('[data-drawing="route_forces"]').hidden=!loss?.road_loads && !loss?.route_sections?.sections?.length;
  $('[data-drawing="collapse"]').hidden=!loss?.collapse.length;
  $('[data-drawing="failure"]').hidden=!loss?.failure_cases.length;
  $('[data-drawing="settled"]').hidden=!loss?.collapse.some((entry:{settled?:{support_m?:unknown}})=>entry.settled?.support_m);
  document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(button=>{
    const spec=drawingSpec(button.dataset.drawing!);
    if(spec)button.textContent=spec.label;
  });
}
document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(b=>b.onclick=()=>{if(resultModel)showDrawing(b.dataset.drawing as DrawingKind,resultModel,drawingToken)});
$('#zoom-in').onclick=()=>setZoom(1.25);$('#zoom-out').onclick=()=>setZoom(.8);$('#zoom-reset').onclick=resetView;
drawingCircuitSelect.onchange=()=>{if(resultModel)showDrawing(drawingKind,resultModel,drawingToken,{circuit:drawingCircuitSelect.value})};
drawingRouteSelect.onchange=()=>{if(resultModel)showDrawing('route_forces',resultModel,drawingToken,{section:Number(drawingRouteSelect.value)})};
retryDrawing.onclick=()=>{if(resultModel)void showDrawing(drawingKind,resultModel,drawingToken)};
drawingPng.onclick=()=>{
 const url=drawingUrls[drawingKey(drawingKind,drawingCircuit,drawingSection)];
 if(!resultModel||!url)return;
 const circuit=drawingCircuit?`-${drawingCircuit}回路`:'';
 const title=drawingSection?routeFigureName(drawingSection):drawingFileName(drawingKind);
 void savePreview(drawingPng,url,`${projectFileStem(resultModel)}${circuit}-${title}.png`);
};
$('#drawing-export').onclick=()=>{
  const button=$('#drawing-export');
  if(!drawingSpec(drawingKind)?.cad)return;
  button.dataset.export=drawingKind+'_dxf';
  exportFile(button,drawingCircuit);
};
const viewport=$('#drawing-viewport');
viewport.addEventListener('wheel',(e: WheelEvent)=>{if(!$('#drawing-image').getAttribute('src'))return;e.preventDefault();setZoom(e.deltaY<0?1.12:1/1.12)},{passive:false});
viewport.addEventListener('pointerdown',(e: PointerEvent)=>{if(e.button!==0||!$('#drawing-image').getAttribute('src'))return;dragging=true;dragStartX=e.clientX-drawingX;dragStartY=e.clientY-drawingY;viewport.setPointerCapture(e.pointerId);viewport.classList.add('dragging')});
viewport.addEventListener('pointermove',(e: PointerEvent)=>{if(dragging){drawingX=e.clientX-dragStartX;drawingY=e.clientY-dragStartY;applyView()}});
function endDrag(){dragging=false;viewport.classList.remove('dragging')}
viewport.addEventListener('pointerup',endDrag);viewport.addEventListener('pointercancel',endDrag);

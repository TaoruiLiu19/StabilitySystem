const engineeringKinds = [['loading','装载布置图'],['beam_forces','纵梁受力简图'],['moment','弯矩图'],['shear','切向力图'],['deflection','变形图']];
const engineeringDrawingNames: Record<string,string>=Object.fromEntries(engineeringKinds);
function drawingFileName(kind: string):string {
 return engineeringDrawingNames[kind]??drawingSpec(kind)?.desktop_stem;
}
function exportPath(kind: string, circuit='', section=0): string {
 const query=new URLSearchParams();
 if(circuit)query.set('circuit',circuit);
 if(section)query.set('section',String(section));
 return '/api/export/'+kind+(query.size?`?${query}`:'');
}
async function exportFile(button: HTMLButtonElement, circuit=''){
 if(!editor.resultModel||!button.dataset.export)return;
 const kind=button.dataset.export, snapshot=structuredClone(editor.resultModel), current=editor.revision;
 const message: HTMLElement = button.closest('[data-export-scope]')?.querySelector('[data-export-status]')??$('#export-message');
 const isCad=kind.endsWith('_dxf');
 const namedFiles:Record<string,string>={report:'计算报告.docx',route_csv:'路段工况明细.csv',beam_csv:'纵梁截面明细.csv',settled_csv:'失压静载明细.csv',axle_csv:'逐轴与逐悬架静载.csv',review_zip:'复核资料.zip'};
 const filename=namedFiles[kind]??drawingFileName(kind.replace(/_dxf$/,''))+(isCad?'.dxf':'.png');
 button.disabled=true;
 message.textContent=kind==='review_zip'?'正在汇集报告与图纸…':'正在生成文件…';
 try{
  const response=await WorkbenchApi.post(exportPath(kind,circuit), snapshot);
  if(!response.ok){const data=await response.json();throw Error(String(data.error||'导出失败').includes('导出需要安装')?'缺少出图组件，请参阅使用手册。':friendlyError(data.error||'导出失败'))}
  const blob=await response.blob();
  if(current!==editor.revision)return;
  const status=await saveExport(blob,projectFileStem(snapshot)+(circuit?`-${circuit}回路`:'')+'-'+filename);
  if(current===editor.revision)message.textContent=status;
 }catch(error){
  if(current===editor.revision)message.textContent='导出失败：'+error.message;
 }finally{
  if(kind!=='review_zip'||current===editor.revision)button.disabled=false;
 }
}

async function saveExport(blob:Blob,filename:string):Promise<string>{
 const api=desktopProjects();
 if(api?.save_export){
  const data=await new Promise<string>((resolve,reject)=>{
   const reader=new FileReader();
   reader.onload=()=>resolve(String(reader.result).split(',',2)[1]);
   reader.onerror=()=>reject(Error('无法读取生成的文件。'));
   reader.readAsDataURL(blob);
  });
  const saved=await api.save_export(filename,data);
  if(saved?.error)throw Error(saved.error);
  return saved?.name?`已保存 ${saved.name}`:'已取消保存。';
 }
 const url=URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=url;
 link.download=filename;
 link.click();
 setTimeout(()=>URL.revokeObjectURL(url),600000);
 return '已发起下载。';
}
async function savePreview(control:HTMLElement,url:string,filename:string){
 if(control.getAttribute('aria-disabled')==='true')return;
 const message=control.closest('[data-export-scope]')?.querySelector('[data-export-status]')!;
 const current=editor.revision;
 control.setAttribute('aria-disabled','true');
 try{
  const response=await fetch(url);
  if(!response.ok)throw Error('请重新打开图纸预览。');
  const status=await saveExport(await response.blob(),filename);
  if(current===editor.revision)message.textContent=status;
 }catch(error){
  if(current===editor.revision)message.textContent='导出失败：'+error.message;
 }finally{
  control.removeAttribute('aria-disabled');
 }
}
function linkPreview(link:HTMLAnchorElement,url:string,filename:string){
 link.href=url;
 link.download=filename;
 link.onclick=event=>{
  if(!desktopProjects()?.save_export)return;
  event.preventDefault();
  void savePreview(link,url,filename);
 };
}
async function saveCalculationData(event:MouseEvent){
 if(!editor.resultModel)return;
 const current=editor.revision;
 const button=event.currentTarget as HTMLButtonElement;
 const message=$('#export-message');
 const {drawing_catalog: _drawingCatalog, ...data}=editor.result;
 const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});
 button.disabled=true;
 try{
  const status=await saveExport(blob,projectFileStem(editor.resultModel)+'-计算结果.json');
  if(current===editor.revision)message.textContent=status;
 }catch(error){
  if(current===editor.revision)message.textContent='导出失败：'+error.message;
 }finally{
  button.disabled=false;
 }
}

function projectFileStem(input:Model|null):string {
 const name=String(input?.case_name||'运输模型').replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').replace(/[. ]+$/g,'')||'运输模型';
 return (trainingModel(input)?'练习-':'')+name;
}
function download(name,data){let a=document.createElement('a');let url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),600000)}

let recoveryPage:[]|[string]=[];
let recoveryWork=Promise.resolve(),recoveryTimer:number|undefined,recoverySource='',bridgeConnected=false;
const projectDialog=document.querySelector<HTMLDialogElement>('#project-unsaved')!;
const reviewVerifyDialog=document.querySelector<HTMLDialogElement>('#review-verify')!;
const recoveryDialog=document.querySelector<HTMLDialogElement>('#project-recovery')!;
let recoveryItems:RecoveryItem[]=[],selectedRecovery='',recoveryLoading=false;
let verifiedReview:ReviewVerification|null=null;
function desktopProjects():ProjectBridge|undefined {
 const api=window.pywebview?.api;
 return typeof api?.open_project==='function'?api:undefined;
}
function paintProjectState(message='',error=false){
 const status: HTMLElement=$('#project-file-status');
 status.textContent=message||(editor.projectLocation?`${editor.projectLocation.name} · ${editor.changed?'未保存':'已保存'}`:editor.changed?'模型尚未保存':'');
 status.title=message||(editor.projectLocation?.path??'');
 status.classList.toggle('project-error',error);
}
function queueRecovery(work:()=>Promise<void>,failure:string){
 recoveryWork=recoveryWork.then(work).catch(()=>paintProjectState(failure,true));
 return recoveryWork;
}
function recoverySnapshot(){
 const model={...structuredClone(editor.model),format:MODEL_FORMAT,schema_version:MODEL_VERSION};
 if(editor.axleCountPending)alignLayoutRows(model);
 WorkbenchApi.checkNumbers(model);
 return {model,page,source_name:editor.projectLocation?.name||recoverySource};
}
function forgetReloadDraft(){
 try{sessionStorage.removeItem(reloadDraftKey)}
 catch{paintProjectState('无法清理重载暂存，请在刷新前保存工程。',true)}
}
function scheduleRecovery(){
 if(!editor.changed||recoveryTimer!==undefined||typeof desktopProjects()?.write_recovery!=='function')return;
 recoveryTimer=window.setTimeout(()=>{
  recoveryTimer=undefined;
  void queueRecovery(async()=>{
   const api=desktopProjects();
   if(!editor.changed||!api)return;
   const draft=recoverySnapshot();
   const response=await api.write_recovery(draft.model,draft.page,draft.source_name,...recoveryPage);
   if(response?.error)throw Error(response.error);
   forgetReloadDraft();
  },'无法保存自动草稿，请手动保存模型。');
 },500);
}
function stopRecoveryTimer(){
 window.clearTimeout(recoveryTimer);
 recoveryTimer=undefined;
}
function clearActiveRecovery(){
 stopRecoveryTimer();
 const api=desktopProjects();
 if(typeof api?.clear_recovery!=='function')return recoveryWork;
 return queueRecovery(async()=>{
  const response=await api.clear_recovery(...recoveryPage);
  if(response?.error)throw Error(response.error);
  forgetReloadDraft();
 },'无法清理上次的自动草稿。');
}
function checkOpenedProject(data:Model):Model {
 if(!data||Array.isArray(data)||typeof data!=='object')throw Error('模型格式无效');
 if(data.format!=null&&data.format!==''&&data.format!==MODEL_FORMAT)throw Error('请选择稳行模型文件');
 if('stability_kind' in data&&!['draft','case'].includes(data.stability_kind))throw Error('不支持的工程状态');
 const version='schema_version' in data?Number(importedDecimal(data.schema_version)):1;
 if(!Number.isInteger(version)||version<1)throw Error('模型版本信息无效');
 if(version>MODEL_VERSION)throw Error('此模型由更新版本保存，请升级软件后打开');
 if(data.format!==MODEL_FORMAT&&!legacyProjectKeys.some(key=>Object.prototype.hasOwnProperty.call(data,key)))throw Error('请选择包含输入参数的稳行模型文件。');
 return data;
}
namespace ProjectSnapshots {
  export function forSave(input:Model, pending:boolean) {
    const snapshot={...calculationInput(structuredClone(input)), k1:FIXED_K1,
      format:MODEL_FORMAT, schema_version:MODEL_VERSION, saved_at:new Date().toISOString()};
    if('stability_kind' in snapshot)snapshot.stability_kind=editor.resultModel&&input===editor.model?'case':'draft';
    if(pending) alignLayoutRows(snapshot);
    WorkbenchApi.checkNumbers(snapshot);
    return snapshot;
  }
}

async function saveModel(saveAs=false):Promise<boolean>{
 const snapshot=ProjectSnapshots.forSave(editor.model, editor.axleCountPending);
 const api=desktopProjects(), observed=editor.editVersion;
 if(!api){
  download(projectFileStem(snapshot)+'.stab_model',snapshot);
  paintProjectState('请在下载位置核对文件');
  return false;
 }
 const file=await api.save_project(snapshot,saveAs,editor.projectLocation?.binding??null);
 if(!file)return false;
 editor.saved(file, observed, FIXED_K1);
 paintProjectState();
 if(!editor.changed)await clearActiveRecovery();
 return !editor.changed;
}
async function confirmProjectChange(action:string):Promise<boolean>{
 if(!editor.changed)return true;
 $('#project-unsaved-message').textContent=`${action}前是否保存修改？`;
 const choice=await new Promise<string>(resolve=>{
  const listeners=new AbortController();
  const finish=(event:Event,value:string)=>{
   event.preventDefault();
   listeners.abort();
   projectDialog.close(value);
   resolve(value);
  };
  projectDialog.addEventListener('submit',event=>{
   const button=(event as SubmitEvent).submitter as HTMLButtonElement|null;
   finish(event,button?.value||'keep');
  },{signal:listeners.signal});
  projectDialog.addEventListener('cancel',event=>finish(event,'keep'),{signal:listeners.signal});
  projectDialog.showModal();
 });
 if(choice==='save')return saveModel();
 return choice==='discard';
}
async function projectAction(work:()=>Promise<void>){
 try{await editor.projectAction(work)}catch(error){paintProjectState(friendlyError(error.message),true)}
}
function prepareProject(input:Model){
 const prepared=normalizeModel(checkOpenedProject(input));
 // Only compare a supplied value on import. During live editing n2 is derived.
 if(standardInput(prepared)){
  if(input.n2!=null&&input.n2!==''){
   const n2=importedDecimal(input.n2);
   if(n2===undefined)throw Error('n2 请填写有效数字');
   if(prepared.n2!==undefined&&Number(n2)!==prepared.n2)
    throw Error('编点轴数 n1 + n2 必须等于总轴数 n');
  }
  if(input.yg_mm!=null&&!['number','string'].includes(typeof input.yg_mm))
   throw Error('yg_mm 请填写有效数字');
 }
 return prepared;
}
function displayProject(input:Model,location:ProjectLocation|null,recovered?:RecoveryRecord){
 installProject(prepareProject(input),location,recovered);
}
function installCopy(prepared:Model,edited=false){
 return commitProjectSwitch(async()=>desktopProjects()?.clear_project(),()=>installProject(prepared,null,undefined,edited));
}
function installProject(input:Model,location:ProjectLocation|null,recovered?:RecoveryRecord,edited=!!recovered){
 inputIssuesRequested=false;
 paintInputIssues([]);
 editor.replaceModel(input,location,edited);
 recoverySource=recovered?.source_name??'';
 page=recovered&&availablePages().includes(recovered.page)?recovered.page:0;
 overviewMode=false;invalidKeys=new Set();
 $('#toggle-view').textContent='分组总览';
 if(!recovered)void clearActiveRecovery();
 $('#back-input').click();refreshModelView();
 $('#status').textContent='待计算';$('#status').className='status';
 $('#page-error').hidden=true;
 render();paintProjectState();
}
function newModel(){return projectAction(async()=>{
 if(!await confirmProjectChange('新建模型'))return;
 await installCopy(prepareProject(blankModel()));
 $('#field-case_name')?.focus();
})}
async function commitProjectSwitch(commit:()=>Promise<unknown>, install:()=>void){
 const version=editor.editVersion;
 const previous=document.body.inert;
 document.body.inert=true;
 try{
  await commit();
  if(version!==editor.editVersion)throw Error('当前工程已修改，已保留修改，请另存为新文件。');
  install();
 }finally{document.body.inert=previous}
}
function openModel(){
 const api=desktopProjects();
 if(!api){if(!editor.projectBusy)$('#file').click();return}
 return projectAction(async()=>{
  if(!await confirmProjectChange('打开其他模型'))return;
  const version=editor.editVersion;
  const file=await (api.preview_project && api.confirm_project ? api.preview_project() : api.open_project());
  if(!file)return;
  if(version!==editor.editVersion)throw Error('打开期间当前工程已修改，已取消切换。');
  const input=prepareProject(file.model);
  await commitProjectSwitch(async()=>{
   if('token' in file)await api.confirm_project!(file.token as string);
  },()=>installProject(input,file.as_copy?null:file));
 });
}

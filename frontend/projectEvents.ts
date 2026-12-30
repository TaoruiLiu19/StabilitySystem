function showReviewVerifyStatus(message='',error=false){
 const status=$('#review-verify-status');
 status.textContent=message;
 status.classList.toggle('error',error);
}
function openReviewVerify(){
 if(editor.projectBusy||reviewVerifyDialog.open)return;
 verifiedReview=null;
 showReviewVerifyStatus();
 $('#review-verify-details').hidden=true;
 $('#review-verify-open').hidden=true;
 $('#settings').focus();
 reviewVerifyDialog.showModal();
}
$('#review-verify-choose').onclick=()=>projectAction(async()=>{
 const api=desktopProjects();
 if(!reviewVerifyDialog.open||!api?.verify_review)return;
 const choose=$('#review-verify-choose'),close=$('#review-verify-close');
 verifiedReview=null;
 $('#review-verify-details').hidden=true;
 $('#review-verify-open').hidden=true;
 choose.disabled=close.disabled=true;
 showReviewVerifyStatus('请选择资料包。选定后将核对文件并复算。');
 try{
  const review=await api.verify_review();
  if(!review){showReviewVerifyStatus();return}
  if('error' in review){showReviewVerifyStatus(review.error,true);return}
  verifiedReview=review;
  $('#review-verify-project').textContent=review.project_name;
  $('#review-verify-name').textContent=review.archive_name;
  $('#review-verify-date').textContent=new Date(review.exported_at_utc).toLocaleString('zh-CN',{hour12:false});
  $('#review-verify-files').textContent=`${review.file_count} 个文件与清单一致`;
  const engine=$('#review-verify-engine'),replay=$('#review-verify-replay');
  engine.textContent=review.same_engine?'与导出时一致':'与导出时不同';
  engine.classList.toggle('review-difference',!review.same_engine);
  replay.textContent=review.replay==='match'?'结果、步骤和提示均一致':
   review.replay==='different'?`存在差异（${review.differences.join('、')}）`:review.reason;
  replay.classList.toggle('review-difference',review.replay!=='match');
  $('#review-verify-details').hidden=false;
  $('#review-verify-open').hidden=!review.model;
  showReviewVerifyStatus(review.replay==='match'?'核验完成。':'文件核验通过，请查看复算对比。');
 }catch(error){
  showReviewVerifyStatus(friendlyError(String(error.message||'无法核验这份资料')),true);
 }finally{
  choose.disabled=close.disabled=false;
  choose.focus();
 }
});
reviewVerifyDialog.addEventListener('cancel',event=>{if(editor.projectBusy)event.preventDefault()});
$('#review-verify-open').onclick=()=>projectAction(async()=>{
 if(!reviewVerifyDialog.open||!verifiedReview?.model)return;
 let input:Model;
 try{input=prepareProject(verifiedReview.model)}
 catch(error){showReviewVerifyStatus(friendlyError(error.message),true);return}
 reviewVerifyDialog.close();
 if(!await confirmProjectChange('载入模型副本')){
  reviewVerifyDialog.showModal();
  return;
 }
 await installCopy(input);
 verifiedReview=null;
 paintProjectState('已载入模型副本');
 $('#field-case_name')?.focus();
});
$('#new-model').onclick=newModel;
$('#open-model').onclick=openModel;
$('#save').onclick=()=>projectAction(async()=>{await saveModel()});
$('#save-as').onclick=()=>projectAction(async()=>{await saveModel(true)});
$('#file').onchange=e=>{
 const input=e.target as HTMLInputElement, file=input.files?.[0];
 input.value='';
 if(!file)return;
 projectAction(async()=>{
   const data=prepareProject(await WorkbenchApi.readProject(file));
   if(await confirmProjectChange('打开其他模型'))await installCopy(data);
 });
};
let closingWindow=false;
const reloadDraftKey='wenxing.pending-reload';
(window as any).requestProjectClose=async(nativeClose=false):Promise<boolean>=>{
 if(editor.projectBusy)return false;
 let allowed=false;
 await projectAction(async()=>{
  const version=editor.editVersion;
  if(!await confirmProjectChange('关闭工作台'))return;
  await clearActiveRecovery();
  if(version!==editor.editVersion){
   scheduleRecovery();
   paintProjectState('关闭期间出现新修改，已取消关闭。');
   return;
  }
  // No more edits between returning permission and native destruction.
  if(nativeClose){closingWindow=true;document.body.inert=true}
  allowed=true;
 });
 return allowed;
};
async function attachDocument(api:ProjectBridge){
 let pending:string|null=null;
 try{pending=sessionStorage.getItem(reloadDraftKey)}
 catch{paintProjectState('重载暂存不可用，请在刷新前保存工程。',true)}
 // The desktop browsing context survives reloads, including when storage is disabled.
 const sequence=Number(/^wenxing:(\d+)$/.exec(window.name)?.[1]||0)+1;
 window.name='wenxing:'+sequence;
 recoveryPage=[sequence+':'+crypto.randomUUID()];
 if(!pending){
  const reply=await api.project_ui_ready(null,...recoveryPage);
  if(reply?.error)throw Error(reply.error);
  return;
 }
 const draft=JSON.parse(pending);
 await editor.projectAction(async()=>{
  document.body.inert=true;
  try{
   const reply=await api.project_ui_ready(draft,...recoveryPage);
   if(reply?.error)return; // A newer document owns this handoff.
   forgetReloadDraft();
  }catch{
   // This is the previous editor snapshot, possibly still incomplete.
   // Keep the handoff until a checkpoint, explicit save or discard succeeds.
   installProject(checkOpenedProject(draft.model),null,draft,true);
   paintProjectState('草稿移交失败，已保留最新修改，请另存工程。',true);
  }finally{document.body.inert=false}
 });
}
function connectProjectBridge(){
 const api=desktopProjects();
 $('#save-as').hidden=!api;
 $('[data-menu="review"]').hidden=typeof api?.verify_review!=='function';
 $('[data-menu="recovery"]').hidden=typeof api?.list_recovery!=='function';
 if(!api||bridgeConnected)return;
 bridgeConnected=true;
 attachDocument(api).then(()=>{
  scheduleRecovery();
  return refreshRecovery(true);
 }).catch(error=>paintProjectState(friendlyError(error.message),true));
}
window.addEventListener('pywebviewready',connectProjectBridge);
connectProjectBridge();
window.addEventListener('beforeunload',event=>{
 if(!editor.changed||closingWindow||document.body.classList.contains('hosted'))return;
 if(desktopProjects()){
  try{sessionStorage.setItem(reloadDraftKey,JSON.stringify(recoverySnapshot()));return}
  catch{paintProjectState('重载前无法暂存修改，请手动保存。',true)}
 }
 event.preventDefault();event.returnValue='';
});
document.addEventListener('keydown',event=>{
 if(!(event.ctrlKey||event.metaKey)||event.altKey||projectDialog.open||recoveryDialog.open||reviewVerifyDialog.open||practiceDialog.open||supportConversionDialog.open||routeImportDialog.open||!desktopProjects())return;
 const key=event.key.toLowerCase();
 if(!['s','o','n'].includes(key))return;
 event.preventDefault();
 if(key==='s')projectAction(async()=>{await saveModel(event.shiftKey)});
 if(key==='o')openModel();
 if(key==='n')newModel();
});

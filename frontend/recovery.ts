function showRecoveryStatus(message='',error=false){
 const status=$('#recovery-status');
 status.textContent=message;
 status.classList.toggle('error',error);
}
function updateRecoverySelection(){
 const item=recoveryItems.find(row=>row.id===selectedRecovery);
 $('#recovery-restore').disabled=recoveryLoading||!item||!!item.error;
 $('#recovery-discard').disabled=recoveryLoading||!item;
 document.querySelectorAll<HTMLButtonElement>('#recovery-list [data-recovery-id]').forEach(button=>{
  button.disabled=recoveryLoading;
  button.setAttribute('aria-pressed',String(button.dataset.recoveryId===selectedRecovery));
 });
}
function renderRecoveryItems(){
 if(!recoveryItems.some(item=>item.id===selectedRecovery))selectedRecovery=recoveryItems[0]?.id||'';
 $('#recovery-list').innerHTML=recoveryItems.map(item=>{
  const date=item.saved_at?new Date(item.saved_at).toLocaleString('zh-CN',{hour12:false}):'';
  const details=item.error||[date,item.source_name?'原文件 '+item.source_name:'尚未保存为模型'].filter(Boolean).join(' · ');
  return `<button type="button" data-recovery-id="${esc(item.id)}"><strong>${esc(item.title||'无法读取的草稿')}</strong><span>${esc(details)}</span></button>`;
 }).join('');
 updateRecoverySelection();
}
async function refreshRecovery(offer=false){
 const api=desktopProjects();
 if(typeof api?.list_recovery!=='function'||recoveryLoading)return;
 recoveryLoading=true;
 updateRecoverySelection();
 if(recoveryDialog.open)showRecoveryStatus('正在读取草稿…');
 try{
  const response=await api.list_recovery();
  if(!Array.isArray(response))throw Error(response.error);
  recoveryItems=response;
  showRecoveryStatus(response.length?'':'没有待恢复的工程草稿。');
  if(offer&&response.length&&!editor.changed&&!editor.projectLocation&&!editor.projectBusy&&!document.querySelector('dialog[open]')&&$('#basis-modal').hidden){
   recoveryDialog.showModal();
  }
 }catch(error){
  recoveryItems=[];
  showRecoveryStatus(String(error.message||'无法读取工程草稿。'),true);
 }finally{
  recoveryLoading=false;
  renderRecoveryItems();
 }
}
function openProjectRecovery(){
 if(editor.projectBusy||recoveryDialog.open)return;
 $('#settings').focus();
 recoveryDialog.showModal();
 void refreshRecovery();
}
$('#recovery-list').onclick=event=>{
 const row=(event.target as HTMLElement).closest<HTMLButtonElement>('[data-recovery-id]');
 if(row){
  selectedRecovery=row.dataset.recoveryId||'';
  updateRecoverySelection();
 }
};
$('#recovery-discard').onclick=()=>projectAction(async()=>{
 if(!recoveryDialog.open||!selectedRecovery||recoveryLoading)return;
 const response=await desktopProjects()?.discard_recovery(selectedRecovery,...recoveryPage);
 if(response&&'cancelled' in response)return;
 if(response&&'error' in response){showRecoveryStatus(response.error,true);return}
 await refreshRecovery();
});
$('#recovery-restore').onclick=()=>projectAction(async()=>{
 const api=desktopProjects(), key=selectedRecovery;
 if(!recoveryDialog.open||!api||!key||recoveryLoading)return;
 recoveryDialog.close();
 if(!await confirmProjectChange('恢复草稿')){
  recoveryDialog.showModal();
  return;
 }
 stopRecoveryTimer();
 recoveryLoading=true;
 updateRecoverySelection();
 $('#recovery-close').disabled=true;
 showRecoveryStatus('正在恢复草稿…');
 recoveryDialog.showModal();
 try{
  await recoveryWork;
  const preview=await api.preview_recovery(key);
  if('error' in preview)throw Error(preview.error);
  const input=prepareProject(preview.model);
  const record=api.confirm_recovery
   ?await api.restore_recovery(key,preview.digest,true)
   :await api.restore_recovery(key,preview.digest);
  if('error' in record)throw Error(record.error);
  // Keep the modal edit barrier until the old draft can no longer replace a newer checkpoint.
  try{
   installProject(input,null,record);
   if(api.confirm_recovery){
    stopRecoveryTimer();
    const response=await api.confirm_recovery(key,preview.digest,...recoveryPage);
    if(response?.error)throw Error(response.error);
   }
  }finally{
   recoveryDialog.close();
   scheduleRecovery();
  }
  paintProjectState('已恢复草稿 · 待保存');
  $('#step-title')?.scrollIntoView({block:'nearest'});
 }catch(error){
  scheduleRecovery();
  if(recoveryDialog.open)showRecoveryStatus(String(error.message||'无法恢复工程草稿。'),true);
  else paintProjectState('草稿副本已载入，接管未确认，请另存为新文件。',true);
 }finally{
  recoveryLoading=false;
  $('#recovery-close').disabled=false;
  updateRecoverySelection();
 }
});
recoveryDialog.addEventListener('cancel',event=>{if(editor.projectBusy)event.preventDefault()});

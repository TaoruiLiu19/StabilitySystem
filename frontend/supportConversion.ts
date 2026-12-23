const supportConversionDialog=document.querySelector<HTMLDialogElement>('#support-conversion')!;
const supportConversionForm=document.querySelector<HTMLFormElement>('#support-conversion-form')!;
let conversionRequest=0;
let supportConversion: {result:SupportConversion; modelRevision:number}|null=null;
function resetSupportConversion(){
 conversionRequest++;
 supportConversion=null;
 $('#support-conversion-status').textContent='';
 $('#support-conversion-status').classList.remove('error');
 $('#support-conversion-preview').hidden=true;
 $('#support-conversion-apply').disabled=true;
}
function openSupportConversion(){
 if(supportConversionDialog.open)return;
 supportConversionForm.reset();
 resetSupportConversion();
 supportConversionDialog.showModal();
}
supportConversionForm.oninput=resetSupportConversion;
$('#support-conversion-close').onclick=()=>supportConversionDialog.close();
supportConversionForm.onsubmit=async event=>{
 event.preventDefault();
 resetSupportConversion();
 const request=conversionRequest, current=editor.revision;
 const active=()=>request===conversionRequest&&current===editor.revision&&supportConversionDialog.open;
 const status=$('#support-conversion-status');
 const form=new FormData(supportConversionForm);
 const payload={
  n:editor.model.n,a_m:editor.model.a_m,beam_cargo_xg_mm:editor.model.beam_cargo_xg_mm,
  reference:form.get('reference'),position_unit:form.get('position_unit'),
  positions:String(form.get('positions')??'').trim(),
  elevations:String(form.get('elevations')??'').trim(),height_unit:form.get('height_unit')
 };
 status.textContent='正在换算…';
 try{
  const response=await WorkbenchApi.post('/api/beam-support-conversion', payload);
  const result=await response.json() as SupportConversion&{error?:string};
  if(!active())return;
  if(!response.ok)throw Error(friendlyError(result.error||'坐标换算失败'));
  const metres=(value:number)=>Number(value.toFixed(6));
  $('#support-conversion-reference').textContent=`车架计算长度 ${metres(result.length_m)} m · 货物重心距前端 ${metres(result.cargo_x_m)} m。下表按车头至车尾排序，高差以首尾托架底面连线为准。`;
  $('#support-conversion-preview tbody').innerHTML=result.supports.map(point=>`<tr><th scope="row">${point.source_row}</th><td>${point.source_offset} ${esc(payload.position_unit)}</td><td>${metres(point.x_m)}</td><td>${Number(point.offset_mm.toFixed(3))}</td></tr>`).join('');
  $('#support-conversion-preview').hidden=false;
  $('#support-conversion-apply').disabled=false;
  status.textContent='';
  supportConversion={result,modelRevision:current};
 }catch(error){
  if(!active())return;
  status.textContent=error instanceof TypeError?'暂时无法连接计算服务。':String(error.message||'无法完成坐标换算');
  status.classList.add('error');
 }
};
$('#support-conversion-apply').onclick=()=>{
 if(!supportConversion||supportConversion.modelRevision!==editor.revision||!supportConversionDialog.open)return;
 const values=supportConversion.result.fields;
 const next={...editor.model};
 for(const key of ['beam_front_m','beam_rear_m','beam_extra_supports'] as const){
  next[key]=values[key];
  invalidKeys.delete(key);
 }
 resetSupportConversion();
 supportConversionDialog.close();
 applyEdit(next);
 render();
 showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
 focusInvalidField('beam_front_m');
};

// Only a parent with the transferred channel receives the document state.
function connectEmbedded(){
 if(parent===window||new URLSearchParams(location.search).get('embedded')!=='1')return;
 document.body.classList.add('hosted');
 function connect(event:MessageEvent){
  if(event.source!==parent||event.data?.type!=='stability:connect'||!event.ports[0])return;
  window.removeEventListener('message',connect);
  const port=event.ports[0];
  document.body.classList.toggle('host-header',event.data.header);
  document.body.classList.toggle('host-nav',event.data.navigation);
  const state=()=>({model:{...recoverySnapshot().model,stability_kind:editor.resultModel?'case':'draft'},changed:editor.changed,
                    revision:editor.editVersion,page,pages:availablePages()});
  const load=(input:Model)=>{
    displayProject(input,null);
    return state();
  };
  async function request({action,value}){
    switch(action){
      case 'state':return state();
      case 'load':return load(value);
      case 'page':
        if(!availablePages().includes(value))throw Error('该参数页不可用');
        $('#back-input').click();
        openInputPage(value);
        return state();
      case 'calculate':{
        if($('#calculate').disabled)throw Error('正在计算');
        const version=editor.editVersion;
        await run();
        if(version!==editor.editVersion)throw Error('参数已变化，请重新计算');
        if(!editor.result)throw Error($('#input-error').hidden?
          $('#input-checklist-list').textContent||'请核对输入':$('#input-error').textContent);
        return editor.result;
      }
      case 'export':{
        if(!editor.resultModel)throw Error('请先计算当前工程');
        if(!/^[a-z_]+$/.test(value.kind))throw Error('导出类型无效');
        const version=editor.editVersion;
        const response=await WorkbenchApi.post(exportPath(value.kind,value.circuit,value.section),editor.resultModel);
        if(!response.ok)throw Error((await response.json()).error);
        const blob=await response.blob();
        if(version!==editor.editVersion)throw Error('工程已改变，导出已取消');
        return blob;
      }
      default:throw Error('不支持的工作台请求');
    }
  }
  try{
    if(event.data.initial!=null)load(event.data.initial);
    editor.onChange=()=>queueMicrotask(()=>port.postMessage({event:'changed',value:state()}));
    port.onmessage=async({data})=>{
      try{port.postMessage({id:data.id,value:await request(data)})}
      catch(e){port.postMessage({id:data.id,error:e.message})}
    };
    port.postMessage({id:0,value:state()});
    window.addEventListener('pagehide',()=>{port.close();clearDrawings()},{once:true});
  }catch(e){port.postMessage({id:0,error:e.message})}
 }
 window.addEventListener('message',connect);
}
connectEmbedded();

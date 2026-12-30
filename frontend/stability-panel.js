// Host entry. All editor markup, focus, global listeners and CSS belong to the child document.
(() => {
  const defaultURL = new URL('./',document.currentScript.src)
  window.mountStability = function(container, options = {}) {
    const url = new URL(options.url || defaultURL, document.baseURI)
    url.searchParams.set('embedded','1')
    const frame = document.createElement('iframe')
    frame.title = '运输稳定性校核'
    frame.style.cssText = 'display:block;width:100%;height:100%;border:0'
    const {port1,port2} = new MessageChannel()
    const pending = new Map()
    let id=0, disposed=false
    const ready = new Promise((resolve,reject) => pending.set(0,{resolve,reject}))
    function dispose(error) {
      if(disposed) return
      disposed=true
      clearTimeout(timer)
      for(const call of pending.values()) call.reject(error)
      pending.clear()
      port1.close()
      port2.close()
      frame.remove()
    }
    const timer = setTimeout(()=>dispose(Error('工作台连接超时')),30000)
    port1.onmessage = ({data}) => {
      if(data.event==='changed') { options.changed?.(data.value); return }
      const call=pending.get(data.id)
      if(!call)return
      pending.delete(data.id)
      if(data.id===0)clearTimeout(timer)
      if(data.error) {
        call.reject(Error(data.error))
        if(data.id===0)dispose(Error(data.error))
      } else call.resolve(data.value)
    }
    async function send(action,value) {
      await ready
      if(disposed)throw Error('工作台已销毁')
      return new Promise((resolve,reject)=>{
        const request=++id
        port1.postMessage({id:request,action,value})
        pending.set(request,{resolve,reject})
      })
    }
    const controller = {
      ready, state:()=>send('state'), load:model=>send('load',model),
      calculate:()=>send('calculate'), page:index=>send('page',index),
      export:(kind,filters={})=>send('export',{kind,...filters}),
      destroy:()=>dispose(Error('工作台已销毁'))
    }
    frame.onload=()=>{
      if(disposed)return
      frame.onload=()=>dispose(Error('工作台已重载，请重新挂载'))
      try {
        frame.contentWindow.postMessage({type:'stability:connect',initial:options.initial,
          header:!!options.header,navigation:!!options.navigation},url.origin,[port2])
      } catch(e){dispose(e)}
    }
    frame.src=url.href
    container.append(frame)
    return controller
  }
})()

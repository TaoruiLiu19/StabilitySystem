namespace WorkbenchApi {
  export async function readProject(file:File):Promise<Model> {
    // Read editable files locally, including files larger than a calculation
    // request. Keep numeric tokens for the top-level layout counts only.
    const counts=new WeakMap<object,Map<string,string|undefined>>();
    const model=JSON.parse(await file.text(),function(key,value,context?:{source:string}){
      if(typeof value==='number'&&(key==='column_count'||key==='circuit_count')){
        if(!counts.has(this))counts.set(this,new Map());
        counts.get(this)!.set(key,context?.source);
      }
      return value;
    });
    let needsDecoder=false;
    for(const [key,source] of counts.get(model)??[]){
      if(source===undefined)needsDecoder=true;
      else if(/[.eE]/.test(source))
        throw Error(key==='column_count'?'悬架纵列数须为 2、3 或 4':'液压回路数须为 3、4 或 6');
    }
    if(!needsDecoder)return model;
    // Older browsers lack JSON.parse source context.
    const response=await fetch('/api/read-project',{method:'POST',body:file});
    const data=await response.json();
    if(!response.ok)throw Error(data.error);
    return data;
  }
  export function post(path: string, payload: unknown): Promise<Response> {
    return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  }
}

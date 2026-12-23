namespace WorkbenchApi {
  // JSON.stringify silently turns Infinity and NaN into null (inheritance).
  export function checkNumbers(value:unknown):void {
    if(typeof value==='number'&&!Number.isFinite(value))throw Error('模型中存在超出范围的数值');
    if(value&&typeof value==='object')Object.values(value).forEach(checkNumbers);
  }
  export async function readProject(file:File):Promise<Model> {
    // Read editable files locally, including files larger than a calculation
    // request. Capture the spelling of numbers whose JSON type matters.
    const counts=new WeakMap<object,Map<string,string|undefined>>();
    const model=JSON.parse(await file.text(),function(key,value,context?:{source:string}){
      if(typeof value==='number'&&['column_count','circuit_count','route_wind_level','axle','column'].includes(key)){
        if(!counts.has(this))counts.set(this,new Map());
        counts.get(this)!.set(key,context?.source);
      }
      return value;
    });
    let needsDecoder=false;
    function checkInteger(row:Model,key:string,message:string){
      if(!counts.get(row)?.has(key))return;
      const source=counts.get(row)!.get(key);
      if(source===undefined)needsDecoder=true;
      else if(/[.eE]/.test(source))throw Error(message);
    }
    checkInteger(model,'column_count','悬架纵列数须为 2、3 或 4');
    checkInteger(model,'circuit_count','液压回路数须为 3、4 或 6');
    if(model&&!standardInput(model)){
      if(model.route_loads_enabled&&model.route_wind_mode===windMethods[2])
        checkInteger(model,'route_wind_level','坡面侧风的风力等级须为整数');
      if(model.collapse_enabled&&Array.isArray(model.collapse_stop_properties))
        for(const row of model.collapse_stop_properties)
          for(const key of ['axle','column'])checkInteger(row,key,'分位置限位参数须选择整数轴线和纵列');
    }
    checkNumbers(model);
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

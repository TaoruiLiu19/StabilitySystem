namespace WorkbenchApi {
  // JSON.stringify silently turns Infinity and NaN into null (inheritance).
  export function checkNumbers(value:unknown):void {
    if(typeof value==='number'&&!Number.isFinite(value))throw Error('模型中存在超出范围的数值');
    if(typeof value==='number'&&Number.isInteger(value)&&!Number.isSafeInteger(value))
      throw Error('模型中的数值超出编辑器安全整数范围，请将大整数标识保存为文本');
    if(value&&typeof value==='object')Object.values(value).forEach(checkNumbers);
  }
  export async function readProject(file:File):Promise<Model> {
    const bytes=await file.arrayBuffer();
    let text:string;
    try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}
    catch{throw Error('文件无法读取为 UTF-8 JSON 模型')}
    const model=JSON.parse(text);
    checkNumbers(model);
    // Parse the validated JSON a second time only if a strict count is numeric.
    // Skip quoted strings (including escapes) and quote each number verbatim.
    // This works without reviver context and keeps large files local.
    let tokens:Model;
    function checkInteger(row:Model,key:string,message:string,index?:number){
      if(typeof row?.[key]!=='number')return;
      tokens??=JSON.parse(text.replace(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
        token=>token.startsWith('"')?token:'"'+token+'"'));
      const source=index===undefined?tokens:tokens.collapse_stop_properties[index];
      if(/[.eE]/.test(source[key])){
        if(message)throw Error(message);
        // An inactive count must remain invalid when the user enables it later.
        row[key]=source[key];
      }
    }
    checkInteger(model,'column_count','悬架纵列数须为 2、3 或 4');
    checkInteger(model,'circuit_count','液压回路数须为 3、4 或 6');
    if(model){
      const explicit=!standardInput(model);
      const wind=explicit&&model.route_loads_enabled&&model.route_wind_mode===windMethods[2];
      checkInteger(model,'route_wind_level',wind?'坡面侧风的风力等级须为整数':'');
      if(Array.isArray(model.collapse_stop_properties))
        for(const [i,row] of model.collapse_stop_properties.entries())
          for(const key of ['axle','column'])checkInteger(row,key,
            explicit&&model.collapse_enabled?'分位置限位参数须选择整数轴线和纵列':'',i);
    }
    return model;
  }
  export function post(path: string, payload: unknown): Promise<Response> {
    return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  }
}

function routeFieldVisible(key: string): boolean {
 if(!explicitLayout())return false;
 if(key==='route_loads_enabled')return true;
 if(!editor.model.route_loads_enabled)return false;
 if(key==='route_wind_kN')return editor.model.route_wind_mode===windMethods[1];
 if(key==='route_wind_height_m')return windMethods.slice(1).includes(editor.model.route_wind_mode);
 if(windTableKeys.has(key))return editor.model.route_wind_mode===windMethods[2];
 return true;
}
function columnCount(): number {return Number(String(editor.model.column_count??'2').replace('纵列',''))}
function fourCircuits(): boolean {return editor.model.circuit_count==='4回路'}
function sixCircuits(): boolean {return editor.model.circuit_count==='6回路'||editor.model.twin_trailer_enabled===true}
function usableCircuits(): string {return sixCircuits()?'ABCDEF':fourCircuits()?'ABCD':'ABC'}
function explicitLayout(): boolean {return columnCount()>2||editor.model.explicit_layout===true||fourCircuits()||sixCircuits()||editor.model.twin_trailer_enabled===true}
function availablePages(): number[] {return fields.map((_,i)=>i).filter(i=>visibleFields(fields[i]).length>0)}

function layoutSize(input=editor.model): {axles:number; columns:number}|undefined {
 const axles=Number(input.n), columns=Number(String(input.column_count??'2').replace('纵列',''));
 if(Number.isInteger(axles)&&axles>=2&&axles<=80&&[2,3,4].includes(columns))return {axles,columns};
}
function alignLayoutRows(input: Model){
 const size=layoutSize(input);
 if(!size)return;
 const {axles,columns}=size;
 const grid=input.suspension_grid, stops=input.collapse_stop_grid;
 if(Array.isArray(grid))input.suspension_grid=Array.from({length:axles},(_,i)=>
  (typeof grid[i]==='string'?grid[i].slice(0,columns):'').padEnd(columns,'?'));
 if(Array.isArray(stops)&&stops.length)input.collapse_stop_grid=Array.from({length:axles},(_,i)=>
  Array.from({length:columns},(_,j)=>stops[i]?.[j]??null));
 if(Array.isArray(input.collapse_stop_properties))input.collapse_stop_properties=input.collapse_stop_properties.filter(row=>
  row?.axle===undefined||row?.column===undefined||row.axle<=axles&&row.column<=columns);
}
function commitAxleCount(){
 if(!editor.axleCountPending)return;
 editor.axleCountPending=false;
 const next={...editor.model};
 alignLayoutRows(next);
 applyEdit(next);
}

function firstUnassignedSuspension(): {axle:number;column:number}|undefined {
 const size=layoutSize(), allowed=usableCircuits()+'-';
 if(!size)return;
 for(let axle=0;axle<size.axles;axle++)for(let column=0;column<size.columns;column++){
  const circuit=editor.model.suspension_grid?.[axle]?.[column];
  if(typeof circuit!=='string'||circuit.length!==1||!allowed.includes(circuit))return {axle,column};
 }
}

const MODEL_FORMAT = 'wenxing-stability-model', MODEL_VERSION = 6;
const legacyProjectKeys=['case_name','case_section','case_date','case_author','m1_t','m2_t','n','column_count'];
function todayISO(): string { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
// 新建模型只预置"结构性"选项，工程数值一律留空，避免误用示例数值直接计算。
const gradingDisplayDefaults:Readonly<Record<string,string|boolean>>={
 acc_on:false,beta1_mode:'严格口径',eval_boundary:'原书口径'
};
function fieldValue(key:string){
 if(key==='yg_mm'&&standardInput(editor.model))return standardOffset(editor.model.yg_mm);
 if(key==='acc_on'&&standardInput(editor.model))return editor.model.acc_on;
 return key in editor.model?editor.model[key]:gradingDisplayDefaults[key];
}
function blankModel(): Model {
  return {format: MODEL_FORMAT, schema_version: MODEL_VERSION, case_date: todayISO(), k1: FIXED_K1,
    column_count: '2纵列', mode: '三点·一点在前两点在后', shape: '矩形（箱体、变压器等）',
    manual: false, beam_enabled: false, ...gradingDisplayDefaults};
}

// Python float accepts Unicode White_Space (including NEL), but not a BOM.
function trimDecimal(value:string){
 return value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu,'');
}
const decimalZeros=document.documentElement.dataset.decimalZeros!.split(',').map(Number);
// Match finite decimal inputs accepted by Python float(), excluding JS radix literals.
function importedDecimal(value:unknown):string|number|undefined{
 if(typeof value==='number')return Number.isFinite(value)?value:undefined;
 if(typeof value!=='string')return;
 const decimal=trimDecimal(value).replace(/[^\x00-\x7f]/gu,digit=>{
  const code=digit.codePointAt(0)!;
  const zero=decimalZeros.find(start=>code>=start&&code<start+10);
  return zero===undefined?digit:String(code-zero);
 }).replace(/(?<=\d)_(?=\d)/g,'');
 if(/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(decimal)&&Number.isFinite(Number(decimal)))
  return decimal.replace(/^\+/,'').replace(/\.(?=e|$)/i,'');
}

// Only transform declared numeric cells. Preserve names, curve text, inherited
// values and application-specific markers such as "-" in the stop grid.
const nonNumericControls=new Set(['text','date','bool','select','grid','stop-grid','stop-properties',
 'springs','circuit-ratings','route-section-list','beam-zones']);
const scalarFields=fields.flatMap(group=>group.fields.filter(([, ,type])=>!nonNumericControls.has(type)));
function prepareCells(row:Model,keys:string[]){
 if(!row||typeof row!=='object')return;
 for(const key of keys){
  if(typeof row[key]==='string')row[key]=importedDecimal(row[key])??row[key];
 }
}
function prepareNumericFields(m:Model){
 prepareCells(m,scalarFields.map(([key])=>key));
 prepareCells(m,['beam_reinforcement_front_m','beam_reinforcement_rear_m','beam_reinforcement_ei']);
 prepareCells(m.circuit_suspension_limits_kN,[...'ABCDEF']);
 for(const group of 'ABCDEF')prepareCells(m.circuit_springs?.[group],['stiffness_kN_mm','rest_offset_mm']);
 if(Array.isArray(m.collapse_stop_grid)){
  for(const row of m.collapse_stop_grid)if(Array.isArray(row))prepareCells(row,Object.keys(row));
 }
 if(Array.isArray(m.collapse_stop_properties)){
  for(const row of m.collapse_stop_properties)prepareCells(row,['limit_kN','stiffness_kN_mm']);
 }
 if(Array.isArray(m.beam_reinforcements)){
  for(const row of m.beam_reinforcements)prepareCells(row,beamZoneFields.map(([key])=>key));
 }
 if(Array.isArray(m.route_sections)){
  for(const row of m.route_sections)prepareCells(row,routeSectionFields.map(([key])=>key));
 }
 for(const key of ['wind_level','route_wind_level']){
  const value=m[key];
  if(typeof value!=='string'&&typeof value!=='number')continue;
  // Route loads only accept one or two ASCII digits, unlike the main wind table.
  const level=key==='wind_level'?importedDecimal(trimDecimal(String(value)).replace(/级$/,'')):
   /^(?:\d{1,2})级?$/.test(String(value))?String(value).replace(/级$/,''):undefined;
  if(level!==undefined&&Number.isInteger(Number(level)))m[key]=Number(level)+'级';
 }
}

// A saved, incomplete selection must remain editable and fail calculation.
const pendingWind='待选择';
const twinLayout={column_count:'4纵列',circuit_count:'6回路'} as const;
function normalizeModel(input: Model): Model {
  const m: Model = structuredClone(input);
  prepareNumericFields(m);
  // Leave missing values on the wire so the solver records their source.
  if(m.k1!=null && m.k1!==''){
    const decimal=importedDecimal(m.k1);
    if(decimal===undefined||Number(decimal)<1)
      throw new Error('原模型的 k1 无效，请检查模型文件。');
    m.k1=decimal;
  }
  for(const key of ['beta1_mode','eval_boundary']){
    if(key in m&&!['严格口径','原书口径'].includes(m[key]))throw Error('计算口径无效');
  }
  // Match the column parser and circuit_groups before selecting the layout.
  const columns='column_count' in m?m.column_count:2;
  const circuits='circuit_count' in m?m.circuit_count:3;
  const count=String(columns).replace(/纵列$/,'');
  const groups=trimDecimal(String(circuits).replace(/回路$/,''));
  if(!['string','number'].includes(typeof columns)||!['2','3','4'].includes(count))
    throw Error('悬架纵列数须为 2、3 或 4');
  if(!['string','number'].includes(typeof circuits)||!['3','4','6'].includes(groups))
    throw Error('液压回路数须为 3、4 或 6');
  m.column_count=count+'纵列';
  m.circuit_count=groups+'回路';
  // Older forms also wrote placeholders for controls outside the selected layout.
  // Six-circuit coupling uses Python truthiness. A nonempty string there
  // cannot safely be interpreted as the boolean false.
  if([null,'',0].includes(m.twin_trailer_enabled)||
     (groups!=='6'&&['0','false'].includes(m.twin_trailer_enabled)))m.twin_trailer_enabled=false;
  const standard=standardInput(m);
  if(!standard){
    for(const key of ['shape','terrain']){
      if(typeof m[key]==='string'&&trimDecimal(m[key]))m[key]=trimDecimal(m[key]);
    }
  }
  for(const key of standard?['n','n1']:['n']){
    if(m[key]==null||m[key]==='')continue;
    // Some older files kept the inactive axle group's label after switching.
    if(key==='n1'&&typeof m[key]==='string'&&['不用','未填'].includes(trimDecimal(m[key]))){m[key]='';continue}
    const decimal=importedDecimal(m[key]);
    if(decimal===undefined)throw Error(key+' 请填写有效数字');
    m[key]=decimal;
  }
  // Only the solver branch that ignores a switch may read its legacy placeholders.
  const inactive=standard?['route_loads_enabled','collapse_enabled']:['manual'];
  for(const key of inactive){
    if([null,'',0,1,'0','1','false','true'].includes(m[key]))m[key]=m[key]==='true';
  }
  for(const key of ['manual','beam_enabled','acc_on','collapse_enabled','route_loads_enabled',
                    'trailer_outline_enabled','explicit_layout','twin_trailer_enabled']){
    if(!(key in m)){
      if(key!=='acc_on')m[key]=false;
    }
    else if(typeof m[key]!=='boolean')throw new Error((fieldNames[key]||key)+'必须为布尔值');
  }
  if(!('route_wind_mode' in m))m.route_wind_mode=windMethods[0];
  else if(!standard&&m.route_loads_enabled&&m.route_wind_mode!==pendingWind&&!windMethods.includes(m.route_wind_mode))
    throw Error('侧风取值方式无效');
  if(m.twin_trailer_enabled){
    if(m.column_count!==twinLayout.column_count||m.circuit_count!==twinLayout.circuit_count)
      throw Error('横向拼车须采用 4 纵列、6 回路');
    m.explicit_layout=true;
  }
  // Only blankModel supplies initial choices. An imported shape can enable wind loading.
  syncDerivedStandard(m);
  return m;
}

// ---- 各页可自由编辑；开始计算前集中校验。 ----
function standardInput(input:Model):boolean{
 return !input.explicit_layout&&!input.twin_trailer_enabled&&String(input.column_count??'2').replace('纵列','')==='2'
  && !['4','6'].includes(trimDecimal(String(input.circuit_count??'3').replace(/回路$/,'')));
}
function syncDerivedStandard(input:Model){
 if(!standardInput(input))return;
 const n=Number(input.n), n1=Number(input.n1);
 if(Number.isInteger(n)&&Number.isInteger(n1)&&n1>0&&n>n1)input.n2=n-n1;
 else delete input.n2;
}
function standardOffset(raw:unknown){
 if(raw==null||(typeof raw==='string'&&raw.trim()===''))return '0';
 return importedDecimal(raw)??raw;
}
function calculationInput(input:Model=editor.model):Model{
 const snapshot={...input};
 syncDerivedStandard(snapshot);
 if(standardInput(snapshot))snapshot.yg_mm=standardOffset(snapshot.yg_mm);
 return snapshot;
}

type Model = Record<string, any>;
type Field = [string, string, string, (string | string[])?, string?];
type Group = { title: string; desc: string; fields: Field[] };
type LessonCheck={label:string;path:(number|string)[];value:number|string|boolean;unit?:string;digits?:number;factor?:number};
type LessonPreview={state:'满足'|'不满足';topic:string;reason:string};
type Lesson={title:string;category:string;intro:string;preview?:LessonPreview;steps:string[];basis:string;checks:LessonCheck[]};
type PracticeExample={name:string;model:Model;lesson:Lesson|null};
const $ = (s: string): any => document.querySelector(s);
// Presentation aliases only: historical model enum values and calculation data stay unchanged.
function professionalText(value: unknown): string {
 let display=String(value??'');
 for(const [previous,current] of [["风力作用高度超过教材查表范围，估算沿用最高档，请复核输入风力。","侧风作用点高度超出历史参考系数表范围。估算沿用表内最高一档，请另行核实设计侧风。"],["两方案的支承求解方法或教材计算口径不同，结果分别列示。","两方案的支承求解方法或计算口径不同，结果分别列示。"],["按教材风级估算","按风级系数估算"],["教材标准三点","标准三点支承"],["教材稳定性等级","参考横向稳定性等级"],["教材几何稳定角","参考方法几何稳定角"],["教材塌点校核","参考方法塌点校核"],["教材线性模型","参考线性模型"],["教材横向分级","参考方法的横向分级"],["教材横向指标","参考方法的横向分级指标"],["教材分级下限","参考方法的横向分级下限"],["教材计算口径","参考计算口径"],["原书口径","历史参考口径"],["原书表","参考资料表"],["教材表","参考资料表"],["原程序","历史软件"],["旧软件","历史软件"],["原书","参考资料"],["教材","参考资料"]])display=display.split(previous).join(current);
 return display;
}
const fields: Group[] = [
 {title:'工程信息',desc:'填写项目名称和编制信息。',fields:[['case_name','项目名称','text'],['case_section','运输路段','text'],['case_date','编制日期','date'],['case_author','编制人','text']]},
 {title:'货物参数',desc:'按货物资料填写尺寸、质量和重心。',fields:[['m1_t','货物质量','t'],['cargo_L','货物长度','m'],['cargo_W','货物宽度','m'],['cargo_H','货物高度 / 直径','m'],['hg_m','货物重心高出车板','m','从车板上表面到货物重心的垂直距离'],['shape','货物截面形状','select',['矩形（箱体、变压器等）','圆形截面（化工反应器、油罐等）']]]},
 {title:'挂车参数',desc:'按车辆说明书填写；不确定时联系车辆提供方。',fields:[['column_count','悬架纵列数','select',['2纵列','3纵列','4纵列'],'三、四纵列自动逐悬架编点；二纵列可在「支承与编点」开启逐悬架自选编点。'],['m2_t','挂车质量','t'],['d_m','车板上表面离地高度','m'],['H2_m','挂车重心离地高度','m'],['H0_m','稳定面离地高度','m'],['n','挂车轴数','轴'],['a_m','相邻轴距','m'],['b_m','左右纵列距','m'],['column_gaps_m','相邻纵列间距','text','从左到右逐段填写，单位 m，用逗号隔开。'],['suspension_limit_kN','单悬架额定载荷','kN','采用该布置和工况下厂家给出的单悬架允许载荷。'],['Nmax_kN','允许最大轴载','kN'],['D_mm','液压缸柱塞直径','mm'],['hyd_c','油压与支承力关系：常数项','kN'],['hyd_lambda','油压与支承力关系：系数','kN/MPa'],['dmin_m','无负荷时挂车最低高度','m'],['s_tyre_m','轮胎最大下沉量','m']]},
 {title:'支承与编点',desc:'按实际油路选择编点；两组轴数之和应等于总轴数。',fields:[['explicit_layout','逐悬架自选编点','bool','与三、四纵列相同：开启后逐格选择 A/B/C 回路或停用悬架（四回路为 A–D）；关闭时按一点组/两点组轴数计算。'],['mode','编点方式','select',['三点·一点在前两点在后','三点·两点在前一点在后']],['n1','一点组轴数','轴'],['n2','两点组轴数','轴'],['xg_mm','重心纵向偏移','mm','以挂车轴线中点为零，向前为正。'],['yg_mm','重心横向偏移','mm','当前计算方法仅支持重心位于横向中心，请填写 0。'],['suspension_grid','悬架布置','grid'],['manual','手工输入合力位置','bool'],...['xA','yA','xB','yB','xC','yC'].map(x=>(['mp_'+x,'合力位置 '+({'xA':'A点纵向','yA':'A点横向','xB':'B点纵向','yB':'B点横向','xC':'C点纵向','yC':'C点横向'}[x]),'mm','以挂车轴线中点为原点；纵向向前、横向向右为正。'] as Field))]},
 {title:'挂车受力与变形',desc:'填写最前和最后的货物支点。中间托架、预拱和加强段可选。',fields:[['beam_enabled','挂车受力与变形计算','bool'],['beam_front_m','前货物支点位置','m','从前端横梁向后测量；车架计算长度为轴数乘轴距。'],['beam_rear_m','后货物支点位置','m','从前端横梁向后测量。'],['beam_cargo_xg_mm','货物重心纵向偏移','mm','以挂车轴线中点为零，向前为正；请单独核对货物重心。'],['beam_e_mpa','弹性模量','MPa'],['beam_i_mm4','整车纵梁总惯性矩','mm⁴','填写参与共同受力纵梁的总惯性矩，不能直接填单根梁数据。'],['beam_extra_supports','中间托架','text','填距前端的距离，单位 m。若有底面高差，格式为 位置:高差（mm），如 13:0，17:5。正高差增大间隙。'],['beam_camber_mm','跨中预拱','mm','选填。两端为零，向上为正，沿梁长按抛物线分布。'],['beam_reinforcements','纵梁加强区','beam-zones'],['beam_positive_limit','允许正弯矩','kN·m','可留空；留空时只计算，不作限值判定。'],['beam_negative_limit','允许负弯矩','kN·m','填写允许负弯矩的绝对值；可留空。'],['beam_shear_limit','允许剪力','kN','可留空。'],['beam_deflection_limit','允许变形','mm','可留空。']]},
 {title:'轮胎与储能器',desc:'按实际轮胎和储能器参数填写。',fields:[['q_tyre','单个悬架轮胎数','个'],['Kp_mm_per_kN','轮胎荷载与下沉量的斜率','mm/kN'],['tyre_rated_kN','轮胎额定荷载','kN'],['acc_on','液压储能器','bool'],['p0_MPa','气囊初内压','MPa'],['V0_L','储能器容积','L'],['i_acc','共用储能器的悬架数','个']]},
 {title:'制动与风载',desc:'按车辆和线路条件填写。',fields:[['Mj_kNm','车轮制动力矩','kN·m'],['mu_road','道路附着系数',''],['r_m','车轮动力半径','m'],['wind_level','风力等级','select',Array.from({length:10},(_,i)=>(i+3)+'级')],['terrain','地面粗糙度类别','select',['A','B','C','D'],'A：海岸、沙漠；B：乡村、郊区；C：密集建筑市区；D：高层密集市区']]},
 {title:'道路与计算口径',desc:'填写路线坡度和安全系数，选择计算口径。',fields:[['tan_gamma_pct','道路纵坡','%'],['tan_alpha_pct','道路横坡','%'],['eps_pct','两侧装载压力误差','%'],['k1','倾覆安全系数',''],['k2','悬架超载安全系数',''],['kc','车辆荷载系数',''],['beta1_mode','轮胎变形角取值口径','select',['原书口径','严格口径']],['eval_boundary','评价边界口径','select',['原书口径','严格口径']],['route_sections','路段工况','route-section-list']]}
];
const guidance = [
 ['建立项目记录','填写项目名称，便于保存和查找。',['项目名称会用于模型和导出文件命名。','路段、日期和编制人可帮助查找与复核。']],
 ['核对货物资料','数据可从设备图纸或货主处取得。',['货物质量不包含挂车质量。','重心高度从车板上表面向上测量。']],
 ['核对车辆资料','数据以车辆说明书为准。',['轴数指轴线数；轴距指相邻轴线的距离。','单位已标在每个输入项旁。']],
 ['确定液压编点','向车辆操作人员确认实际油路连接。',['一点组和两点组的轴数之和应等于总轴数。','纵向偏移以车组中点为零，向前为正。']],
 ['计算车架受力','有车架刚度和支点资料时启用。',['两个支点位置从前端横梁向后测量。','允许值留空时，软件只计算，不判定是否满足。']],
 ['填写轮胎和储能器','轮胎和储能器参数影响车体倾斜。',['请按车辆的实际配置选择是否启用储能器。','有关轮胎和储能器的数据可向车辆提供方索取。']],
 ['确认运输环境','根据线路和车辆资料填写。',['风力等级按本次校核条件选择。','地面类别说明可在选项下方查看。']],
 ['检查路线与口径','按勘测资料和运输方案填写。',['坡度按百分数填写，例如 5% 填 5。','所有参数确认后，点击“开始计算。']]
];
let model: Model = {}, examples: PracticeExample[] = [], page=0, result: any = null, revision=0, resultModel: Model | null = null, changed=false;
let editVersion=0;
let axleCountPending=false;
let navigationId=0;
const explicitOnly = new Set(['column_gaps_m','suspension_limit_kN','suspension_grid','circuit_count','circuit_suspension_limits_kN']);
const mechanicalStopFields = new Set(['collapse_gap_mm','collapse_stop_limit_kN','collapse_stop_grid','collapse_stop_properties']);
const caseDocumentFields: Field[] = [
 ['case_revision','方案编号与版次','text','如 WY-024 Rev.2'],
 ['case_cargo_source','货物资料','text','填写图号、版次或称重单编号。'],
 ['vehicle_name','挂车型号与配置','text','填写车型或在车辆参数库套用配置。'],
 ['case_vehicle_source','车辆与限值资料','text','填写车型、厂家限载表或实测记录编号。'],
 ['case_road_source','道路勘测资料','text','填写勘测记录名称、编号或日期。'],
];
const caseDocumentKeys = new Set(caseDocumentFields.map(([key])=>key));
const caseDocumentLength = 160;
fields[0].fields.push(...caseDocumentFields);
const trailerOutlineFields: Field[] = [
 ['trailer_front_overhang_m','首轴至车头外缘','m'],
 ['trailer_rear_overhang_m','末轴至车尾外缘','m'],
 ['trailer_outline_width_m','挂车外廓宽度','m','外框按纵列中线左右对称绘制。'],
];
const trailerOutlineKeys = new Set(trailerOutlineFields.map(field=>field[0]));
fields[2].fields.push(
 ['trailer_outline_enabled','实测挂车外廓','bool','选填。用于编点和失压图纸。'],
 ...trailerOutlineFields,
);
const twinFields: Field[] = [
 ['twin_left_track_m','左车纵列距','m','左侧两纵列的中心距。'],
 ['twin_right_track_m','右车纵列距','m','右侧两纵列的中心距。'],
 ['twin_clear_gap_m','两车之间净距','m','第 2 纵列与第 3 纵列中心线之间的净距。'],
 ['twin_coupling_vertical_kN_mm','车组连接竖向刚度','kN/mm','两台车连接梁/销轴的等效竖向剪切刚度。'],
 ['twin_coupling_roll_kNm_per_deg','车组连接相对扭转刚度','kN·m/°','约束两车相对扭转的等效刚度。'],
 ['twin_deck_height_mm','两车车板高差','mm','右车高于左车填正值；按连接预变形处理。'],
 ['twin_load_share_left','左车荷载分配比例','','0~1，留空按 0.5。'],
 ['twin_traction_force_kN','牵引连接力','kN','仅记录；当前横坡分级不计入其横向倾覆矩。'],
 ['hydraulic_interconnects','阀组互联 / 交叉接管','text','选填；同压力组回路用逗号或短横线连接，多组用分号，如 A-D;B-E。留空为各自独立。'],
];
const twinFieldKeys = new Set(twinFields.map(f=>f[0]));
fields[2].fields.push(
 ['twin_trailer_enabled','两台两纵列横向拼车','bool','启用后按 4 纵列、每台车 3 个独立回路（共 6 回路）建模。'],
 ...twinFields.filter(f=>f[0]!=='hydraulic_interconnects'),
);
const suspensionField=fields[3].fields.findIndex(f=>f[0]==='suspension_grid');
fields[3].fields.splice(suspensionField,0,['circuit_count','独立液压回路数','select',['3回路','4回路','6回路'],
 '按油路是否独立确定回路数。横向拼车选 6 回路（每台两纵列车 3 个独立回路）。']);
fields[3].fields.push(
 ['circuit_springs','多回路刚度与支承高度','springs'],
 ['circuit_suspension_limits_kN','分回路填写额定载荷','circuit-ratings'],
 ['hydraulic_interconnects','阀组互联 / 交叉接管','text','选填；同压力组回路用逗号或短横线连接，多组用分号，如 A-D;B-E。留空为各自独立。'],
 ['collapse_enabled','塌点机械限位','bool','取得失压后机械限位下沉量时启用。'],
 ['collapse_gap_mm','统一限位下沉量','mm','仅当各启用悬架的下沉量相同，或已在下表逐一标出例外时填写。'],
 ['collapse_stop_limit_kN','默认限位允许载荷','kN','填写厂家给出的单处限位承载值。不同位置的值可在下方单独填写。'],
 ['collapse_stop_stiffness_kN_mm','默认限位等效刚度','kN/mm','用于完全失压后的计算。不同位置的刚度可在下方单独填写。'],
 ['collapse_stop_grid','逐悬架限位下沉量','stop-grid'],
 ['collapse_stop_properties','分位置填写限位参数','stop-properties'],
);
const accumulatorKeys=new Set(['D_mm','hyd_c','hyd_lambda','p0_MPa','V0_L','i_acc']);
const cylinderFields=fields[2].fields.filter(f=>accumulatorKeys.has(f[0]));
fields[2].fields=fields[2].fields.filter(f=>!accumulatorKeys.has(f[0]));
fields[5].fields.push(...cylinderFields);
fields[5].fields.push(
 ['tyre_curve','实测轮胎负荷—下沉曲线','text','选填；按“负荷kN:下沉量mm”填写，逗号分隔，如 0:0,10:14,20:27。填写后替代线性 Kp。'],
 ['hydraulic_pressure_curve','实测悬架荷载—油压曲线','text','选填；按“单悬架荷载kN:油压MPa”填写，如 0:0,50:10。填写后替代 Q=c+λp。'],
 ['accumulator_pv_curve','实测储能器 p-V 曲线','text','选填；按“油压MPa:容积L”填写，如 3:1.0,10:0.3。填写后替代 p0·V0/p。'],
);
const calibrationKeys = new Set(['tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve']);
const conventionalOnly = new Set(['cargo_L','cargo_W','cargo_H','shape','b_m','Nmax_kN','D_mm','hyd_c','hyd_lambda','dmin_m','s_tyre_m',
 'mode','n1','n2','manual','eps_pct','k1','k2','kc','beta1_mode','eval_boundary',
 ...fields[5].fields.map(f=>f[0]),...fields[6].fields.map(f=>f[0])]);
const explicitGradingKeys = new Set(['cargo_L','cargo_W','cargo_H','shape','eps_pct','k1','k2','kc','beta1_mode','eval_boundary',
 'q_tyre','Kp_mm_per_kN','tyre_rated_kN','acc_on','p0_MPa','V0_L','i_acc','D_mm','hyd_c','hyd_lambda',
 'tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve','twin_trailer_enabled',...twinFieldKeys]);
const windMethods = ['无侧风','输入侧向合力','按教材风级估算'];
const routeFields: Field[] = [
 ['route_loads_enabled','坡面力学校核','bool','按当前道路坡度计算制动和两侧来风。'],
 ['route_brake_mps2','制动减速度','m/s²','按已知工况填值。惯性力指向车头填正值，指向车尾填负值，未制动填 0。'],
 ['route_adhesion','道路附着系数','','按路面与轮胎条件填写。留空时显示附着需求。'],
 ['route_wind_mode','侧风取值方式','select',windMethods],
 ['route_wind_kN','侧风合力','kN','填写坡面横向的设计风力大小，软件分别核算两个方向。'],
 ['route_wind_height_m','风力作用点高出稳定面','m','从稳定面量到侧向风力作用中心。'],
 ['route_wind_area_m2','侧向迎风面积','m²'],
 ['route_wind_shape','迎风截面形状','select',fields[1].fields.find(f=>f[0]==='shape')![3]],
 ['route_wind_level','风力等级','select',Array.from({length:10},(_,i)=>(i+3)+'级')],
 ['route_wind_terrain','风载地面类别','select',['A','B','C','D'],'A 海岸、沙漠 · B 乡村、郊区 · C 密集建筑市区 · D 高层密集市区'],
];
fields[6].fields.push(...routeFields);
const routeKeys=new Set(routeFields.map(f=>f[0]));
const windTableKeys=new Set(['route_wind_area_m2','route_wind_shape','route_wind_level','route_wind_terrain']);
function routeFieldVisible(key: string): boolean {
 if(!explicitLayout())return false;
 if(key==='route_loads_enabled')return true;
 if(!model.route_loads_enabled)return false;
 if(key==='route_wind_kN')return model.route_wind_mode===windMethods[1];
 if(key==='route_wind_height_m')return windMethods.slice(1).includes(model.route_wind_mode);
 if(windTableKeys.has(key))return model.route_wind_mode===windMethods[2];
 return true;
}
function columnCount(): number {return Number(String(model.column_count??'2').replace('纵列',''))}
function fourCircuits(): boolean {return model.circuit_count==='4回路'}
function sixCircuits(): boolean {return model.circuit_count==='6回路'||model.twin_trailer_enabled===true}
function usableCircuits(): string {return sixCircuits()?'ABCDEF':fourCircuits()?'ABCD':'ABC'}
function explicitLayout(): boolean {return columnCount()>2||model.explicit_layout===true||fourCircuits()||sixCircuits()||model.twin_trailer_enabled===true}
function availablePages(): number[] {return fields.map((_,i)=>i).filter(i=>visibleFields(fields[i]).length>0)}

function layoutSize(input=model): {axles:number; columns:number}|undefined {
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
 if(!axleCountPending)return;
 axleCountPending=false;
 alignLayoutRows(model);
}

function firstUnassignedSuspension(): {axle:number;column:number}|undefined {
 const size=layoutSize(), allowed=usableCircuits()+'-';
 if(!size)return;
 for(let axle=0;axle<size.axles;axle++)for(let column=0;column<size.columns;column++){
  const circuit=model.suspension_grid?.[axle]?.[column];
  if(typeof circuit!=='string'||circuit.length!==1||!allowed.includes(circuit))return {axle,column};
 }
}

const MODEL_FORMAT = 'wenxing-stability-model', MODEL_VERSION = 6;
const legacyProjectKeys=['case_name','case_section','case_date','case_author','m1_t','m2_t','n','column_count'];
function todayISO(): string { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
// 新建模型只预置"结构性"选项，工程数值一律留空，避免误用示例数值直接计算。
function blankModel(): Model {
  return {format: MODEL_FORMAT, schema_version: MODEL_VERSION, case_date: todayISO(),
    column_count: '2纵列', mode: '三点·一点在前两点在后', shape: '矩形（箱体、变压器等）',
    manual: false, beam_enabled: false, acc_on: false,
    beta1_mode: '严格口径', eval_boundary: '原书口径'};
}

// 读入模型后补齐结构性默认值：旧模型可能没有 manual / beam_enabled / acc_on 等键。
function normalizeModel(input: Model): Model {
  const m: Model = {...input};
 for(const key of ['manual','beam_enabled','acc_on','collapse_enabled','route_loads_enabled','trailer_outline_enabled']) if(typeof m[key]!=='boolean') m[key]=m[key]==='true';
 if(!m.route_wind_mode)m.route_wind_mode=windMethods[0];
  if(!m.column_count) m.column_count='2纵列';
  if(['2','3','4'].includes(String(m.column_count))) m.column_count=m.column_count+'纵列';
  if(typeof m.explicit_layout!=='boolean')m.explicit_layout=false;
  if(typeof m.twin_trailer_enabled!=='boolean')m.twin_trailer_enabled=m.twin_trailer_enabled==='true';
  if(!m.circuit_count)m.circuit_count=m.twin_trailer_enabled?'6回路':'3回路';
  if(['3','4','6'].includes(String(m.circuit_count)))m.circuit_count=m.circuit_count+'回路';
  if(m.twin_trailer_enabled){m.column_count='4纵列';m.circuit_count='6回路';m.explicit_layout=true;}
  if(!m.beta1_mode)m.beta1_mode='严格口径';
  if(!m.eval_boundary)m.eval_boundary='原书口径';
  if(!m.mode) m.mode='三点·一点在前两点在后';
  if(!m.shape) m.shape='矩形（箱体、变压器等）';
  syncDerivedStandard(m);
  return m;
}

// ---- 各页可自由编辑；开始计算前集中校验。 ----
function standardInput(input:Model):boolean{
 return !input.explicit_layout&&!input.twin_trailer_enabled&&String(input.column_count??'2').replace('纵列','')==='2'
  && !['4','6'].includes(String(input.circuit_count??'3').replace('回路',''));
}
function syncDerivedStandard(input:Model=model){
 if(!standardInput(input))return;
 const n=Number(input.n), n1=Number(input.n1);
 if(Number.isInteger(n)&&Number.isInteger(n1)&&n1>0&&n>n1)input.n2=n-n1;
 else delete input.n2;
}
function calculationInput(input:Model=model):Model{
 const snapshot={...input};
 syncDerivedStandard(snapshot);
 if(standardInput(snapshot)&&String(snapshot.yg_mm??'').trim()==='')snapshot.yg_mm='0';
 return snapshot;
}
let invalidKeys = new Set<string>();
const OPTIONAL_KEYS = new Set(['case_section','case_author',...caseDocumentKeys,'beam_extra_supports','beam_camber_mm','beam_reinforcements','beam_positive_limit','beam_negative_limit','beam_shear_limit','beam_deflection_limit','collapse_gap_mm','collapse_stop_limit_kN','collapse_stop_stiffness_kN_mm','collapse_stop_properties','route_adhesion','route_sections','circuit_suspension_limits_kN','tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve','hydraulic_interconnects','twin_load_share_left','twin_traction_force_kN']);
function visibleFields(group: Group): Field[] {
  const explicit=explicitLayout();
  return group.fields.filter(([key])=>{
   if(accumulatorKeys.has(key)&&model.acc_on!==true)return false;
   if(calibrationKeys.has(key)&&key==='accumulator_pv_curve'&&model.acc_on!==true)return false;
   if(trailerOutlineKeys.has(key))return model.trailer_outline_enabled===true;
   if(twinFieldKeys.has(key)&&key!=='hydraulic_interconnects')return model.twin_trailer_enabled===true;
   if(key==='hydraulic_interconnects')return explicit&&(fourCircuits()||sixCircuits());
   if(key==='column_gaps_m'&&model.twin_trailer_enabled===true)return false;
   if(key==='explicit_layout')return columnCount()===2&&!fourCircuits()&&!sixCircuits();
   if(key==='route_sections')return explicit&&model.route_loads_enabled===true;
   if(routeKeys.has(key))return routeFieldVisible(key);
   if(explicitOnly.has(key))return explicit;
   if(key==='circuit_springs')return explicit&&(fourCircuits()||sixCircuits());
   if(key==='collapse_enabled')return explicit&&!sixCircuits();
   if(key==='collapse_stop_stiffness_kN_mm')return explicit&&fourCircuits()&&model.collapse_enabled===true;
   if(mechanicalStopFields.has(key))return explicit&&model.collapse_enabled===true;
   if(explicit && (conventionalOnly.has(key)||key.startsWith('mp_')) && !explicitGradingKeys.has(key))return false;
   return (!key.startsWith('mp_')||model.manual===true)&&(!key.startsWith('beam_')||key==='beam_enabled'||model.beam_enabled===true);
  });
}
function isRequired(field: Field): boolean {
 const key=field[0];
 if(OPTIONAL_KEYS.has(key)||(!explicitLayout()&&(key==='n2'||key==='yg_mm')))return false;
 if((key==='Kp_mm_per_kN'&&String(model.tyre_curve??'').trim())||
    ((key==='hyd_c'||key==='hyd_lambda')&&String(model.hydraulic_pressure_curve??'').trim())||
    (key==='p0_MPa'&&String(model.accumulator_pv_curve??'').trim()))return false;
 if(explicitLayout()&&['eps_pct','k1','k2','kc','beta1_mode','eval_boundary','q_tyre','Kp_mm_per_kN','tyre_rated_kN','cargo_L','cargo_W','cargo_H','shape'].includes(key))return false;
 return true;
}
const signedKeys = new Set(['tan_gamma_pct','tan_alpha_pct','xg_mm','yg_mm','beam_cargo_xg_mm','beam_camber_mm','route_brake_mps2','twin_deck_height_mm','twin_traction_force_kN',...['xA','yA','xB','yB','xC','yC'].map(x=>'mp_'+x)]);
const zeroKeys = new Set(['H0_m','hyd_c','s_tyre_m','eps_pct','beam_front_m','collapse_gap_mm','route_wind_height_m',
 'trailer_front_overhang_m','trailer_rear_overhang_m','twin_coupling_vertical_kN_mm','twin_coupling_roll_kNm_per_deg']);
const integerKeys = new Set(['n','n1','n2','q_tyre','i_acc']);
function enteredNumber(key:string):number{
 const value=model[key];
 return String(value??'').trim()===''?NaN:Number(value);
}
function columnGaps(value: unknown): number[] {
 return String(value??'').trim().split(/[,，\s]+/).map(Number);
}
function fieldProblem(field: Field): string {
 const [key,,type]=field, value=model[key];
 if(type==='stop-properties')return stopPropertiesProblem(value);
 if(type==='circuit-ratings'){
   if(value!==undefined&&value!==null&&(typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(group=>!['A','B','C','D','E','F'].includes(group))))
    return '回路须对应 A 至 '+usableCircuits().slice(-1)+'，可恢复默认额定值';
   for(const group of usableCircuits()){
    const input=value?.[group];
    if(input===undefined||input===null||String(input).trim()==='')continue;
    if(!['string','number'].includes(typeof input)||!Number.isFinite(Number(input))||Number(input)<=0)
     return `${group} 回路须填写大于零的有效数值`;
   }
   return '';
 }
 if(caseDocumentKeys.has(key)&&value!==undefined&&value!==null){
   if(typeof value!=='string'||/[\x00-\x1f\ud800-\udfff\ufffe\uffff]/u.test(value))return '请填写一行文字';
   if([...value.trim()].length>caseDocumentLength)return `最多 ${caseDocumentLength} 个字`;
 }
 if(type==='route-section-list')return routeSectionProblem()?.message??'';
 if(type==='beam-zones')return beamZoneProblem()?.message??'';
 if(key==='column_gaps_m'){
   if(model.twin_trailer_enabled===true)return '';
   const gaps=columnGaps(value);
   return gaps.length===columnCount()-1 && gaps.every(gap=>Number.isFinite(gap)&&gap>0) && gaps.reduce((sum,gap)=>sum+gap,0)<=200?'':'请填写每对相邻纵列的间距';
 }
 if(model.twin_trailer_enabled===true && ['twin_left_track_m','twin_right_track_m','twin_clear_gap_m'].includes(key)){
   const number=Number(value);
   return String(value??'').trim()!==''&&Number.isFinite(number)&&number>0?'':'请填写大于零的纵列距或净距';
 }
 if(key==='twin_load_share_left'&&String(value??'').trim()!==''){
   const number=Number(value);
   if(!Number.isFinite(number)||number<=0||number>=1)return '左车荷载分配比例须在 0 与 1 之间';
 }
 if(type==='grid'){
   const size=layoutSize(), first=firstUnassignedSuspension();
   if(!size)return '请先填写轴线数和纵列数';
   if(first)return `第 ${first.axle+1} 轴线第 ${first.column+1} 纵列待编点`;
   if(!Array.isArray(value)||value.length!==size.axles||value.some(row=>typeof row!=='string'||row.length!==size.columns))return '悬架布置与轴线、纵列数不一致';
   const empty=[...usableCircuits()].filter(group=>!value.some(row=>row.includes(group)));
   return empty.length?`${empty.join('、')} 回路未分配悬架`:'';
 }
 if(type==='springs'){
   for(const group of usableCircuits()){
    const spring=value?.[group];
    const k=Number(spring?.stiffness_kN_mm ?? '');
    if(!Number.isFinite(k)||k<=0)return `${group} 回路须填写大于零的整组刚度`;
    if(!Number.isFinite(Number(spring?.rest_offset_mm??'')))return `${group} 回路高度差须为有效数字`;
   }
   return '';
 }
 if(type==='stop-grid'){
   const rows=Array.isArray(value)?value:[];
   const n=Number(model.n), columns=columnCount();
   if(rows.length&&(rows.length!==n||rows.some(row=>!Array.isArray(row)||row.length!==columns)))return '限位表与悬架布置不一致';
   const inherited=String(model.collapse_gap_mm??'').trim()!=='';
   let hasStop=false;
   for(let i=0;i<n;i++)for(let j=0;j<columns;j++){
    if(!usableCircuits().includes(model.suspension_grid?.[i]?.[j]||'—'))continue;
    const cell=String(rows[i]?.[j]??'').trim();
    if(cell==='-')continue;
    if(cell!==''&&(!Number.isFinite(Number(cell))||Number(cell)<0))return `第 ${i+1} 轴线第 ${j+1} 纵列填写非负数或「-」`;
    if(cell!==''||inherited)hasStop=true;
   }
   return hasStop?'':'至少填写一处限位下沉量';
 }
 if(key==='beam_extra_supports' && String(value??'').trim()){
   const entries=String(value).trim().split(/[,，;；\n]/); const seen=new Set<number>();
   if(entries.length>6)return '最多填写 6 个中间托架';
   for(const entry of entries){
     const parts=entry.split(/[:：]/); const x=Number(parts[0]);
     if(parts.length>2||parts.some(part=>!part.trim()||!Number.isFinite(Number(part)))||x<=Number(model.beam_front_m)||x>=Number(model.beam_rear_m)||seen.has(x))return '请检查托架格式、位置和重复项';
     seen.add(x);
   }
 }
 if(type==='bool') return typeof value==='boolean'?'':'请选择';
 if(type==='select'){return (field[3] as string[]).includes(String(value))?'':'请选择'}
 if(type==='text'||type==='date') return String(value??'').trim()||!isRequired(field)?'':'请填写';
 if(value===undefined||value===null||String(value).trim()==='') return isRequired(field)?'请填写':'';
 const number=Number(value);
 if(typeof value==='boolean'||!Number.isFinite(number)) return '请输入有效数字';
 if((key==='k1'||key==='k2')&&number<1)return '安全系数不得小于 1';
 if(key==='mp_xC'&&enteredNumber('mp_xA')!==number&&model.mode&&Number.isFinite(enteredNumber('mp_xA'))&&
    (enteredNumber('mp_xA')>number)!==(model.mode==='三点·一点在前两点在后'))return '前后方向与编点方式不一致';
 if(integerKeys.has(key)&&!Number.isInteger(number)) return '请输入整数';
 if(!signedKeys.has(key) && (zeroKeys.has(key)?number<0:number<=0)) return zeroKeys.has(key)?'不能小于零':'必须大于零';
 if(trailerOutlineKeys.has(key) && !Number.isFinite(number*1000))return '尺寸超出可绘图范围';
 if(key==='trailer_outline_width_m'){
   const twinTrack=Number(model.twin_left_track_m)+Number(model.twin_clear_gap_m)+Number(model.twin_right_track_m);
   const track=model.twin_trailer_enabled===true&&Number.isFinite(twinTrack)?twinTrack:
     (explicitLayout()?columnGaps(model.column_gaps_m).reduce((sum,gap)=>sum+gap,0):enteredNumber('b_m'));
   if(number<track-1e-9)return '不得小于最外两纵列中心距';
 }
 if(key==='H0_m'){
   const [cargo,trailer,deck,cargoHeight,trailerHeight]=['m1_t','m2_t','d_m','hg_m','H2_m'].map(enteredNumber);
   if(cargo>0&&trailer>0&&(cargo*(deck+cargoHeight)+trailer*trailerHeight)/(cargo+trailer)<=number)
    return '稳定面须低于车货组合重心，请核对各项高度的起算位置';
 }
 if(key==='dmin_m'&&enteredNumber('d_m')-number+enteredNumber('s_tyre_m')<=0)
  return '车板高度减去最低高度再加轮胎下沉量，须大于零';
 if(key==='n' && explicitLayout() && (number<2||number>80))return '须在 2 至 80 条轴线之间';
 if(key==='yg_mm' && !explicitLayout() && number!==0) return '当前仅支持 0';
 if(key==='n1'&&!explicitLayout()&&enteredNumber('n')>0&&number>=enteredNumber('n'))return '须小于总轴数，至少为两点组保留 1 轴';
 if(key==='beam_rear_m' && String(model.beam_front_m??'').trim()!=='' && number<=Number(model.beam_front_m))return '必须大于前货物支点位置';
 const frameLength=Number(model.n)*Number(model.a_m);
 if((key==='beam_front_m'||key==='beam_rear_m') && Number.isFinite(frameLength) && frameLength>0 && number>frameLength)return '超出车架计算范围';
 if(key==='beam_cargo_xg_mm' && frameLength>0 && String(model.beam_front_m??'').trim()!=='' && String(model.beam_rear_m??'').trim()!==''){
   const x=frameLength/2-number/1000, front=Number(model.beam_front_m), rear=Number(model.beam_rear_m);
   if(Number.isFinite(front)&&Number.isFinite(rear)&&front<rear&&(x<front||x>rear))return '货物重心应位于两个支点之间';
 }
 return '';
}
function isBlank(field: Field): boolean { return !!fieldProblem(field); }
function unitOf(field: Field): string {
  const type=field[2];
  if(type==='text') return '文字';
  if(type==='date') return '日期';
  if(type==='select'||type==='bool'||type==='grid') return '选择';
  if(type==='stop-grid')return 'mm';
  if(type==='stop-properties')return '表格';
  if(type==='springs')return '刚度';
  if(type==='circuit-ratings')return 'kN';
  if(type==='beam-zones')return '分段';
  if(type==='route-section-list')return '表格';
  return type || '—';
}
function missingOf(group: Group): Field[] { return visibleFields(group).filter(field=>!!fieldProblem(field)); }
function showPageError(fieldsMissing: Field[]): void {
  const box=$('#page-error');
  if(!fieldsMissing.length){ box.hidden=true; return; }
  box.textContent='请检查：'+fieldsMissing.map(field=>field[1]+'（'+fieldProblem(field)+'）').join('、');
  box.hidden=false;
}
function validatePage(): boolean {
  commitAxleCount();
  const missing=missingOf(fields[page]);
  invalidKeys=new Set(missing.map(field=>field[0]));
  render(); showPageError(missing);
  if(missing.length){ focusInvalidField(missing[0][0]); return false }
  return true;
}
function openInputPage(target: number, key?:string){
  if(!availablePages().includes(target))return;
  navigationId++;
  commitAxleCount();
  overviewMode=false;
  $('#toggle-view').textContent='分组总览';
  page=target;
  const missing=key?missingOf(fields[page]):[];
  invalidKeys=new Set(missing.map(field=>field[0]));
  $('#page-error').hidden=true;
  render();
  if(key){showPageError(missing);focusInvalidField(key)}
  scheduleRecovery();
}
/* Preflight also uses the solver's existing input validators; it never blocks navigation. */
type InputIssue = {page:number; key:string; label:string; message:string};
let inputIssuesRequested=false;
function collectInputIssues():InputIssue[]{
 return availablePages().flatMap(index=>missingOf(fields[index]).map(field=>({
  page:index,key:field[0],label:field[1],message:fieldProblem(field)})));
}
function paintInputIssues(issues:InputIssue[], expand=false){
 const panel=$('#input-checklist') as HTMLDetailsElement;
 panel.hidden=issues.length===0;
 if(!issues.length)return;
 $('#input-checklist-summary').textContent='计算前检查 · '+issues.length+' 项待处理';
 $('#input-checklist-list').innerHTML=availablePages().map(index=>{
  const rows=issues.filter(issue=>issue.page===index);
  return rows.length?`<div><strong>${esc(fields[index].title)}</strong><ul>${rows.map(issue=>
   `<li><button type="button" class="text-button" data-issue-page="${index}" data-issue-key="${esc(issue.key)}">${esc(issue.label)} · ${esc(issue.message)}</button></li>`).join('')}</ul></div>`:'';
 }).join('');
 if(expand){panel.open=true;$('#input-checklist-summary').focus()}
}
$('#input-checklist-list').onclick=(e:MouseEvent)=>{
 const entry=(e.target as Element).closest<HTMLButtonElement>('[data-issue-page]');
 if(!entry)return;
 ($('#input-checklist') as HTMLDetailsElement).open=false;
 openInputPage(Number(entry.dataset.issuePage),entry.dataset.issueKey);
};
async function semanticInputIssues(snapshot:Model):Promise<InputIssue[]>{
 const checks: {path:string;page:number;key:string;label:string}[]=[];
 if(!standardInput(snapshot))checks.push({path:'layout-preview',page:3,key:'suspension_grid',label:'支承与编点'});
 else if(snapshot.manual===true)checks.push({path:'manual-layout-check',page:3,key:'mp_xA',label:'手工编点'});
 if(snapshot.beam_enabled===true)checks.push({path:'beam-input-check',page:4,key:'beam_front_m',label:'挂车受力与变形'});
 const responses=await Promise.all(checks.map(async ({path,...issue})=>{
  try{
   const response=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
   const data=await response.json();
   if(response.ok)return null;
   const message=friendlyError(data.error||'输入检查未通过');
   if(issue.key==='suspension_grid'){
    if(/限位/.test(message))issue.key='collapse_stop_grid';
    else if(/刚度/.test(message))issue.key='circuit_springs';
   }
   if(issue.page===4&&/手工合力|手工编点|净扭矩/.test(message))return {...issue,page:3,key:'mp_xA',message};
   return {...issue,message};
  }catch{return {...issue,message:'无法连接计算服务，请重试'};}
 }));
 return responses.filter((item):item is InputIssue=>item!==null);
}
function focusInvalidField(key: string){
 if(key==='suspension_grid'){
   const cell=firstUnassignedSuspension();
   if(cell){
     const input=$(`[data-station="${cell.axle}"][data-column="${cell.column}"]`);
     if(input){
  const details=input.closest('details');
  if(details)details.open=true;
  input.focus();input.scrollIntoView({block:'nearest',inline:'nearest'});return}
   }
 }
 if(key==='route_sections'){
   const problem=routeSectionProblem();
   if(problem){
     const field=$(`[data-route-row="${problem.index}"][data-route-key="${problem.key}"]`);
     if(field){field.focus();return}
   }
 }
 if(key==='beam_reinforcements'){
   const problem=beamZoneProblem();
   const field=problem&&$(`[data-beam-zone="${problem.index}"][data-zone-key="${problem.key}"]`);
   if(field){field.focus();return}
 }
 const input=$('#field-'+key);
 if(input){
  const details=input.closest('details');
  if(details)details.open=true;
  input.focus();input.scrollIntoView({block:'nearest',inline:'nearest'})}
}

const fieldNames: Record<string,string> = Object.fromEntries(fields.flatMap(group=>group.fields.map(field=>[field[0],field[1]])));
function plainTitle(title: string): string { return title.replace(/\s+[A-Za-z][A-Za-z0-9_]*(?=\s|（|$)/g, token => /^[ABC]$/.test(token.trim()) ? token : '').replace(/[α-ωΑ-Ω][a-zA-Z0-9]*/g, '').replace(/\s+/g, ' ').trim(); }
function friendlyError(message: string): string {
  const names: Record<string,string> = {...fieldNames, manual_points:'手工编点坐标', wind_level:'风力等级', mode:'编点方式', shape:'货物截面形状', terrain:'地面粗糙度', acc_on:'液压储能器', yg_mm:'重心横向偏移'};
  return professionalText(message).replace(/数值必须有限且符合正数要求/g,'请输入大于零的有效数值').replace(/必须是整数/g,'请输入整数').replace(/请填写有效数字/g,'请填写有效数值').replace(/\b[A-Za-z][A-Za-z0-9_]*\b/g, word => names[word] || ({yg:'重心横向偏移',n1:'一点组轴数',n2:'两点组轴数',yA:'A点横向坐标',xB:'B点纵向坐标',xC:'C点纵向坐标',yB:'B点横向坐标',yC:'C点横向坐标'}[word] || word));
}
const esc = s => String(s??'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function invalidate(edited=true){revision++;editVersion++;clearDrawings();
 if(inputIssuesRequested)paintInputIssues(collectInputIssues());$('#input-error').hidden=true;changed=edited;result=null;resultModel=null; $('#status').textContent='参数已修改';$('#status').className='status';$('#result').innerHTML='<div class="empty-icon">↗</div><h3>参数已修改</h3><p>请重新计算，以查看与当前参数对应的结果。</p>';paintProjectState();if(edited)scheduleRecovery();updateStepStates();scheduleCheck();}

function updateGuide(){
 const visible=visibleFields(fields[page]);
 const pending=visible.filter(f=>!!fieldProblem(f));
 $('#guide-toggle').textContent='填写指引'+(pending.length?' · '+pending.length:'');
 $('#guide-req-title').textContent=pending.length?'待检查 '+pending.length+' 项':'必填项已填写';
 $('#guide-list').innerHTML=visible.map(f=>{const problem=fieldProblem(f), status=problem||(!isRequired(f)&&!String(model[f[0]]??'').trim()?'选填':'已填写');return `<li><button type="button" class="guide-field" data-guide-field="${esc(f[0])}" title="定位到${esc(f[1])}"><span class="nm">${esc(f[1])}</span><em>${esc(unitOf(f))}</em><i class="${problem?'':status==='已填写'?'filled':'opt'}">${esc(status)}</i></button></li>`}).join('');
}
$('#guide-list').onclick=e=>{const b=(e.target as HTMLElement).closest('[data-guide-field]') as HTMLElement|null;if(b){showGuide(false);focusInvalidField(b.dataset.guideField!)}};
function updateBeamReference(){
 const panel=$('#beam-reference');if(!panel)return;
 const n=Number(model.n), a=Number(model.a_m), raw=model.beam_cargo_xg_mm;
 if(!Number.isFinite(n)||!Number.isFinite(a)||n<=0||a<=0){panel.textContent='请先填写挂车轴数与相邻轴距，再核对支点坐标。';return}
 const length=n*a;
 const origin=`车架计算长度 ${length.toFixed(2)} m；支点位置从前端横梁起算，向后为正。`;
 if(raw===undefined||raw===null||String(raw).trim()===''||!Number.isFinite(Number(raw))){panel.textContent=origin+' 货物重心偏移以轴线中点为零，向前为正。';return}
 const x=length/2-Number(raw)/1000;
 panel.textContent=origin+` 按当前货物重心偏移换算，重心距前端横梁 ${x.toFixed(2)} m；该值须位于两个支点之间。`;
}
function pageHint(group: Group, count: number): string {
  if(group.title==='挂车受力与变形' && explicitLayout() && !model.beam_enabled)return '<div class="page-hint"><strong>纵梁计算</strong><p>适用于货物横向居中且各轴线货载不产生净扭矩的布置。</p></div>';
  if(group.title==='挂车受力与变形' && model.beam_enabled===true) return '<div class="page-hint"><strong>支点和重心的坐标基准</strong><p id="beam-reference"></p><p>上一步的重心偏移用于稳定性模型；本页填写货物本身的重心偏移。</p></div>';
  if(group.title==='挂车受力与变形' && count<=2) return '<div class="page-hint"><strong>车架受力计算</strong><p>关闭时仅计算稳定性和塌点。启用后，请填写支点位置、货物重心和车架刚度。</p><ul><li>未填允许值时，该项显示「未校核」。</li><li>惯性矩须采用整车口径。</li></ul></div>';
  if(group===fields[3]&&explicitLayout()&&columnCount()===2)return '<div class="page-hint"><strong>二纵列逐悬架编点</strong><p>与三纵列相同：每格可选 A/B/C 回路或停用悬架。需回到按一点/两点组轴数计算时，将上方「逐悬架自选编点」改为关闭。</p></div>';
  if(explicitLayout()&&group===fields[6])return '<div class="page-hint"><strong>适用工况</strong><p>按下一页填写的纵横坡组合计算。单悬架额定值采用挂车参数或编点页填写的回路额定值。附着系数用于整体抗滑筛查。</p></div>';
  if(explicitLayout()&&group===fields[7])return '<div class="page-hint"><strong>坡度方向</strong><p>下坡朝前或朝右时填正数，朝后或朝左时填负数。水平填 0。</p></div>';
  return '';
}
function adhesionReferenceHTML(): string {
 return `<details class="adhesion-ref"><summary>道路附着系数参考取值</summary>`
  +`<table><caption>按实际路面与轮胎状态参考取值，仅作录入辅助</caption><thead><tr><th>路面与状态</th><th>参考 μ</th></tr></thead><tbody>`
  +`<tr><td>干燥、清洁的沥青或混凝土路面</td><td>0.70～0.90</td></tr>`
  +`<tr><td>潮湿的沥青或混凝土路面</td><td>0.40～0.65</td></tr>`
  +`<tr><td>湿滑、泥泞或有浮浆路面</td><td>0.25～0.40</td></tr>`
  +`<tr><td>压实积雪路面</td><td>0.15～0.30</td></tr>`
  +`<tr><td>结冰路面</td><td>0.08～0.20</td></tr>`
  +`<tr><td>油污、浮冰或极低附着</td><td>按实测或专项评估</td></tr>`
  +`</tbody></table>`
  +`<p>参考值不是规范限值：正式校核应取项目实测或经核定的路面资料，并核对轮胎规格、磨损和干湿状态。未实测时留空（当前工况）或填「-」（路段表），软件只显示附着需求并列为待核。</p></details>`;
}
function fieldHTML([key,label,type,extra,help]: Field): string {
  const readOnly=!explicitLayout()&&(key==='n2'||key==='yg_mm');
  let value=model[key]??(key==='column_count'?'2纵列':key==='beam_enabled'?false:'');
  if(readOnly&&key==='n2')extra='由总轴数减一点组轴数。';
  if(readOnly&&key==='yg_mm'){
   if(String(value).trim()==='')value=0;
   extra='标准三点仅适用横向偏移 0；非零请选逐悬架编点。';
  }
  if(type==='grid')return suspensionGridHTML(label);
  if(type==='stop-grid')return mechanicalStopGridHTML(label);
  if(type==='stop-properties')return stopPropertiesHTML(label);
  if(type==='springs')return circuitSpringsHTML(label);
  if(type==='circuit-ratings')return circuitRatingsHTML(label);
  if(type==='route-section-list')return routeSectionsHTML(label);
  if(type==='beam-zones')return beamZonesHTML(label);
  if(!explicitLayout()&&['tan_alpha_pct','tan_gamma_pct'].includes(key))extra='标准三点按双向最不利幅值核对，正负同值。';
  if(key==='k1')extra='输入不小于 1 的安全系数；倾覆安全系数按原大件系统 [n] 取 3。';
  if(key==='k2')extra='输入不小于 1 的安全系数。';
  if(key==='beta1_mode')help='严格口径按控制横坡下的反力差与变形差迭代。历史参考口径沿用临界反力取值，仅供对照；可在「轮胎与储能器」中录入实测曲线。';
  if(key==='yg_mm' && explicitLayout())extra='以两侧最外纵列中心的中线为零，向右为正。';
  if(key==='mu_road'||key==='route_adhesion')extra='按实际路面和干湿/冰雪状态填写；正式校核取实测或经核定的资料。未实测可留空（或填「-」），软件只显示附着需求并列为待核。';
  let input=type==='select'?`<select id="field-${key}" data-key="${key}">${!(extra as string[]).includes(String(value))?'<option value="">请选择</option>':''}${(extra as string[]).map(v=>`<option value="${esc(v)}" ${String(v)===String(value)?'selected':''}>${esc(professionalText(v))}</option>`).join('')}</select>`:type==='bool'?`<select id="field-${key}" data-key="${key}">${typeof value!=='boolean'?'<option value="">请选择</option>':''}<option value="true" ${value===true?'selected':''}>启用</option><option value="false" ${value!==true?'selected':''}>关闭</option></select>`:`<input id="field-${key}" data-key="${key}" type="${type==='text'||type==='date'?type:'number'}" ${type!=='text'&&type!=='date'?'step="any"':''} value="${esc(value)}" ${readOnly?'readonly':''}>`;
  const reset=readOnly&&key==='yg_mm'&&Number(value)!==0?'<button type="button" class="text-button" data-reset-standard-offset>确认设为 0</button>':'';
  const adhesionRef=key==='mu_road'||key==='route_adhesion'?adhesionReferenceHTML():'';
  return `<div class="field${invalidKeys.has(key)?' invalid':''}" data-field="${key}"><label for="field-${key}">${esc(label)} ${!['select','bool','text','date'].includes(type)&&type?' · '+esc(type):''}</label>${input}${(typeof extra==='string'||help)?`<small>${esc(help || String(extra))}</small>`:''}${adhesionRef}${reset}</div>`;
}
function suspensionState(value: unknown): string {
 return typeof value==='string'&&value.length===1&&(usableCircuits()+'-').includes(value)?value:'?';
}
function suspensionCountsHTML(): string {
 const size=layoutSize();
 if(!size)return '';
 const counts:Record<string,number>={};
 for(let i=0;i<size.axles;i++)for(let j=0;j<size.columns;j++){
  const state=suspensionState(model.suspension_grid?.[i]?.[j]);
  counts[state]=(counts[state]??0)+1;
 }
 const chips=[...[...usableCircuits()].map(group=>[group,`${group} 回路`]),['-','停用'],['?','待编点']];
 return chips.map(([state,label])=>`<span data-suspension-state="${state}">${label} <strong>${counts[state]??0}</strong></span>`).join('');
}
type PreviewPoint = [number,number];
type LayoutPreview = {
 station_x_m:number[];
 column_y_m:number[];
 footprint_m:PreviewPoint[];
 trailer_outline_mm:[number,number,number,number]|null;
 circuits:{group:string; x_m:number; y_m:number; count:number}[];
};
const layoutPreviewColours:Record<string,string>={A:'#2362a2',B:'#384f93',C:'#296481',D:'#624f91',E:'#a45b2a',F:'#7a3e8f'};
function renderLayoutPreview(data: LayoutPreview){
 const panel=$('#layout-preview');
 const canvas=panel.querySelector('canvas') as HTMLCanvasElement;
 const ctx=canvas.getContext('2d')!;
 const w=canvas.width, h=canvas.height;
 const xMin=data.station_x_m[data.station_x_m.length-1], xMax=data.station_x_m[0];
 const yMin=data.column_y_m[0], yMax=data.column_y_m[data.column_y_m.length-1];
 const outline=data.trailer_outline_mm;
 const [front,leftSide,rear,rightSide]=outline?[-outline[0]/1000,outline[1]/1000,-outline[2]/1000,outline[3]/1000]:[xMax,yMin,xMin,yMax];
 const scale=Math.min((w-136)/(front-rear),(h-106)/(rightSide-leftSide));
 const map=(x:number,y:number):PreviewPoint=>[w/2+((front+rear)/2-x)*scale,h/2+((leftSide+rightSide)/2-y)*scale];
 const [left,top]=map(front,rightSide), [right,bottom]=map(rear,leftSide);
 const line=(from:PreviewPoint,to:PreviewPoint)=>{
  ctx.beginPath();ctx.moveTo(...from);ctx.lineTo(...to);ctx.stroke();
 };
 ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
 ctx.strokeStyle='#ccd9e8';ctx.lineWidth=1.4;
 for(const x of data.station_x_m)line(map(x,yMin),map(x,yMax));
 for(const y of data.column_y_m)line(map(xMax,y),map(xMin,y));
 ctx.strokeStyle='#171b20';ctx.lineWidth=2;
 const margin=outline?0:10;
 ctx.strokeRect(left-margin,top-margin,right-left+2*margin,bottom-top+2*margin);
 ctx.beginPath();
 data.footprint_m.forEach(([x,y],i)=>{const p=map(x,y);i?ctx.lineTo(...p):ctx.moveTo(...p)});
 ctx.closePath();
 ctx.fillStyle='#3175bb25';ctx.fill();
 ctx.strokeStyle='#285a92';ctx.lineWidth=2.6;ctx.stroke();
 ctx.font='600 17px "Microsoft YaHei", sans-serif';
 ctx.fillStyle='#3c587b';ctx.fillText('← 车头',24,27);
 ctx.fillText('车右',w-65,27);
 ctx.fillText('车左',w-65,h-18);
 for(const circuit of data.circuits){
  const [x,y]=map(circuit.x_m,circuit.y_m);
  ctx.fillStyle=layoutPreviewColours[circuit.group]||'#285a92';
  ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.fill();
  ctx.fillText(circuit.group,x+9,y-9);
 }
 panel.querySelector('tbody').innerHTML=data.circuits.map(circuit=>
  `<tr><th scope="row">${esc(circuit.group)}</th><td>${circuit.count}</td><td>${circuit.x_m.toFixed(3)}</td><td>${circuit.y_m.toFixed(3)}</td></tr>`).join('');
 panel.hidden=false;
 panel.scrollIntoView({block:'nearest'});
}
async function verifyLayout(request: number, showPreview: boolean): Promise<boolean> {
 const current=revision;
 const active=()=>request===navigationId&&current===revision&&page===3&&!overviewMode;
 const status=$('#layout-check-status'), preview=$('#layout-preview');
 status.textContent='正在检查支承布置…';
 preview.hidden=true;
 try{
  const response=await fetch('/api/layout-preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(model)});
  const data=await response.json();
  if(!active())return false;
  if(!response.ok)throw Error(friendlyError(data.error||'编点检查失败'));
  status.textContent='支承几何检查通过';
  if(showPreview)renderLayoutPreview(data);
  return true;
 }catch(error){
  if(!active())return false;
  status.textContent='';
  const box=$('#page-error');
  const message=error instanceof TypeError?'无法连接计算服务，请重新检查。':
    error instanceof Error?error.message:'无法完成编点检查';
  box.textContent=message.includes('共线')?message+'。请核对各回路所属悬架位置。':message;
  box.hidden=false;
  const field=message.includes('限位')?'collapse_stop_grid':message.includes('回路刚度')?'circuit_springs':'suspension_grid';
  focusInvalidField(field);
  return false;
 }
}
function suspensionGridHTML(label: string): string {
 const groups=[...usableCircuits()];
 const options=[['?','待编点'],...groups.map(key=>[key,key+' 回路']),['-','停用']];
 const rowOptions=[...groups.map(key=>[key,`整轴填 ${key} 回路`]),['-','停用整轴'],['?','清空整轴']];
 const summary=layoutSize()?`<div class="suspension-counts" role="status" id="suspension-counts">${suspensionCountsHTML()}</div>`:'';
 const footer=overviewMode?'':`<div class="layout-check-actions">
  <button class="button secondary" type="button" data-check-layout>检查编点</button>
  <span id="layout-check-status" role="status"></span>
 </div><section class="layout-preview" id="layout-preview" hidden>
  <div><h3>支承范围预览</h3><canvas width="600" height="280" role="img" aria-label="回路合力点与支承范围，车头在左"></canvas></div>
  <div class="layout-preview-detail"><p>纵向以首尾轴线中点为零，横向以最外两纵列中点为零。向前、向右为正。</p>
  <table><thead><tr><th scope="col">回路</th><th scope="col">悬架</th><th scope="col">纵向 / m</th><th scope="col">横向 / m</th></tr></thead><tbody></tbody></table></div>
 </section>`;
 return vehicleGrid('suspension_grid',label,'从车头向后数轴线。面对行驶方向，从左向右数纵列。按实际油路逐格选择，也可一次设置整条轴线。',(i,j)=>{
  const state=suspensionState(model.suspension_grid?.[i]?.[j]);
  return `<select ${i===0&&j===0?'id="field-suspension_grid"':''} aria-label="第 ${i+1} 轴线，第 ${j+1} 纵列"
   data-station="${i}" data-column="${j}" data-suspension-state="${state}">${options.map(([key,text])=>`<option value="${key}" ${state===key?'selected':''}>${text}</option>`).join('')}</select>`;
 },{summary,footer,actions:i=>`<select class="suspension-row-select" aria-label="第 ${i+1} 轴线整轴设置" data-suspension-row="${i}">
   <option value="">整轴设置</option>${rowOptions.map(([key,text])=>`<option value="${key}">${text}</option>`).join('')}</select>`});
}
function circuitSpringsHTML(label: string): string {
 const rows=[...usableCircuits()].map(group=>{
  const spring=model.circuit_springs?.[group]||{};
  return `<tr><th scope="row">${group}</th><td><input ${group==='A'?'id="field-circuit_springs"':''} type="number" step="any" aria-label="${group} 回路整组刚度" data-spring="${group}" data-property="stiffness_kN_mm" value="${esc(spring.stiffness_kN_mm??'')}"></td>
   <td><input type="number" step="any" aria-label="${group} 回路支承高度差" data-spring="${group}" data-property="rest_offset_mm" placeholder="0" value="${esc(spring.rest_offset_mm??'')}"></td></tr>`;
 });
 return `<fieldset class="field wide suspension-field ${invalidKeys.has('circuit_springs')?'invalid':''}" data-field="circuit_springs"><legend>${label}</legend>
  <p>填写整组的有效竖向刚度。支承点高于共同基准时填正值，留空按零。数据应来自车辆资料或试验。</p>
  <div class="suspension-table"><table><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>${rows.join('')}</tbody></table></div></fieldset>`;
}
function circuitRatingsHTML(label:string):string {
 const key='circuit_suspension_limits_kN';
 const values=model[key];
 const open=invalidKeys.has(key)||[...usableCircuits()].some(group=>String(values?.[group]??'').trim());
 const fallback=esc(model.suspension_limit_kN??'');
 const fields=[...usableCircuits()].map(group=>`<label class="field">${group} 回路单悬架 / kN
  <input type="number" min="0" step="any" data-circuit-rating="${group}" value="${esc(values?.[group]??'')}" placeholder="${fallback}"></label>`);
 return `<details class="circuit-ratings field wide${invalidKeys.has(key)?' invalid':''}" data-field="${key}" ${open?'open':''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary>
  <p>空白回路采用挂车参数中的额定值。填写单个悬架的允许载荷。</p>
  <div class="circuit-rating-fields">${fields.join('')}</div>
  <button type="button" class="text-button" data-reset-circuit-ratings>恢复默认额定值</button></details>`;
}
function mechanicalStopGridHTML(label: string): string {
 const rows=Array.isArray(model.collapse_stop_grid)?model.collapse_stop_grid:[];
 const gap=String(model.collapse_gap_mm??'').trim();
 let anchor=true;
 return vehicleGrid('collapse_stop_grid',label,'单位 mm。留空采用统一值。确认没有有效限位时填「-」。',(i,j)=>{
  const circuit=model.suspension_grid?.[i]?.[j];
  if(!usableCircuits().includes(circuit||'—'))return circuit==='-'?'停用':'待编点';
  const id=anchor?'id="field-collapse_stop_grid"':'';
  anchor=false;
  return `<div class="stop-cell"><span aria-hidden="true">${circuit}</span><input ${id} type="text" aria-label="第 ${i+1} 轴线第 ${j+1} 纵列限位下沉量，毫米" data-stop-station="${i}" data-column="${j}" value="${esc(rows[i]?.[j]??'')}" placeholder="${esc(gap||'—')}"></div>`;
 });
}
function stopPropertiesProblem(value:unknown):string {
 if(value===null||value===undefined)return '';
 if(!Array.isArray(value))return '限位参数格式有误，可清空这份表格后重新录入';
 const seen=new Set<string>();
 for(const [index,row] of value.entries()){
  const {axle,column}=row??{};
  const label=`第 ${index+1} 行`;
  if(!Number.isInteger(axle)||!Number.isInteger(column)||axle<1||column<1)return `${label}请选择限位位置`;
  const assigned=model.suspension_grid?.[axle-1]?.[column-1]??'—';
  const gap=String(model.collapse_stop_grid?.[axle-1]?.[column-1]??'').trim()||String(model.collapse_gap_mm??'').trim();
  if(!usableCircuits().includes(assigned)||!gap||!Number.isFinite(Number(gap))||Number(gap)<0)
   return `${label}请选择启用悬架且下沉量已知的位置`;
  const id=`${axle}:${column}`;
  if(seen.has(id))return `${label}限位位置重复`;
  seen.add(id);
  const values=fourCircuits()?[row.limit_kN,row.stiffness_kN_mm]:[row.limit_kN];
  if(values.some(number=>number!=null&&String(number).trim()!==''&&
     (!['number','string'].includes(typeof number)||!Number.isFinite(Number(number))||Number(number)<=0)))
   return `${label}的允许载荷和刚度须大于零`;
 }
 return '';
}
function stopPropertiesHTML(label:string):string {
 const key='collapse_stop_properties';
 const value=model[key];
 const rows=Array.isArray(value)?value:[];
 const grid=Array.isArray(model.suspension_grid)?model.suspension_grid:[];
 const options=grid.flatMap((station:string,index:number)=>typeof station==='string'?[...station].flatMap((group,column)=>
  usableCircuits().includes(group)?[{id:`${index+1}:${column+1}`,name:`${index+1} 轴 / ${column+1} 列 · ${group} 回路`}]:[]):[]);
 const column=(row:any,index:number,property:'limit_kN'|'stiffness_kN_mm',name:string,fallback:unknown)=>
  `<td><input type="number" step="any" data-stop-property-row="${index}" data-stop-property-key="${property}" aria-label="第 ${index+1} 行${name}" value="${esc(row?.[property]??'')}" placeholder="${esc(fallback??'—')}"></td>`;
 const table=rows.map((row,index)=>{
  const position=row?.axle&&row?.column?`${row.axle}:${row.column}`:'';
  const stale=position&&!options.some(option=>option.id===position)?`<option selected value="${esc(position)}">${esc(position)} · 当前位置不可用</option>`:'';
  return `<tr><td><select aria-label="第 ${index+1} 行限位位置" data-stop-property-row="${index}" data-stop-property-key="position"><option value="">选择限位位置</option>${stale}${options.map(option=>
   `<option value="${option.id}" ${option.id===position?'selected':''}>${option.name}</option>`).join('')}</select></td>
   ${column(row,index,'limit_kN','允许载荷',model.collapse_stop_limit_kN)}
   ${fourCircuits()?column(row,index,'stiffness_kN_mm','等效刚度',model.collapse_stop_stiffness_kN_mm):''}
   <td><button type="button" class="text-button" data-remove-stop-property="${index}" aria-label="移除第 ${index+1} 行限位参数">移除</button></td></tr>`;
 }).join('');
 const open=rows.length||invalidKeys.has(key);
 return `<details class="case-documents stop-properties field wide${invalidKeys.has(key)?' invalid':''}" data-field="${key}" ${open?'open':''}>
  <summary id="field-${key}">${esc(label)} <small>选填</small></summary><p>填写与默认值不同的位置。下沉量仍在上方的限位表中填写。</p>
  ${rows.length?`<div class="suspension-table"><table><thead><tr><th scope="col">限位位置</th><th scope="col">允许载荷 / kN</th>${fourCircuits()?'<th scope="col">等效刚度 / kN/mm</th>':''}<th scope="col">操作</th></tr></thead><tbody>${table}</tbody></table></div>`:''}
  ${value!=null&&!Array.isArray(value)?'<button type="button" class="text-button" data-reset-stop-properties>清空表格</button>':''}
  <button type="button" class="button secondary" data-add-stop-property>添加限位位置</button></details>`;
}
function vehicleGrid(key: string, label: string, help: string, cell: (i:number,j:number)=>string,
                     extra?: {summary:string; footer:string; actions:(i:number)=>string}): string {
 const size=layoutSize();
 let grid='<p>请先填写挂车轴数和纵列数。</p>';
 if(size){
  const {axles,columns}=size;
  const headers=Array.from({length:columns},(_,j)=>{
   const side=j===0?' · 左侧':j===columns-1?' · 右侧':'';
   return `<th scope="col">纵列 ${j+1}${side}</th>`;
  }).join('');
  const rows=Array.from({length:axles},(_,i)=>`<tr><th scope="row">${i+1}</th>${Array.from({length:columns},(_,j)=>`<td>${cell(i,j)}</td>`).join('')}${extra?`<td>${extra.actions(i)}</td>`:''}</tr>`).join('');
  grid=`<div class="vehicle-direction"><span>↑ 车头</span></div><div class="suspension-table vehicle-matrix ${extra?'with-axis-actions':''}" style="--vehicle-columns:${columns}" tabindex="0" role="region" aria-label="${esc(label)}">
   <table><thead><tr><th scope="col">轴线</th>${headers}${extra?'<th scope="col">整轴操作</th>':''}</tr></thead><tbody>${rows}</tbody></table>
   </div><div class="vehicle-direction vehicle-rear"><span>车尾 ↓</span></div>`;
 }
 return `<fieldset class="field wide suspension-field ${invalidKeys.has(key)?'invalid':''}" data-field="${key}"><legend>${label}</legend><p>${help}</p>${extra?.summary??''}${grid}${extra?.footer??''}</fieldset>`;
}
const routeSectionFields=[['longitudinal_pct','纵坡 / %'],['cross_pct','横坡 / %'],['brake_mps2','制动减速度 / m/s²'],
 ['wind_kN','侧风合力 / kN'],['wind_height_m','风力作用高 / m'],['adhesion','附着系数']];
function routeRows(): Model[]{return Array.isArray(model.route_sections)?model.route_sections:[]}
function routeSectionProblem(rows=model.route_sections): {index:number;key:string;message:string}|undefined {
 if(rows==null)return;
 if(!Array.isArray(rows))return {index:0,key:'name',message:'请按行录入路段工况'};
 const names=new Set<string>();
 for(let index=0;index<rows.length;index++){
  const row=rows[index];
  const error=(key:string,message:string)=>({index,key,message:`第 ${index+1} 路段${message}`});
  const name=typeof row?.name==='string'?row.name.trim().replace(/\s+/g,' ').toLowerCase():'';
  if(!name)return error('name','须填写名称');
  if(names.has(name))return error('name','名称重复');
  names.add(name);
  for(const [key,label] of routeSectionFields){
   const value=String(row[key]??'').trim();
   if(!value){if(key==='longitudinal_pct'||key==='cross_pct')return error(key,`须填写${label.split(' / ')[0]}`);continue}
   if(key==='adhesion'&&['-','未测'].includes(value))continue;
   const number=Number(value);
   if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value)||!Number.isFinite(number))return error(key,`${label.split(' / ')[0]}须填写有效数值`);
   if((key==='wind_kN'||key==='wind_height_m')&&number<0)return error(key,`${label.split(' / ')[0]}不能为负数`);
   if(key==='adhesion'&&number<=0)return error(key,'附着系数须大于零，未测填「-」');
  }
  if(Number(row.wind_kN)>0&&model.route_wind_mode===windMethods[0]&&!String(row.wind_height_m??'').trim())
   return error('wind_height_m','有侧风时须填写作用高');
 }
}
function routeSectionsHTML(label: string): string {
 const rows=routeRows().map((s,index)=>{
  const labelId=`route-${index}`;
  const input=(key:string,name:string,mandatory=false)=>`<label for="${labelId}-${key}">${esc(name)}<input id="${labelId}-${key}" data-route-row="${index}" data-route-key="${key}" ${key==='name'?'':'inputmode="decimal"'} value="${esc(s?.[key]??'')}" ${mandatory?'':'placeholder="沿用当前工况"'}></label>`;
  return `<article class="route-input-row"><div class="route-input-head">${input('name','路段名称',true)}<button type="button" class="text-button" data-route-remove="${index}" aria-label="移除第 ${index+1} 路段">移除</button></div><div class="route-input-grid">${routeSectionFields.map(([key,name])=>input(key,name,key.endsWith('_pct'))).join('')}</div></article>`;
 });
 return `<fieldset class="field wide route-input ${invalidKeys.has('route_sections')?'invalid':''}" data-field="route_sections"><legend>${esc(label)}</legend>
 <p>有多个勘测点时，分别填写名称、纵坡和横坡。其他项留空沿用当前工况，附着未测可填「-」，侧风填 0 表示无侧风。</p>
 <div class="route-input-actions"><button type="button" class="button secondary" id="field-route_sections" data-route-add>添加路段</button>
 <button type="button" class="button secondary" data-route-import>导入 CSV</button>
 <a class="text-button" href="/api/route-table-template" download="勘测路段模板.csv">下载勘测表模板 ↓</a></div>${rows.join('')}</fieldset>`;
}
const beamZoneFields=[['start_m','起点 / m'],['end_m','终点 / m'],['added_ei_kNm2','新增抗弯刚度 / kN·m²']];
function beamZoneRows(): Model[]{
 if('beam_reinforcements' in model)return Array.isArray(model.beam_reinforcements)?model.beam_reinforcements:[];
 const values=[model.beam_reinforcement_front_m,model.beam_reinforcement_rear_m,model.beam_reinforcement_ei];
 return values.some(value=>String(value??'').trim())?[Object.fromEntries(beamZoneFields.map(([key],i)=>[key,values[i]]))]:[];
}
function beamZoneProblem(): {index:number;key:string;message:string}|undefined{
 const error=(index:number,key:string,message:string)=>({index,key,message:`第 ${index+1} 段${message}`});
 if('beam_reinforcements' in model&&!Array.isArray(model.beam_reinforcements))
  return {index:0,key:'start_m',message:'须按行填写加强区'};
 const pitch=Number(model.a_m), length=Number(model.n)*pitch;
 const snap=(value:number)=>{
  if(pitch<=0||!Number.isFinite(pitch))return value;
  const station=Math.round(value/pitch)*pitch;
  return Math.abs(station-value)<=1e-10?station:value;
 };
 const sections=[];
 for(const [index,row] of beamZoneRows().entries()){
  for(const [key,label] of beamZoneFields){
   const value=row?.[key];
   if(typeof value==='boolean'||!String(value??'').trim()||!Number.isFinite(Number(value)))
    return error(index,key,`须填写有效的${label.split(' / ')[0]}`);
  }
  const start=snap(Number(row.start_m)),end=snap(Number(row.end_m));
  if(start<0||start>=length)return error(index,'start_m','起点须在车架计算范围内');
  if(end<=start||end>length)return error(index,'end_m','终点须大于起点，且在车架范围内');
  if(Number(row.added_ei_kNm2)<=0)return error(index,'added_ei_kNm2','新增抗弯刚度须大于零');
  sections.push({index,start,end});
 }
 sections.sort((a,b)=>a.start-b.start||a.end-b.end);
 for(let i=1;i<sections.length;i++){
  if(sections[i].start<sections[i-1].end)
   return error(sections[i].index,'start_m',`与第 ${sections[i-1].index+1} 段重叠，请拆成相邻区间`);
 }
}
function setBeamZoneRows(rows:Model[]){
 model.beam_reinforcements=rows;
 for(const key of ['beam_reinforcement_front_m','beam_reinforcement_rear_m','beam_reinforcement_ei'])delete model[key];
}
function beamZonesHTML(label:string):string{
 const rows=beamZoneRows().map((row,index)=>`<tr><th scope="row">${index+1}</th>${beamZoneFields.map(([key,name])=>
  `<td><input type="number" step="any" min="0" data-beam-zone="${index}" data-zone-key="${key}" aria-label="第 ${index+1} 段${esc(name)}" value="${esc(row?.[key]??'')}"></td>`).join('')}
  <td><button class="text-button" type="button" data-zone-remove="${index}" aria-label="移除第 ${index+1} 段">移除</button></td></tr>`);
 const table=rows.length?`<div class="suspension-table"><table><thead><tr><th scope="col">段</th>
  ${beamZoneFields.map(([,name])=>`<th scope="col">${esc(name)}</th>`).join('')}<th scope="col">操作</th></tr></thead>
  <tbody>${rows.join('')}</tbody></table></div>`:'';
 return `<fieldset class="field wide route-input beam-zones ${invalidKeys.has('beam_reinforcements')?'invalid':''}" data-field="beam_reinforcements">
  <legend>${esc(label)}</legend><p>有分载梁时，填距前端横梁的起点、终点和该段新增的等效抗弯刚度。各段可相邻，区间须互不重叠。</p>
  ${table}<button type="button" class="button secondary" id="field-beam_reinforcements" data-zone-add>添加加强段</button></fieldset>`;
}
// 分组总览：沿用老界面「参数分组并列面板」布局，一屏查看/填写全部参数。
// 复用 #form 元素与其 oninput 事件委托，校验仍走 validateAll（出错自动切回分步定位）。
let overviewMode = false;
function navigation(active?: number): string {
 const pages=availablePages();
 return pages.map((value,i)=>`<button type="button" class="${value===active?'active':''}" aria-current="${value===active?'step':'false'}" data-page="${value}"><span>${String(i+1).padStart(2,'0')}</span>${fields[value].title}</button>`).join('');
}
function updateStepStates(){
 const steps=document.querySelectorAll<HTMLButtonElement>('#nav [data-page]');
 let done=0;
 steps.forEach(el=>{
  const group=fields[Number(el.dataset.page)];
  const count=missingOf(group).length;
  const disabled=group===fields[4]&&!model.beam_enabled;
  const complete=!disabled&&!count&&visibleFields(group).some(f=>model[f[0]]!==undefined);
  el.classList.toggle('optional',disabled);
  if(complete)done++;
  el.classList.toggle('complete',complete);
  el.title=group.title+' · '+(disabled?'未启用':count?'待检查 '+count+' 项':'已填写');
 });
 $('#nav-total').textContent='已填 '+done+' 组';
 $('#nav-total').title='仅统计启用的参数组，填写完成不表示校核通过';
}
function showGuide(show:boolean){
 $('#guide-toggle').setAttribute('aria-expanded',String(show));
 $('#guide-panel').classList.toggle('is-open',show);
}
$('#pick-vehicle').onclick=()=>openLibrary('vehicle');
$('#guide-toggle').onclick=()=>showGuide(!$('#guide-panel').classList.contains('is-open'));
$('#close-guide').onclick=()=>{showGuide(false);$('#guide-toggle').focus()};
document.addEventListener('click',event=>{
 if(!(event.target as Element).closest('#guide-toggle,#guide-panel'))showGuide(false);
});
document.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&$('#guide-panel').classList.contains('is-open'))$('#close-guide').click();
});
function groupDescription(i: number): string {return explicitLayout()&&i===3?'按实际油路标出每个悬架所属的回路。':explicitLayout()&&i===7?'填写当前工况的纵横坡，可另行录入多个路段。':fields[i].desc}
function beamCoordinateTool(group: Group): string {
 if(group!==fields[4]||model.beam_enabled!==true)return '';
 return '<div class="beam-coordinate-tool field wide"><span>原资料以货物重心或车组中点为起点时，可先换算托架位置。</span><button class="button secondary" type="button" data-open-support-conversion>换算托架坐标</button></div>';
}
const profileStatusFields=['n','m2_t','a_m','column_count','b_m','d_m','H0_m','H2_m','tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve'];
function vehicleReferenceHTML(early:boolean):string{
 const statusKey=model.vehicle_reference_kind;
 const category=statusKey==='legacy_reference'?'旧库车型参考':statusKey==='personal'?'我的实车配置':
   statusKey==='project_file'?'工程车型参考':'未选择车型';
 const vehicle=String(model.vehicle_name??'').trim();
 const source=String(model.case_vehicle_source??'').trim();
 const isFilled=(key:string)=>String(model[key]??'').trim()!=='';
 const present=profileStatusFields.filter(isFilled);
 const needed=['n','m2_t','a_m','d_m','H2_m','H0_m'].filter(key=>!isFilled(key));
 const note=vehicle||statusKey?
   `<p>已填：${esc(present.map(k=>fieldNames[k]||k).join('、')||'暂无')}。</p>
    <p>${needed.length?'仍缺：'+esc(needed.map(k=>fieldNames[k]||k).join('、'))+'。':'车辆基础项已填，其他项目见计算前检查。'}</p>`:
   '<p>可先套用旧库车型参考或我的实车配置，也可稍后手填。</p>';
 return `<section class="field wide vehicle-reference" data-vehicle-reference="${early?'early':'profile'}">
  <header><strong>${esc(vehicle||'先选车型或车组')}</strong><span>${esc(category)}</span>
   <button type="button" class="button secondary" data-open-vehicles>${vehicle?'查看或切换':'选择车型或车组'}</button></header>
  ${source?`<p>资料来源：${esc(source)}</p>`:''}${note}</section>`;
}
function updateVehicleReferences(){
 document.querySelectorAll<HTMLElement>('[data-vehicle-reference]').forEach(node=>{
  node.outerHTML=vehicleReferenceHTML(node.dataset.vehicleReference==='early');
 });
}
function groupInputHTML(group:Group,visible:Field[]):string {
 if(group===fields[2])return vehicleReferenceHTML(false)+visible.map(fieldHTML).join('');
 if(group!==fields[0])return beamCoordinateTool(group)+visible.map(fieldHTML).join('');
 const open=caseDocumentFields.some(([key])=>invalidKeys.has(key))||(!overviewMode&&matchMedia('(min-height:810px) and (min-width:1150px)').matches);
 return vehicleReferenceHTML(true)+visible.filter(([key])=>!caseDocumentKeys.has(key)).map(fieldHTML).join('')+
  `<details class="case-documents field wide" ${open?'open':''}><summary>方案与资料出处 <small>选填</small></summary>
   <div class="case-document-fields">${caseDocumentFields.map(fieldHTML).join('')}</div></details>`;
}
const SCHEMATIC_PAGES = new Set([1,2,4,5]);
function schematicProblems(): Set<string>{
 const problems=new Set<string>();
 if(overviewMode)return problems;
 for(const field of visibleFields(fields[page])){
  if(fieldProblem(field))problems.add(field[0]);
 }
 return problems;
}
function syncSchematicFocus(){
 const host=$('#page-schematic'); if(!host)return;
 const active=document.activeElement as HTMLElement|null;
 const key=active&&active.dataset?active.dataset.key:undefined;
 host.querySelectorAll('.sch-part.is-focus').forEach((el:any)=>el.classList.remove('is-focus'));
 if(!key)return;
 host.querySelectorAll(`.sch-part[data-sch-field="${key}"]`).forEach((el:any)=>el.classList.add('is-focus'));
}
function updateSchematic(){
 const host=$('#page-schematic'); if(!host)return;
 const art=$('#transport-art');
 const show=!overviewMode&&SCHEMATIC_PAGES.has(page);
 if(art)art.style.display=show?'none':'';
 host.hidden=!show;
 const workspace=document.querySelector('.input-workspace');
 if(workspace)workspace.classList.toggle('has-schematic',show);
 if(!show){host.innerHTML='';return}
 host.innerHTML='<div class="sch-cap"><span>本页示意</span><em>点标注定位参数</em></div>'+renderSchematic(page,model,schematicProblems());
 syncSchematicFocus();
}
function renderOverview(){
  $('#form').classList.add('overview');
  $('#form').innerHTML=fields.map((group,i)=>{
    const visible=visibleFields(group);
    if(!visible.length)return '';
    return `<section class="overview-group" id="group-${i}"><div class="overview-group-head"><span class="overview-group-no">${String(i+1).padStart(2,'0')}</span><div><h3>${esc(group.title)}</h3><p>${esc(groupDescription(i))}</p></div></div><div class="overview-fields">${groupInputHTML(group,visible)}</div></section>`;
  }).join('');
  $('#step-label').textContent='分组总览';$('#step-title').textContent='全部参数';$('#step-desc').textContent='点击左侧步骤可直接定位到对应参数组。';
  $('#guide-title').textContent='总览填写';$('#guide-text').textContent='所有参数集中在一屏。点击「开始计算」时会逐组校验，如有遗漏将自动定位到对应分组。';
  $('#guide-req-title').textContent='填写提示';$('#guide-list').innerHTML='<li>数值项请按车辆与货物资料逐项填写。</li><li>相关计算关闭时，其下属参数无需填写。</li>';
  $('#guide-next').textContent='可随时切回分步模式，获得逐步填写指引。';
  $('#progress').style.width='100%';$('#counter').textContent=`共 ${availablePages().length} 组`;
  $('#nav').innerHTML=navigation(0);updateStepStates();
  $('#form').dispatchEvent(new Event('scroll'));
  $('.form-footer').hidden=true;$('#page-error').hidden=true;
  updateSchematic();
}
function render(){
  showGuide(false);
  $('#input-page').dataset.page=overviewMode?'all':String(page);
  $('#pick-vehicle').hidden=overviewMode||![0,2].includes(page);
  if($('#form').dataset.step!==$('#input-page').dataset.page)$('#form').scrollTop=0;
  $('#form').dataset.step=$('#input-page').dataset.page;
  $('#step-check-status').textContent='';
  renderPracticeNotice();
  scheduleCheck();
  if(overviewMode){$('#current-project').textContent=exampleProjectName(model.case_name||'未命名项目');renderOverview();return}
  const pages=availablePages(), step=pages.indexOf(page)+1, next=pages[step];
  const group=fields[page]; $('#form').classList.remove('overview'); $('.form-footer').hidden=false;
  $('#current-project').textContent=exampleProjectName(model.case_name||'未命名项目'); $('#progress').style.width=(step/pages.length*100)+'%';$('#nav').innerHTML=navigation(page);updateStepStates();$('#step-label').textContent='步骤 '+String(step).padStart(2,'0');$('#step-title').textContent=explicitLayout()&&page===7?'道路坡度':group.title;$('#step-desc').textContent=groupDescription(page);$('#guide-title').textContent=guidance[page][0];$('#guide-text').textContent=explicitLayout()&&page===3?'向车辆操作人员确认回路；停用悬架不分配荷载。':guidance[page][1];const visible=visibleFields(group),required=visible.filter(isRequired);$('#guide-req-title').textContent='本页必填 '+required.length+' 项（含单位）';updateGuide();$('#guide-next').textContent=next===undefined?'确认参数后开始计算。':'下一步：'+fields[next].title+'。';$('#counter').textContent=`${step} / ${pages.length}`;
$('#form').innerHTML=groupInputHTML(group,visible);$('#form').insertAdjacentHTML('beforeend',pageHint(group,visible.length));updateBeamReference();$('#prev').disabled=step===1;$('#next').textContent=next===undefined?'开始计算 →':'下一步 →';updateSchematic();}
$('#toggle-view').onclick=()=>{navigationId++;overviewMode=!overviewMode;invalidKeys=new Set();$('#page-error').hidden=true;$('#toggle-view').textContent=overviewMode?'分步视图':'分组总览';render()};
$('#form').addEventListener('focusin',()=>syncSchematicFocus());
$('#form').addEventListener('focusout',()=>syncSchematicFocus());
$('#page-schematic').onclick=(e:MouseEvent)=>{
 const target=(e.target as Element).closest?.('[data-sch-field]');
 if(!target)return;
 const wrapper=$(`#form [data-field="${target.getAttribute('data-sch-field')}"]`);
 if(!wrapper)return;
 wrapper.scrollIntoView({block:'center'});
 const input=wrapper.querySelector('input,select,textarea') as HTMLElement|null;
 if(input)input.focus({preventScroll:true});
};
$('#form').addEventListener('scroll',()=>{
 if(!overviewMode)return;
 const form=$('#form');
 const top=form.getBoundingClientRect().top;
 const groups=Array.from(form.querySelectorAll('.overview-group')) as HTMLElement[];
 const atEnd=form.scrollTop+form.clientHeight>=form.scrollHeight-1;
 const selected=atEnd?groups[groups.length-1]:groups.find(el=>el.getBoundingClientRect().bottom>top+12);
 if(selected)markGroup(selected.id.slice(6));
},{passive:true});
function markGroup(index:string){
 document.querySelectorAll<HTMLButtonElement>('#nav button').forEach(el=>{
  const current=el.dataset.page===index;
  el.classList.toggle('active',current);
  el.setAttribute('aria-current',current?'step':'false');
 });
}
$('#nav').onclick=e=>{
 const button=e.target.closest('[data-page]');
 if(!button)return;
 if(overviewMode){
  const group=$('#group-'+button.dataset.page);
  group?.scrollIntoView({block:'start'});
  markGroup(button.dataset.page);
  return;
 }
 void openInputPage(Number(button.dataset.page));
};
$('#form').oninput=e=>{
 let key=e.target.dataset.key;
 if(e.target.dataset.beamZone!==undefined){
  key='beam_reinforcements';
  const rows=[...beamZoneRows()], i=Number(e.target.dataset.beamZone);
  rows[i]={...rows[i],[e.target.dataset.zoneKey]:e.target.value};
  setBeamZoneRows(rows);
 }else if(e.target.dataset.routeRow!==undefined){
  key='route_sections';
  const rows=[...routeRows()], i=Number(e.target.dataset.routeRow);
  rows[i]={...rows[i],[e.target.dataset.routeKey]:e.target.value};
  model[key]=rows;
 }else if(e.target.dataset.circuitRating!==undefined){
  key='circuit_suspension_limits_kN';
  const value=model[key];
  const ratings=value&&typeof value==='object'&&!Array.isArray(value)?value:{};
  model[key]={...ratings,[e.target.dataset.circuitRating]:e.target.value};
 }else if(e.target.dataset.spring!==undefined){
  key='circuit_springs';
  const group=e.target.dataset.spring,property=e.target.dataset.property;
  const current=model[key]||{};
  model[key]={...current,[group]:{...current[group],[property]:e.target.value}};
 }else if(e.target.dataset.stopPropertyRow!==undefined){
  key='collapse_stop_properties';
  const rows=[...model[key]], index=Number(e.target.dataset.stopPropertyRow);
  const property=e.target.dataset.stopPropertyKey;
  if(property==='position'){
   const [axle,column]=e.target.value.split(':').map(Number);
   rows[index]={...rows[index],axle:axle||0,column:column||0};
  }else rows[index]={...rows[index],[property]:e.target.value};
  model[key]=rows;
 }else if(e.target.dataset.stopStation!==undefined){
  key='collapse_stop_grid';
  const n=Number(model.n), columns=columnCount(), station=Number(e.target.dataset.stopStation), column=Number(e.target.dataset.column);
  const current=Array.isArray(model[key])?model[key]:[];
  const rows=Array.from({length:n},(_,i)=>Array.isArray(current[i])&&current[i].length===columns?[...current[i]]:Array(columns).fill(null));
  rows[station][column]=String(e.target.value).trim();
  model[key]=rows;
 }else if(e.target.dataset.station!==undefined||e.target.dataset.suspensionRow!==undefined){
  const size=layoutSize();
  const assignment=e.target.value;
  if(!size||!assignment)return;
  key='suspension_grid';
  const {axles,columns}=size, batch=e.target.dataset.suspensionRow!==undefined;
  const station=Number(batch?e.target.dataset.suspensionRow:e.target.dataset.station);
  const current=Array.isArray(model[key])?model[key]:[];
  const rows=Array.from({length:axles},(_,i)=>typeof current[i]==='string'?current[i].slice(0,columns).padEnd(columns,'?'):'?'.repeat(columns));
  if(batch)rows[station]=assignment.repeat(columns);
  else{
   const column=Number(e.target.dataset.column), row=rows[station];
   rows[station]=row.slice(0,column)+assignment+row.slice(column+1);
  }
  model[key]=rows;
  document.querySelectorAll<HTMLSelectElement>(`[data-station="${station}"]`).forEach(select=>{
   const state=suspensionState(rows[station][Number(select.dataset.column)]);
   select.value=state;
   select.dataset.suspensionState=state;
  });
  if(batch)e.target.value='';
  $('#suspension-counts').innerHTML=suspensionCountsHTML();
  const stopGrid=$('[data-field="collapse_stop_grid"]');
  if(stopGrid)stopGrid.outerHTML=mechanicalStopGridHTML('逐悬架限位下沉量');
  const stopProperties=$('[data-field="collapse_stop_properties"]');
  if(stopProperties)stopProperties.outerHTML=stopPropertiesHTML('分位置填写限位参数');
 }else{
  if(!key)return;
  const previous=model[key];
  model[key]=['manual','acc_on','beam_enabled','explicit_layout','collapse_enabled','route_loads_enabled','trailer_outline_enabled','twin_trailer_enabled'].includes(key)?e.target.value==='true':e.target.value;
  if(key==='twin_trailer_enabled'&&model[key]===true){
    model.column_count='4纵列'; model.circuit_count='6回路'; model.explicit_layout=true;
    if(!model.hydraulic_interconnects)model.hydraulic_interconnects='';
    alignLayoutRows(model);
  }
  if(key==='circuit_count'&&model[key]==='6回路'){model.column_count='4纵列';model.explicit_layout=true;alignLayoutRows(model);}
  if(key==='n'&&Number(previous)!==Number(model.n))axleCountPending=true;
  if(key==='column_count'&&previous!==model[key]){
    alignLayoutRows(model);
    const prevColumns=Number(String(previous??'').replace(/[^0-9]/g,''));
    if(model.column_count==='2纵列'&&prevColumns>2)model.explicit_layout=true;
  }
  if(key==='collapse_gap_mm')document.querySelectorAll<HTMLInputElement>('[data-stop-station]').forEach(input=>input.placeholder=e.target.value||'—');
 }
 syncDerivedStandard();
 const derived=$('#field-n2') as HTMLInputElement|null;
 if(derived&&!explicitLayout())derived.value=String(model.n2??'');
 invalidate();
 $('#step-check-status').textContent='';
 const layoutPreview=$('#layout-preview');
 if(layoutPreview){layoutPreview.hidden=true;$('#layout-check-status').textContent=''}
 const visible=visibleFields(fields[page]);
 for(const field of visible){
  const changedField=field[0];
  if(invalidKeys.has(changedField)&&!fieldProblem(field)){
   invalidKeys.delete(changedField);
   $(`[data-field="${changedField}"]`)?.classList.remove('invalid');
  }
 }
 showPageError(visible.filter(f=>invalidKeys.has(f[0])));
 if(key==='case_name')$('#current-project').textContent=e.target.value||'未命名项目';
 updateVehicleReferences();
 if(['manual','acc_on','beam_enabled','column_count','explicit_layout','collapse_enabled','route_loads_enabled','route_wind_mode','circuit_count','trailer_outline_enabled','twin_trailer_enabled'].includes(key))render();
 else {if(!overviewMode)updateGuide();updateBeamReference();updateSchematic()}
};
$('#form').onclick=e=>{
 if(e.target.closest('[data-open-vehicles]')){openLibrary('vehicle');return}
 if(e.target.closest('[data-reset-standard-offset]')){
  if(standardInput(model)){delete model.yg_mm;invalidKeys.delete('yg_mm');invalidate();render();$('#field-yg_mm')?.focus()}
  return;
 }
 const addStop=e.target.closest('[data-add-stop-property]'), removeStop=e.target.closest('[data-remove-stop-property]');
 const clearStops=e.target.closest('[data-reset-stop-properties]');
 if(addStop||removeStop||clearStops){
  const key='collapse_stop_properties';
  const rows=Array.isArray(model[key])?[...model[key]]:[];
  if(addStop)rows.push({});
  else if(removeStop)rows.splice(Number(removeStop.dataset.removeStopProperty),1);
  model[key]=clearStops?[]:rows;
  invalidKeys.delete(key);
  invalidate();render();
  $('[data-field="collapse_stop_properties"]').open=true;
  if(addStop)$(`[data-stop-property-row="${rows.length-1}"][data-stop-property-key="position"]`)?.focus();
  else $('[data-add-stop-property]')?.focus();
  return;
 }
 if(e.target.closest('[data-reset-circuit-ratings]')){
  delete model.circuit_suspension_limits_kN;
  invalidKeys.delete('circuit_suspension_limits_kN');
  invalidate();render();
  $('#field-circuit_suspension_limits_kN')?.focus();
  return;
 }
 if(e.target.closest('[data-route-import]')){
  openRouteImport();
  return;
 }
 if(e.target.closest('[data-open-support-conversion]')){
  openSupportConversion();
  return;
 }
 if(e.target.closest('[data-check-layout]')){
  const request=++navigationId;
  if(validatePage())void verifyLayout(request,true);
  return;
 }
 const addZone=e.target.closest('[data-zone-add]'),removeZone=e.target.closest('[data-zone-remove]');
 if(addZone||removeZone){
  const rows=[...beamZoneRows()];
  if(addZone)rows.push({start_m:'',end_m:'',added_ei_kNm2:''});
  else rows.splice(Number(removeZone.dataset.zoneRemove),1);
  setBeamZoneRows(rows);
  if(!beamZoneProblem())invalidKeys.delete('beam_reinforcements');
  invalidate();render();
  showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
  (addZone?$(`[data-beam-zone="${rows.length-1}"][data-zone-key="start_m"]`):$('#field-beam_reinforcements'))?.focus();
  return;
 }
 const add=e.target.closest('[data-route-add]'), remove=e.target.closest('[data-route-remove]');
 if(!add&&!remove)return;
 const rows=[...routeRows()];
 if(add)rows.push({name:'',longitudinal_pct:'',cross_pct:''});
 else rows.splice(Number(remove.dataset.routeRemove),1);
 model.route_sections=rows;
 invalidKeys.delete('route_sections');
 invalidate();render();
 showPageError(visibleFields(fields[page]).filter(f=>invalidKeys.has(f[0])));
 if(add)$(`[data-route-row="${rows.length-1}"][data-route-key="name"]`)?.focus();
 else $('#field-route_sections')?.focus();
};
$('#form').onchange=e=>{
 if(e.target.dataset.key!=='n'||!axleCountPending)return;
 commitAxleCount();
 if(overviewMode&&explicitLayout())render();
};
$('#prev').onclick=()=>{const previous=availablePages().filter(i=>i<page).pop();if(previous!==undefined)void openInputPage(previous)};
$('#next').onclick=()=>{
 const next=availablePages().find(i=>i>page);
 if(next!==undefined)openInputPage(next);
 else void run();
};
type RouteImportRow = {line:number;values:Model};
type RouteImportPreview = {rows:RouteImportRow[];max_model_bytes:number};
const routeImportDialog=document.querySelector<HTMLDialogElement>('#route-import')!;
const routeImportFile=document.querySelector<HTMLInputElement>('#route-import-file')!;
const routeImportMode=document.querySelector<HTMLSelectElement>('#route-import-mode')!;
const routeImportStatus=document.querySelector<HTMLElement>('#route-import-status')!;
const routeImportApply=document.querySelector<HTMLButtonElement>('#route-import-apply')!;
let routeImportRequest=0;
let routeImport: (RouteImportPreview&{modelRevision:number})|null=null;
function showRouteImportStatus(message='',error=false){
 routeImportStatus.textContent=message;
 routeImportStatus.classList.toggle('error',error);
}
function resetRouteImport(){
 routeImportRequest++;
 routeImport=null;
 $('#route-import-preview').hidden=true;
 routeImportApply.disabled=true;
 showRouteImportStatus();
}
function openRouteImport(){
 resetRouteImport();
 routeImportFile.value='';
 routeImportMode.value='append';
 routeImportApply.textContent='追加路段';
 routeImportDialog.showModal();
}
function routeImportDraft(): {rows:Model[];first:number}|undefined {
 if(!routeImport||routeImport.modelRevision!==revision||!routeImportDialog.open)return;
 const replacing=routeImportMode.value==='replace';
 if(!replacing&&model.route_sections!=null&&!Array.isArray(model.route_sections)){
  showRouteImportStatus('现有路段格式有误，请改用替换方式。',true);
  return;
 }
 const existing=replacing?[]:routeRows();
 const rows=[...existing,...routeImport.rows.map(row=>row.values)];
 const modelSize=new TextEncoder().encode(JSON.stringify({...model,route_sections:rows})).byteLength;
 if(modelSize>routeImport.max_model_bytes){
  showRouteImportStatus('写入后将超出单个模型的容量。可拆分勘测表，分别保存和计算。',true);
  return;
 }
 const problem=routeSectionProblem(rows);
 if(problem){
  const incoming=routeImport.rows[problem.index-existing.length];
  const fieldMessage=problem.message.replace(/^第 \d+ 路段/,'路段');
  showRouteImportStatus(incoming?`CSV 第 ${incoming.line} 行：${fieldMessage}`:`现有${problem.message}。修正后再追加，或改用替换方式。`,true);
  return;
 }
 const count=routeImport.rows.length;
 showRouteImportStatus(replacing?`将用表中 ${count} 个路段替换现有 ${routeRows().length} 个路段。`:`将追加 ${count} 个路段，合计 ${rows.length} 个。`);
 return {rows,first:existing.length};
}
function updateRouteImportMode(){
 routeImportApply.textContent=routeImportMode.value==='replace'?'替换路段':'追加路段';
 routeImportApply.disabled=!routeImportDraft();
}
routeImportMode.onchange=updateRouteImportMode;
routeImportFile.onchange=async ()=>{
 resetRouteImport();
 const file=routeImportFile.files?.[0];
 if(!file)return;
 const request=routeImportRequest, current=revision;
 const active=()=>request===routeImportRequest&&current===revision&&routeImportDialog.open;
 showRouteImportStatus('正在读取勘测表…');
 try{
  const response=await fetch('/api/route-table',{method:'POST',headers:{'Content-Type':'text/csv'},body:file});
  const data=await response.json() as RouteImportPreview&{error?:string};
  if(!active())return;
  if(!response.ok)throw Error(data.error||'无法读取勘测表');
  const values=(row:Model)=>routeSectionFields.map(([key])=>`<td>${esc(row[key]==='-'?'未测':row[key]??'沿用')}</td>`).join('');
  $('#route-import-preview tbody').innerHTML=data.rows.map(({line,values:row})=>
   `<tr><td>${line}</td><th scope="row">${esc(row.name)}</th>${values(row)}</tr>`).join('');
  $('#route-import-preview').hidden=false;
  routeImport={rows:data.rows,max_model_bytes:data.max_model_bytes,modelRevision:current};
  updateRouteImportMode();
 }catch(error){
  if(active())showRouteImportStatus(error instanceof TypeError?'暂时无法连接计算服务。':String(error.message||'无法读取勘测表'),true);
 }
};
routeImportApply.onclick=()=>{
 const draft=routeImportDraft();
 if(!draft)return;
 model.route_sections=draft.rows;
 invalidKeys.delete('route_sections');
 routeImportDialog.close();
 invalidate();
 render();
 showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
 $(`[data-route-row="${draft.first}"][data-route-key="name"]`)?.focus();
};
type SupportConversion = {
 length_m:number; cargo_x_m:number;
 supports:{source_row:number; source_offset:number; x_m:number; offset_mm:number}[];
 fields:{beam_front_m:number;beam_rear_m:number;beam_extra_supports:string};
};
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
 const request=conversionRequest, current=revision;
 const active=()=>request===conversionRequest&&current===revision&&supportConversionDialog.open;
 const status=$('#support-conversion-status');
 const form=new FormData(supportConversionForm);
 const payload={
  n:model.n,a_m:model.a_m,beam_cargo_xg_mm:model.beam_cargo_xg_mm,
  reference:form.get('reference'),position_unit:form.get('position_unit'),
  positions:String(form.get('positions')??'').trim(),
  elevations:String(form.get('elevations')??'').trim(),height_unit:form.get('height_unit')
 };
 status.textContent='正在换算…';
 try{
  const response=await fetch('/api/beam-support-conversion',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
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
 if(!supportConversion||supportConversion.modelRevision!==revision||!supportConversionDialog.open)return;
 const values=supportConversion.result.fields;
 for(const key of ['beam_front_m','beam_rear_m','beam_extra_supports'] as const){
  model[key]=values[key];
  invalidKeys.delete(key);
 }
 resetSupportConversion();
 supportConversionDialog.close();
 invalidate();
 render();
 showPageError(visibleFields(fields[page]).filter(field=>invalidKeys.has(field[0])));
 focusInvalidField('beam_front_m');
};
function projectFileStem(input:Model|null):string {
 const name=String(input?.case_name||'运输模型').replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').replace(/[. ]+$/g,'')||'运输模型';
 return (trainingModel(input)?'练习-':'')+name;
}
function download(name,data){let a=document.createElement('a');let url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),600000)}

type ProjectLocation = {name:string;path:string};
type ReviewVerification = {
 archive_name:string;project_name:string;exported_at_utc:string;file_count:number;model:Model|null;
 same_engine:boolean;replay:'match'|'different'|'unavailable';differences:string[];reason:string;
};
type RecoveryError={error:string};
type RecoveryItem={id:string;title?:string;source_name?:string;saved_at?:string;error?:string};
type RecoveryRecord={model:Model;page:number;source_name:string;saved_at:string};
type ProjectBridge = {
 open_project():Promise<(ProjectLocation & {model:Model;as_copy?:boolean})|null>;
 choose_reference_model():Promise<ComparisonReference|{error:string}|null>;
 verify_review():Promise<ReviewVerification|{error:string}|null>;
 save_project(model:Model,saveAs:boolean):Promise<ProjectLocation|null>;
 save_export(filename:string,encoded:string):Promise<{name?:string;error?:string}|null>;
 clear_project():Promise<void>;
 project_ui_ready():Promise<void>;
 write_recovery(model:Model,page:number,sourceName:string):Promise<RecoveryError|null>;
 clear_recovery():Promise<RecoveryError|null>;
 list_recovery():Promise<RecoveryItem[]|RecoveryError>;
 restore_recovery(id:string):Promise<RecoveryRecord|RecoveryError>;
 discard_recovery(id:string):Promise<RecoveryError|{cancelled:true}|null>;
};
let projectLocation: ProjectLocation|null=null, projectBusy=false;
let recoveryWork=Promise.resolve(),recoveryTimer:number|undefined,recoverySource='',bridgeConnected=false;
const projectDialog=document.querySelector<HTMLDialogElement>('#project-unsaved')!;
const reviewVerifyDialog=document.querySelector<HTMLDialogElement>('#review-verify')!;
const recoveryDialog=document.querySelector<HTMLDialogElement>('#project-recovery')!;
let recoveryItems:RecoveryItem[]=[],selectedRecovery='',recoveryLoading=false;
let verifiedReview:ReviewVerification|null=null;
function desktopProjects():ProjectBridge|undefined {
 const api=(window as any).pywebview?.api;
 return typeof api?.open_project==='function'?api:undefined;
}
function paintProjectState(message='',error=false){
 const status: HTMLElement=$('#project-file-status');
 status.textContent=message||(projectLocation?`${projectLocation.name} · ${changed?'未保存':'已保存'}`:changed?'模型尚未保存':'');
 status.title=message||(projectLocation?.path??'');
 status.classList.toggle('project-error',error);
}
function queueRecovery(work:()=>Promise<void>,failure:string){
 recoveryWork=recoveryWork.then(work).catch(()=>paintProjectState(failure,true));
 return recoveryWork;
}
function scheduleRecovery(){
 if(!changed||recoveryTimer!==undefined||typeof desktopProjects()?.write_recovery!=='function')return;
 recoveryTimer=window.setTimeout(()=>{
  recoveryTimer=undefined;
  void queueRecovery(async()=>{
   const api=desktopProjects();
   if(!changed||!api)return;
   const snapshot={...structuredClone(model),format:MODEL_FORMAT,schema_version:MODEL_VERSION};
   if(axleCountPending)alignLayoutRows(snapshot);
   const response=await api.write_recovery(snapshot,page,projectLocation?.name||recoverySource);
   if(response?.error)throw Error(response.error);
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
  const response=await api.clear_recovery();
  if(response?.error)throw Error(response.error);
 },'无法清理上次的自动草稿。');
}
function checkOpenedProject(data:any):Model {
 if(!data||Array.isArray(data)||typeof data!=='object')throw Error('模型格式无效');
 if(data.format&&data.format!==MODEL_FORMAT)throw Error('请选择稳行模型文件');
 const raw=data.schema_version??1, version=Number(raw);
 if(typeof raw==='boolean'||!Number.isInteger(version)||version<1)throw Error('模型版本信息无效');
 if(version>MODEL_VERSION)throw Error('此模型由更新版本保存，请升级软件后打开');
 if(data.format!==MODEL_FORMAT&&!legacyProjectKeys.some(key=>Object.prototype.hasOwnProperty.call(data,key)))throw Error('请选择包含输入参数的稳行模型文件。');
 return data;
}
async function saveModel(saveAs=false):Promise<boolean>{
 const snapshot={...calculationInput(structuredClone(model)),format:MODEL_FORMAT,schema_version:MODEL_VERSION,saved_at:new Date().toISOString()};
 if(axleCountPending)alignLayoutRows(snapshot);
 const api=desktopProjects(), observed=editVersion;
 if(!api){
  download(projectFileStem(snapshot)+'.stab_model',snapshot);
  paintProjectState('请在下载位置核对文件');
  return false;
 }
 const file=await api.save_project(snapshot,saveAs);
 if(!file)return false;
 projectLocation=file;
 if(observed===editVersion)changed=false;
 paintProjectState();
 if(!changed)await clearActiveRecovery();
 return !changed;
}
async function confirmProjectChange(action:string):Promise<boolean>{
 if(!changed)return true;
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
 if(projectBusy)return;
 projectBusy=true;
 try{await work()}catch(error){paintProjectState(friendlyError(error.message),true)}finally{projectBusy=false}
}
function displayProject(input:Model,location:ProjectLocation|null,recovered?:RecoveryRecord){
 inputIssuesRequested=false;
 paintInputIssues([]);
 model=normalizeModel(input);
 axleCountPending=false;
 projectLocation=location;
 recoverySource=recovered?.source_name??'';
 page=recovered&&availablePages().includes(recovered.page)?recovered.page:0;
 overviewMode=false;invalidKeys=new Set();
 $('#toggle-view').textContent='分组总览';
 $('#back-input').click();invalidate(!!recovered);
 if(!recovered)void clearActiveRecovery();
 $('#status').textContent='待计算';$('#status').className='status';
 $('#page-error').hidden=true;
 render();paintProjectState();
}
function newModel(){return projectAction(async()=>{
 if(!await confirmProjectChange('新建模型'))return;
 await desktopProjects()?.clear_project();
 displayProject(blankModel(),null);
 $('#field-case_name')?.focus();
})}
function openModel(){
 const api=desktopProjects();
 if(!api){if(!projectBusy)$('#file').click();return}
 return projectAction(async()=>{
  if(!await confirmProjectChange('打开其他模型'))return;
  const file=await api.open_project();
  if(file)displayProject(checkOpenedProject(file.model),file.as_copy?null:file);
 });
}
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
  if(offer&&response.length&&!changed&&!projectLocation&&!projectBusy&&!document.querySelector('dialog[open]')&&$('#basis-modal').hidden){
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
 if(projectBusy||recoveryDialog.open)return;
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
 const response=await desktopProjects()?.discard_recovery(selectedRecovery);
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
  const record=await api.restore_recovery(key);
  if('error' in record)throw Error(record.error);
  const input=checkOpenedProject(record.model);
  recoveryDialog.close();
  displayProject(input,null,record);
  paintProjectState('已恢复草稿 · 待保存');
  $('#step-title')?.scrollIntoView({block:'nearest'});
 }catch(error){
  scheduleRecovery();
  showRecoveryStatus(String(error.message||'无法恢复工程草稿。'),true);
 }finally{
  recoveryLoading=false;
  $('#recovery-close').disabled=false;
  updateRecoverySelection();
 }
});
recoveryDialog.addEventListener('cancel',event=>{if(projectBusy)event.preventDefault()});
function showReviewVerifyStatus(message='',error=false){
 const status=$('#review-verify-status');
 status.textContent=message;
 status.classList.toggle('error',error);
}
function openReviewVerify(){
 if(projectBusy||reviewVerifyDialog.open)return;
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
reviewVerifyDialog.addEventListener('cancel',event=>{if(projectBusy)event.preventDefault()});
$('#review-verify-open').onclick=()=>projectAction(async()=>{
 if(!reviewVerifyDialog.open||!verifiedReview?.model)return;
 const input=checkOpenedProject(verifiedReview.model);
 reviewVerifyDialog.close();
 if(!await confirmProjectChange('载入模型副本')){
  reviewVerifyDialog.showModal();
  return;
 }
 await desktopProjects()?.clear_project();
 displayProject(input,null);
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
   const data=checkOpenedProject(JSON.parse(await file.text()));
   if(await confirmProjectChange('打开其他模型'))displayProject(data,null);
 });
};
(window as any).requestProjectClose=async():Promise<boolean>=>{
 if(projectBusy)return false;
 let allowed=false;
 await projectAction(async()=>{
  allowed=await confirmProjectChange('关闭工作台');
  if(allowed)await clearActiveRecovery();
 });
 return allowed;
};
function connectProjectBridge(){
 const api=desktopProjects();
 $('#save-as').hidden=!api;
 $('[data-menu="review"]').hidden=typeof api?.verify_review!=='function';
 $('[data-menu="recovery"]').hidden=typeof api?.list_recovery!=='function';
 if(!api||bridgeConnected)return;
 bridgeConnected=true;
 api.project_ui_ready().then(()=>{
  scheduleRecovery();
  return refreshRecovery(true);
 }).catch(error=>paintProjectState(friendlyError(error.message),true));
}
window.addEventListener('pywebviewready',connectProjectBridge);
connectProjectBridge();
window.addEventListener('beforeunload',event=>{
 if(changed&&!desktopProjects()){event.preventDefault();event.returnValue=''}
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
type ResultPanel = 'overview' | 'drawings' | 'engineering' | 'compare' | 'process';
const resultTabs = Array.from(document.querySelectorAll<HTMLButtonElement>('#result-tabs [data-result-tab]'));
const openedResultPanels = new Set<ResultPanel>();
function openResultPanel(panel: ResultPanel, drawing?: DrawingSelection & {kind: DrawingKind}){
 if(!resultModel)return;
 const activeTab=resultTabs.find(tab=>tab.dataset.resultTab===panel && !tab.hidden);
 if(!activeTab)return;
 for(const tab of resultTabs){
  const active=tab===activeTab;
  tab.setAttribute('aria-selected',String(active));
  tab.tabIndex=active?0:-1;
  document.getElementById(tab.getAttribute('aria-controls')!)!.hidden=!active;
 }
 const firstVisit=!openedResultPanels.has(panel);
 openedResultPanels.add(panel);
 if(panel==='drawings')requestAnimationFrame(fitDrawingArea);
 if(panel==='drawings'&&(firstVisit||drawing))void showDrawing(drawing?.kind??'support',resultModel,drawingToken,drawing);
 if(panel==='engineering'&&firstVisit)renderEngineering(resultModel,revision,result.results.structural);
 if(panel==='process'&&firstVisit)renderProcess(result.steps);
 window.scrollTo(0,0);
 activeTab.focus({preventScroll:true});
}
for(const tab of resultTabs)tab.addEventListener('click',()=>openResultPanel(tab.dataset.resultTab as ResultPanel));
$('#result-tabs').addEventListener('keydown',(event:KeyboardEvent)=>{
 const tabs=resultTabs.filter(tab=>!tab.hidden);
 const current=tabs.indexOf(event.target as HTMLButtonElement);
 const offset=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:0;
 if(current<0||(!offset&&event.key!=='Home'&&event.key!=='End'))return;
 event.preventDefault();
 const index=offset?(current+offset+tabs.length)%tabs.length:event.key==='Home'?0:tabs.length-1;
 openResultPanel(tabs[index].dataset.resultTab as ResultPanel);
});
type ComparisonReference={name:string;model:Model};
type ComparisonValue=number|string|null;
type ComparisonRow={key:string;label:string;unit:string;digits:number;baseline:ComparisonValue;current:ComparisonValue;
 baseline_note:string;current_note:string;delta:number|null};
type ComparisonResult={baseline_name:string;current_name:string;notices:string[];groups:{title:string;rows:ComparisonRow[]}[]};
const comparisonChoose=document.querySelector<HTMLButtonElement>('#comparison-choose')!;
const comparisonExample=document.querySelector<HTMLSelectElement>('#comparison-example')!;
const comparisonFile=document.querySelector<HTMLInputElement>('#comparison-file')!;
const comparisonExport=document.querySelector<HTMLButtonElement>('#comparison-export')!;
const comparisonContent=document.querySelector<HTMLElement>('#comparison-content')!;
const comparisonStatus=document.querySelector<HTMLElement>('#comparison-status')!;
let comparisonRequest=0;
let comparisonResult:ComparisonResult|null=null;
let comparisonLabels={baseline:'',current:''};

function setComparisonStatus(message='',error=false){
 comparisonStatus.textContent=message;
 comparisonStatus.classList.toggle('error',error);
}
function setComparisonBusy(busy:boolean){
 comparisonChoose.disabled=comparisonExample.disabled=comparisonExport.disabled=busy;
}
function clearComparison(){
 comparisonRequest++;
 comparisonResult=null;
 comparisonContent.replaceChildren();
 comparisonExample.value='';
 comparisonExport.hidden=true;
 setComparisonBusy(false);
 setComparisonStatus();
}
function comparisonRating(value:ComparisonValue):ComparisonValue{
 return value==='不满足'?'不合格':value==='待核'?'待核定':value==='满足'?'合格':value;
}
function comparisonLabel(row:ComparisonRow){
 return row.key==='failed'?'不合格项目':row.key==='pending'?'待核定项目':row.label;
}
function formatComparison(value:ComparisonValue,digits:number,signed=false){
 if(value===null)return '—';
 if(typeof value==='string')return esc(professionalText(value));
 const rounded=Number(value.toFixed(digits));
 return (signed&&rounded>0?'+':'')+rounded.toFixed(digits);
}
function exampleProjectName(value:string):string{
 return value==='教材例4-1 · 四托架与纵梁加强'?'算例 4-1 · 四托架与纵梁加强':value;
}
function comparisonPracticeTitle(input:Model):string {
 return examples.find(example=>example.name===input.training_case)?.lesson?.title||'';
}
function renderComparison(data:ComparisonResult,labels:{baseline:string;current:string}){
 const plan=(side:'baseline'|'current',heading:string)=>{
  const name=side==='baseline'?data.baseline_name:data.current_name;
  const label=labels[side];
  return `<div><small>${heading}</small><strong>${esc(name)}</strong>${label&&label!==name?`<small>${esc(label)}</small>`:''}</div>`;
 };
 const groups=data.groups.map(group=>{
  const rows=group.rows.map(row=>{
   const cell=(side:'baseline'|'current')=>{
    const value=row[side];
    const fail=value==='不满足'||value==='支承范围外'||value==='超过额定载荷'||value==='回路卸载并超载';
    return `<td${fail?' class="comparison-failure"':''}>${formatComparison(row.key==='verdict'?comparisonRating(value):value,row.digits)}${row[`${side}_note`]?`<small class="comparison-cell-note">${esc(row[`${side}_note`])}</small>`:''}</td>`;
   };
   return `<tr data-comparison-metric="${esc(row.key)}"><th scope="row">${esc(comparisonLabel(row))}${row.unit?` / ${esc(row.unit)}`:''}</th>${cell('baseline')}${cell('current')}<td>${formatComparison(row.delta,row.digits,true)}</td></tr>`;
  });
  return `<div class="comparison-table-wrap"><table class="comparison-table"><caption>${esc(group.title)}</caption><thead><tr><th scope="col">项目</th><th scope="col">基准</th><th scope="col">当前</th><th scope="col">变化</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
 });
 comparisonContent.innerHTML=`<div class="comparison-plans">${plan('baseline','基准方案')}${plan('current','当前方案')}</div>
  <p class="comparison-explanation">变化量为当前值减基准值，百分数之差按百分点读取。横线表示该项无有效结果或无可比差值。</p>
  ${data.notices.map(message=>`<p class="comparison-notice">${esc(message)}</p>`).join('')}${groups.join('')}`;
}
async function chooseComparison(load:()=>Promise<ComparisonReference|null>){
 if(!resultModel||comparisonChoose.disabled)return;
 const snapshot=resultModel, calculation=revision, request=++comparisonRequest;
 const active=()=>request===comparisonRequest&&revision===calculation;
 const source=comparisonPracticeTitle(snapshot)||projectLocation?.name||'';
 const label=[source,changed?'含未保存修改':''].filter(Boolean).join(' · ');
 setComparisonBusy(true);
 setComparisonStatus();
 try{
  const reference=await load();
  if(!reference||!active())return;
  setComparisonStatus('正在复算基准方案…');
  const response=await fetch('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({baseline:reference.model,current:snapshot})});
  const data=await response.json();
  if(!active())return;
  if(!response.ok)throw Error(friendlyError(data.error||'无法比较这两份方案。'));
  const displayName=(name:string,input:Model)=>name==='示例'?comparisonPracticeTitle(input)||name:name;
  comparisonResult={...data,baseline_name:displayName(data.baseline_name,reference.model),
   current_name:displayName(data.current_name,snapshot)};
  comparisonLabels={baseline:reference.name,current:label};
  renderComparison(comparisonResult,comparisonLabels);
  comparisonExport.hidden=false;
  setComparisonStatus();
 }catch(error){
  if(active())setComparisonStatus(error instanceof TypeError?'无法连接计算服务，请重试。':String(error.message||error),true);
 }finally{
  if(active())setComparisonBusy(false);
 }
}
comparisonChoose.onclick=()=>{
 const api=desktopProjects();
 if(!api?.choose_reference_model){comparisonFile.click();return}
 void chooseComparison(async()=>{
  const selected=await api.choose_reference_model();
  if(selected&&'error' in selected)throw Error(selected.error);
  return selected as ComparisonReference|null;
 });
};
comparisonFile.onchange=()=>{
 const file=comparisonFile.files?.[0];
 comparisonFile.value='';
 if(file)void chooseComparison(async()=>({name:file.name,model:JSON.parse((await file.text()).replace(/^\ufeff/,''))}));
};
comparisonExample.onchange=()=>{
 const example=examples.find(item=>item.name===comparisonExample.value);
 comparisonExample.value='';
 if(example)void chooseComparison(async()=>({name:example.lesson?.title||example.name,model:example.model}));
};
comparisonExport.onclick=async()=>{
 if(!comparisonResult||comparisonExport.disabled)return;
 const compared=comparisonResult, request=comparisonRequest;
 const csvValue=(value:ComparisonValue)=>{
  if(value===null)return '';
  if(typeof value==='number')return String(value);
  const literal=/^[\s\u0000-\u001f]*[=+\-@＝＋－＠]/.test(value)||/^[\t\r\n]/.test(value)?"'"+value:value;
  return '"'+literal.replace(/"/g,'""')+'"';
 };
 const rows:ComparisonValue[][]=[['基准方案',compared.baseline_name,comparisonLabels.baseline],
  ['当前方案',compared.current_name,comparisonLabels.current],['变化量为当前值减基准值，百分数之差按百分点读取。'],
  ...compared.notices.map(message=>[message]),['分组','项目','单位','基准','基准工况','当前','当前工况','变化']];
 for(const group of compared.groups)for(const row of group.rows)
  rows.push([group.title,comparisonLabel(row),row.unit,row.key==='verdict'?comparisonRating(row.baseline):row.baseline,row.baseline_note,row.key==='verdict'?comparisonRating(row.current):row.current,row.current_note,row.delta]);
 setComparisonBusy(true);
 try{
  const blob=new Blob(['\ufeff',rows.map(row=>row.map(csvValue).join(',')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});
  const status=await saveExport(blob,projectFileStem(resultModel)+'-方案对比.csv');
  if(request===comparisonRequest)setComparisonStatus(status);
 }catch(error){
  if(request===comparisonRequest)setComparisonStatus('导出失败，'+String(error.message||error),true);
 }finally{
  if(request===comparisonRequest)setComparisonBusy(false);
 }
};
async function run(){
 const button=$('#calculate');
 if(button.disabled)return;
 navigationId++;
 commitAxleCount();
 syncDerivedStandard();
 inputIssuesRequested=true;
 const issues=collectInputIssues();
 if(issues.length){paintInputIssues(issues,true);return}
 paintInputIssues([]);
 const current=++revision, snapshot=calculationInput(structuredClone(model));
 clearDrawings();
 button.disabled=true;
 $('#input-error').hidden=true;
 button.textContent='检查输入…';
 try{
  const preflight=await semanticInputIssues(snapshot);
  if(current!==revision)return;
  if(preflight.length){paintInputIssues(preflight,true);return}
  button.textContent='计算中…';
  const response=await fetch('/api/calculate-presentation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
  const data=await response.json();
  if(current!==revision)return;
  if(!response.ok)throw Error(friendlyError(data.error||'计算失败'));
  inputIssuesRequested=false;
  result=data;
  resultModel=snapshot;
  showResult();
  prepareDrawings();
  $('#result-project-name').textContent=[exampleProjectName(snapshot.case_name||'未命名项目'),snapshot.vehicle_name].filter(Boolean).join(' · ');
  $('#result-tab-engineering').hidden=!data.results.structural;
  $('#input-page').hidden=true;
  $('#results-page').hidden=false;
  document.body.classList.add('results-mode');
  openResultPanel('overview');
 }catch(err){
  if(current!==revision)return;
  const message=String(err.message);
  let index=/第 \d+ 路段|路段工况/.test(message)?7:fields.findIndex(group=>group.fields.some(field=>message.includes(field[1])));
  if(index<0 && /纵列/.test(message))index=2;
  if(/组合重心位于支承|手工编点/.test(message))index=3;
  if(index<0 && /编点|悬架布置|合力点|合力位置|轴数/.test(message))index=3;
  if(index<0 && /货物支点|货物重心|受力计算|液压回路支承/.test(message))index=4;
  if(index<0 && /风力|地面粗糙度/.test(message))index=6;
  if(index<0 && /口径/.test(message))index=7;
  if(index>=0){
   const target=visibleFields(fields[index]).find(field=>message.includes(field[1]));
   const fallback=index===3?(explicitLayout()?'suspension_grid':model.manual?'mp_xA':'xg_mm'):
     visibleFields(fields[index])[0]?.[0];
   paintInputIssues([{page:index,key:target?.[0]??fallback??'',label:target?.[1]??fields[index].title,message}],true);
   return;
  }
  $('#input-error').textContent='无法完成计算：'+message;
  $('#input-error').hidden=false;
  window.scrollTo(0,0);
 }finally{
  button.disabled=false;
  button.innerHTML='开始计算 <span>→</span>';
 }
}
function showResult(){
 $('#review-export').disabled=false;
 $('#review-export-status').textContent='';
 const r=result.results;
 renderPracticeResult(r);
 if(r.hydraulic){showHydraulicResult(r);return}
 const state=assessmentStyle(r.assessment.state);
 let metric=(label,key,unit)=>`<div class="metric">${label}<strong>${typeof r[key]==='number'?r[key].toFixed(2):'—'} ${unit}</strong></div>`;setVerdict(r.assessment);$('#result').innerHTML=`${assessmentHTML(r.assessment)}<div class="result-level ${state}"><small>稳定性评价</small><br><strong>${esc(r.level==='不足'?'稳定性不足':(r.level||'—')+' 级')}</strong><p>${esc(professionalText(r.level_desc))}</p></div>${r.lateral_ok===false?'<div class="warnings"><strong>当前道路横坡未满足计算条件，请检查运输条件并复核方案。</strong></div>':''}<div class="metrics">${metric('允许横坡','ak_deg','°')}${metric('允许横倾角','psik_deg','°')}${metric('给定横坡下实际ψ','actual_psi_deg','°')}${metric('β1','beta1_deg','°')}${metric('β2','beta2_deg','°')}${metric('组合重心高度','H_mm','mm')}${metric('几何稳定角','phi_deg','°')}${metric('塌点临界重心高度','Hp_mm','mm')}${metric('塌点后倾斜角','theta_deg','°')}</div>${r.beta_calibration_note?`<p class="axle-load-note">横坡倾角标定：${esc(professionalText(r.beta_calibration_note))}（口径：${esc(professionalText(r.lateral_beta_mode||'—'))}）</p>`:''}${r.actual_lateral?`<p class="axle-load-note">给定横坡下：α=${r.actual_lateral.alpha_deg?.toFixed(3)??'—'}°，β1=${r.actual_lateral.beta1_deg?.toFixed(3)??'—'}°，β2=${r.actual_lateral.beta2_deg?.toFixed(3)??'—'}°，ψ实际=${r.actual_lateral.psi_deg?.toFixed(3)??'—'}°，实际车板倾角（不含β0）=${r.actual_lateral.deck_tilt_deg?.toFixed(3)??'—'}°</p>`:''}<div class="collapse-result ${r.collapse_ok===true?'ok':'warn'}"><strong>塌点校核：${r.collapse_ok===true?'满足':r.collapse_ok===false?'不满足':'无法判定'}</strong><span>按 C 回路外端第 ${r.collapse_axle} 轴右侧限位假设计算。</span></div>${result.warnings.length?`<div class="warnings"><strong>计算提示</strong><ul>${result.warnings.map(w=>`<li>${esc(friendlyError(w).replace(/β1/g,'轮胎变形角').replace(/β2/g,'储能器倾斜角'))}</li>`).join('')}</ul></div>`:''}${beamOverview(r.structural)}<div class="result-advice">${(r.level_advice||[]).length?`<strong>控制建议</strong><ul>${r.level_advice.map(a=>`<li>${esc(professionalText(a))}</li>`).join('')}</ul>`:''}</div><div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;$('#export-result').onclick=saveCalculationData;document.querySelectorAll<HTMLButtonElement>('#result [data-export]').forEach(b=>b.onclick=()=>exportFile(b))}
function supportTable(supports: any[]): string {
 if(!supports?.length)return '';
 return `<div class="support-table"><table><caption>货物托架反力</caption><thead><tr><th scope="col">托架</th><th scope="col">距前端 / m</th><th scope="col">反力 / kN</th><th scope="col">间隙 / mm</th><th scope="col">状态</th></tr></thead><tbody>${supports.map((s,i)=>`<tr><th scope="row">${i+1}</th><td>${s.x_m.toFixed(3)}</td><td>${s.force_kN.toFixed(2)}</td><td>${s.gap_mm.toFixed(3)}</td><td>${s.force_kN>1e-6?'承载':s.gap_mm>1e-6?'脱空':'零载'}</td></tr>`).join('')}</tbody></table></div>`;
}
function circuitRating(hydraulic:any,group:string):number {
 return hydraulic.circuit_limits_kN?.[group]??hydraulic.limit_kN;
}
function hydraulicStabilityPanel(h:any): string {
 const g=h.stability;
 if(!g)return '';
 const a=g.actual||{};
 const low=g.low_side||{};
 const side=g.side||{};
 const fmt=(v:any,n=2)=>typeof v==='number'?v.toFixed(n):'—';
 const psiActual=typeof a.psi_deg==='number'?`${a.psi_deg.toFixed(3)}°`:(a.state||'未求得');
 const loaded=(low.loaded_circuits||[]).map((x:any)=>`${esc(x.group)} ${fmt(x.force_kN,1)} kN（${(x.share*100).toFixed(1)}%）`).join('、');
 const cal=(g.calibration&&g.calibration.notes||[]).join('；');
 const twin=g.twin&&g.twin.enabled?`<p class="axle-load-note">拼车：${esc(g.twin.assumptions?.[0]||'')} ${esc(g.twin.assumptions?.[1]||'')}</p>`:'';
 return `<section class="road-result" aria-label="横坡附加倾斜分级" data-export-scope>
  <div class="road-result-head"><div><h3>横坡附加倾斜分级（αk / ψk）</h3>
   <p>口径：${esc(g.mode||'—')} · 控制：${esc(g.main_mode||'—')} · 等级 ${esc(g.level||'—')}</p></div>
   <span class="status ${g.lateral_ok?'done':'error'}">${g.lateral_ok?'给定横坡满足':'给定横坡不满足'}</span></div>
  <div class="metrics">
   <div class="metric">允许横坡 αk<strong>${fmt(g.ak_deg)}°</strong></div>
   <div class="metric">允许横倾角 ψk<strong>${fmt(g.psik_deg)}°</strong></div>
   <div class="metric">给定横坡下实际 ψ实际<strong>${psiActual}</strong></div>
   <div class="metric">实际车板倾角（不含β0）<strong>${typeof a.deck_tilt_deg==='number'?a.deck_tilt_deg.toFixed(3)+'°':'—'}</strong></div>
   <div class="metric">β1 / β2<strong>${fmt(g.beta1_deg)}° / ${fmt(g.beta2_deg)}°</strong></div>
   <div class="metric">β0 装载误差角<strong>${fmt(g.beta0_deg)}°</strong></div>
  </div>
  <p class="axle-load-note">等效左右受力点：左 ${esc(JSON.stringify(side.left_point_m||[]))} m（${fmt(side.left_count,0)} 架），右 ${esc(JSON.stringify(side.right_point_m||[]))} m（${fmt(side.right_count,0)} 架），等效 b=${fmt(side.b_eff_mm,1)} mm；${esc(g.slope_direction_basis||'')}</p>
  ${g.triangle_points_m?`<p class="axle-load-note">回路合力点 / 支承三角形：${Object.entries(g.triangle_points_m).map(([k,p]:any)=>`${esc(k)}(${Number(p[0]).toFixed(3)}, ${Number(p[1]).toFixed(3)}) m`).join('；')}</p>`:''}
  <p class="axle-load-note">几何低侧：${esc(low.slope_low_side||'—')}；实际重载侧：${esc(low.acting_low_side||'—')}；承载最大回路：${esc(low.heaviest_circuit||'—')}${loaded?`；反力排序：${loaded}`:''}</p>
  <p class="axle-load-note">${esc(low.rule||'')}</p>
  ${cal?`<p class="axle-load-note">倾角标定：${esc(cal)}</p>`:''}
  ${twin}
  ${h.twin_response?.route?`<p class="axle-load-note">车组连接响应（给定坡面）：相对竖向 ${Number(h.twin_response.route.relative_vertical_mm).toFixed(3)} mm，相对俯仰 ${Number(h.twin_response.route.relative_pitch_deg).toFixed(4)}°，相对扭转 ${Number(h.twin_response.route.relative_roll_deg).toFixed(4)}°</p>`:''}
 </section>`;
}
function showHydraulicResult(r: any){
 const h=r.hydraulic;
 const safe=r.assessment.state==='满足';
 const groups=h.circuits.map((c:any)=>String(c.group));
 const screeningIssues=h.failure_cases.filter((c:any)=>c.state!=='剩余三点静载满足');
 const noContactOverload=h.collapse.filter((c:any)=>c.state==='载荷转移完成，未触限位'&&c.remaining_state==='剩余回路超载');
 const afterContactOverload=h.collapse.filter((c:any)=>c.settled?.overloaded_circuits?.length||c.settled?.overloaded_stops?.length);
 setVerdict(r.assessment);
 const angleRows=h.geometry.map((entry:any)=>`<tr><th scope="row">${esc(entry.direction)}</th><td>${entry.angle_deg===null?'—':entry.angle_deg.toFixed(2)+'°'}</td><td>${esc(entry.unloads??'—')}</td></tr>`).join('');
 const force=(value:number,phase:'level'|'route')=>h.states[phase]==='支承范围外'?'—':Math.max(0,value).toFixed(2);
 const circuits=h.circuits.map((c:any)=>`<tr><th scope="row">${esc(c.group)}</th><td>${c.count}</td><td>${c.x_m.toFixed(3)} / ${c.y_m.toFixed(3)}</td><td>${force(c.level_kN,'level')}</td><td>${force(c.route_kN,'route')}</td><td>${force(c.route_per_suspension_kN,'route')}</td><td data-circuit-rated="${esc(c.group)}">${circuitRating(h,c.group).toFixed(2)}</td></tr>`).join('');
 const ratingNote=h.circuit_limits_kN?'按回路核对额定值':`单悬架额定 ${h.limit_kN.toFixed(2)} kN`;
 $('#result').innerHTML=`${assessmentHTML(r.assessment)}<div class="result-level ${safe?'ok':'warn'}"><small>${groups.length} 回路支承静载</small><br><strong>${esc(h.states.route)}</strong><p>水平工况 ${esc(h.states.level)} · ${h.columns} 纵列 · ${ratingNote}</p></div>
  ${h.route_sections?routeSectionsSummary(h.route_sections,groups):''}
  ${screeningIssues.length?`<div class="settled-alert screening-alert"><div><strong>剩余回路筛查 · 未计机械限位</strong><ul>${screeningIssues.map((c:any)=>`<li>${esc(c.group)} 回路失压 · ${esc(c.state)}</li>`).join('')}</ul></div><a href="#fault-results">查看筛查明细</a></div>`:''}
  ${noContactOverload.length?`<div class="settled-alert"><strong>${noContactOverload.map((c:any)=>esc(c.group)).join('、')} 回路失压后未触限位，剩余回路超载</strong><a href="#first-contact-cases">查看首触分析</a></div>`:''}
  ${afterContactOverload.length?`<div class="settled-alert"><strong>${afterContactOverload.map((c:any)=>esc(c.group)).join('、')} 回路完全失压后有支承超载</strong><a href="#settled-cases">查看静载明细</a></div>`:''}
  <div class="metrics"><div class="metric">组合重心高出稳定面<strong>${h.height_m.toFixed(3)} m</strong></div><div class="metric">给定坡面法向荷载<strong>${h.normal_kN.toFixed(2)} kN</strong></div><div class="metric">坡面投影 · 纵向 / 横向<strong>${h.projected_x_m.toFixed(3)} / ${h.projected_y_m.toFixed(3)} m</strong></div></div>
  ${hydraulicStabilityPanel(h)}
  <div class="support-table"><table><caption>回路合力与悬架载荷</caption><thead><tr><th scope="col">回路</th><th scope="col">启用悬架</th><th scope="col">合力坐标 / m</th><th scope="col">水平反力 / kN</th><th scope="col">坡面反力 / kN</th><th scope="col">坡面单悬架 / kN</th><th scope="col">单悬架额定 / kN</th></tr></thead><tbody>${circuits}</tbody></table></div>
  ${axleLoadPanel(h)}
  ${h.road_loads?roadLoadSummary(h.road_loads,groups):''}
  <div class="hydraulic-detail"><div class="support-table"><table><caption>单方向几何临界角</caption><thead><tr><th scope="col">朝向</th><th scope="col">临界角</th><th scope="col">边界时卸载回路</th></tr></thead><tbody>${angleRows}</tbody></table></div>
  ${(groups.length===4||groups.length===6)?fourCircuitInputs(h.circuits):`<div class="support-table"><table><caption>单回路失压静态筛查</caption><thead><tr><th scope="col">失压回路</th><th scope="col">投影距剩余支承线段 / mm</th></tr></thead><tbody>${Object.entries<number>(h.loss_distance_m).map(([key,v])=>`<tr><th scope="row">${esc(key)}</th><td>${(v*1000).toFixed(1)}</td></tr>`).join('')}</tbody></table></div>`}</div>
  ${(groups.length===4||groups.length===6)?fourCircuitFailure(h.failure_cases,groups):''}
  ${collapseSummary(h)}
  <div class="warnings"><strong>计算范围</strong><ul>${result.warnings.map((message:string)=>`<li>${esc(professionalText(message))}</li>`).join('')}</ul></div>
  ${beamOverview(r.structural)}
  <div class="export-actions"><button class="text-button" id="export-result">导出计算数据 ↓</button><button class="text-button" data-export="report">导出计算报告 ↓</button></div><p id="export-message" aria-live="polite"></p>`;
 $('#export-result').onclick=saveCalculationData;
 document.querySelectorAll<HTMLButtonElement>('#result [data-export="report"]').forEach(button=>button.onclick=()=>exportFile(button));
 const routeExport=document.querySelector<HTMLButtonElement>('[data-export="route_csv"]');
 if(routeExport)routeExport.onclick=()=>exportFile(routeExport);
 $('#axle-load-phase').onchange=(event:Event)=>{
  const phase=(event.target as HTMLSelectElement).value as 'level'|'route';
  $('#axle-load-phase-status').textContent=h.states[phase]==='支承范围外'?'支承范围外 · 无有效静载':'';
  $('#axle-load-data').innerHTML=axleLoadTable(h.axle_loads,phase);
 };
 $('#export-axle-loads').onclick=()=>exportFile($('#export-axle-loads'));
 document.querySelectorAll<HTMLButtonElement>('#result [data-export="settled_csv"]').forEach(button=>{
  button.onclick=()=>exportFile(button,button.dataset.circuit);
 });
 document.querySelectorAll<HTMLButtonElement>('#result [data-fault-drawing]').forEach(button=>button.onclick=()=>{
  openResultPanel('drawings',{kind:button.dataset.faultDrawing as DrawingKind,circuit:button.dataset.circuit});
 });
}
type AxleLoadPhase = 'level'|'route';
type SuspensionLoad = {force_kN:number|null;state:string};
type AxleLoads = {
 columns_m:number[];
 rows:({axle:number;x_m:number;cells:({group:string|null}&Record<AxleLoadPhase,SuspensionLoad>)[]}
       &Record<AxleLoadPhase,{force_kN:number|null}>)[];
 total_kN:Record<AxleLoadPhase,number|null>;
};
function axleLoadPanel(hydraulic:any):string{
 const status=hydraulic.states.route==='支承范围外'?'支承范围外 · 无有效静载':'';
 return `<details class="axle-load-panel" data-export-scope>
  <summary>逐轴与逐悬架静载 <span>车货合计</span></summary>
  <div class="axle-load-tools"><label>工况 <select id="axle-load-phase"><option value="route">给定坡面</option><option value="level">水平面</option></select></label>
   <span id="axle-load-phase-status" role="status">${status}</span>
   <button type="button" class="button secondary" id="export-axle-loads" data-export="axle_csv">导出载荷明细</button></div>
  <div class="axle-load-scroll" id="axle-load-data" role="region" aria-label="轴线与悬架载荷表" tabindex="0">${axleLoadTable(hydraulic.axle_loads,'route')}</div>
  <p class="axle-load-note">坐标以车组中点为零，向前、向右为正。载荷单位 kN。</p>
  <p class="axle-load-note" role="status" data-export-status></p></details>`;
}
function axleLoadTable(data:AxleLoads,phase:AxleLoadPhase):string{
 const format=(value:number|null)=>value===null?'—':value.toFixed(2);
 return `<table><thead><tr><th scope="col">轴线</th><th scope="col">纵向 / m</th>
  ${data.columns_m.map((y,i)=>`<th scope="col">第 ${i+1} 纵列<small>${y.toFixed(3)} m</small></th>`).join('')}
  <th scope="col">轴线合计</th></tr></thead><tbody>${data.rows.map(row=>`<tr>
   <th scope="row">第 ${row.axle} 轴线</th><td>${row.x_m.toFixed(3)}</td>
   ${row.cells.map(cell=>{
    const load=cell[phase], risk=load.state==='超过额定载荷';
    const label=cell.group===null?'停用':load.state==='卸载'?`${cell.group} · 卸载`:`${cell.group} 回路`;
    return `<td class="${risk?'axle-load-over':cell.group===null?'axle-load-off':''}"><span>${format(load.force_kN)}</span><small>${label}${risk?' · 超载':''}</small></td>`;
   }).join('')}<td class="axle-load-total">${format(row[phase].force_kN)}</td></tr>`).join('')}</tbody>
  <tfoot><tr><th colspan="${data.columns_m.length+2}" scope="row">全车合计</th><td>${format(data.total_kN[phase])}</td></tr></tfoot></table>`;
}
function fourCircuitInputs(circuits: any[]): string {
 return `<div class="support-table"><table><caption>多回路支承参数</caption><thead><tr><th scope="col">回路</th><th scope="col">整组刚度 / kN/mm</th><th scope="col">支承高度差 / mm</th></tr></thead><tbody>
 ${circuits.map(c=>`<tr><th scope="row">${esc(c.group)}</th><td>${c.stiffness_kN_mm.toFixed(3)}</td><td>${c.rest_offset_mm.toFixed(2)}</td></tr>`).join('')}</tbody></table></div>`;
}
function fourCircuitFailure(cases: any[],groups: string[]): string {
 return `<div class="support-table" id="fault-results"><table><caption>单回路失压后的剩余回路 · 单悬架载荷 / kN</caption><thead><tr><th scope="col">失压回路</th>${groups.map(group=>`<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">判定</th><th scope="col">图纸</th></tr></thead>
 <tbody>${cases.map(c=>`<tr><th scope="row">${esc(c.group)}</th>${groups.map(group=>`<td>${c.per_suspension_kN[group]?.toFixed(2)??'—'}</td>`).join('')}<td>${esc(c.state)}</td><td>${groups.length===4?faultDrawingButton('failure',c.group,'看筛查图'):'—'}</td></tr>`).join('')}</tbody></table></div>`;
}
function faultDrawingButton(kind: DrawingKind, circuit: string, label: string): string {
 return `<button type="button" class="text-button fault-drawing-link" data-fault-drawing="${kind}" data-circuit="${esc(circuit)}" aria-label="${esc(circuit)} 回路 · ${esc(label)}">${esc(label)}</button>`;
}
function roadLoadSummary(road: any,groups: string[],detailed=false): string {
 const demand=Math.max(...road.cases.map((c:any)=>c.adhesion_required));
 const issue=road.cases.filter((c:any)=>c.support_state!=='悬架反力满足'||c.adhesion_state==='整体附着不足').length;
 const rows=road.cases.map((c:any)=>{
  const supportClass=c.support_state==='悬架反力满足'?'':'attn';
  const adhesionClass=c.adhesion_state==='整体附着不足'?'attn':'';
  return `<tr><th scope="row">${esc(c.name)}</th>${groups.map(group=>`<td>${c.support_state==='支承范围外'?'—':c.per_suspension_kN[group].toFixed(2)}</td>`).join('')}
    <td class="${supportClass}">${esc(c.support_state)}</td><td>${c.adhesion_required.toFixed(3)}</td><td class="${adhesionClass}">${esc(c.adhesion_state)}</td></tr>`;
 }).join('');
 const thresholds=road.wind_thresholds.map((item:any)=>`<div class="metric"><span>${esc(item.direction)}侧风 · 首次边界</span>
   <strong>${item.wind_kN===null?'—':item.wind_kN.toFixed(2)+' kN'}</strong>${esc(item.reason)}</div>`).join('');
 const caption=detailed?`<p class="route-case-conditions">法向荷载 ${road.normal_kN.toFixed(2)} kN · 制动 ${road.brake_mps2.toFixed(2)} m/s² · 侧风 ${road.wind_kN.toFixed(2)} kN${road.wind_kN>0?` · 作用高 ${road.wind_height_m.toFixed(2)} m`:''}</p>`:
  `<div class="road-result-head"><div><h3>当前坡面力学校核</h3><p>制动惯性力 ${Math.abs(road.brake_kN).toFixed(2)} kN${road.brake_kN>0?' 向前':road.brake_kN<0?' 向后':''} · 侧风 ${road.wind_kN.toFixed(2)} kN · ${esc(road.wind_mode)}</p></div>
   <span class="status ${issue?'error':'done'}">${issue?`${issue} 项工况需复核`:road.adhesion===null?'附着待核':'所列工况通过静力筛查'}</span></div>`;
 return `<section class="road-result ${detailed?'route-case-detail':''}" aria-label="坡面力学校核">${caption}
  <div class="support-table"><table><caption>各工况单悬架载荷 / kN</caption><thead><tr><th scope="col">工况</th>${groups.map(group=>`<th scope="col">${esc(group)} 回路</th>`).join('')}<th scope="col">支承判定</th><th scope="col">附着需求</th><th scope="col">整体附着</th></tr></thead><tbody>${rows}</tbody></table></div>
  <div class="metrics"><div class="metric">最大附着需求<strong>${demand.toFixed(3)}</strong>${road.adhesion===null?'未填写道路附着系数':'给定附着系数 '+road.adhesion.toFixed(3)}</div>${thresholds}</div>
  ${thresholds?'<p>侧风边界按给定制动工况计算，未计安全系数。</p>':''}</section>`;
}
function routeSectionsSummary(route:any, groups:string[]): string {
 const {geometry,load,adhesion,alert_count,unchecked_count}=route.summary;
 const ratio=(value:number)=>`${(100*value).toFixed(1)}%`;
 const context=(m:any)=>m?`${m.section} · ${m.case}${m.group?` · ${m.group} 回路`:''}`:'';
 const figureFor=(name:string)=>route.sections.findIndex((section:any)=>section.name===name)+1;
 const controls=[
  ['最小边线余量',`${(geometry.margin_m*1000).toFixed(1)} mm`,context(geometry),geometry.margin_m<=0,figureFor(geometry.section)],
  ['最高单悬架利用率',load?ratio(load.ratio):'—',load?`${load.load_kN.toFixed(2)} kN${load.limit_kN!==undefined?` / 额定 ${load.limit_kN} kN`:''} · ${context(load)}`:'未取得有效支承载荷',load?.ratio>1,figureFor(load?.section)],
  ['最高附着利用率',adhesion?ratio(adhesion.ratio):'未校核',adhesion?context(adhesion):'各路段均未填附着系数',adhesion?.ratio>1,figureFor(adhesion?.section)],
 ];
 const active=route.sections.find((s:any)=>s.summary.alerts.length)??route.sections[0];
 const details=route.sections.map((section:any,index:number)=>{
  const findings=[...section.summary.alerts];
  if(section.adhesion===null)findings.push('附着待核');
  const load=section.summary.load;
  return `<details class="route-review-item" ${section===active?'open':''}>
  <summary><span><strong>${esc(section.name)}</strong><small>纵坡 ${section.longitudinal_pct.toFixed(2)}% · 横坡 ${section.cross_pct.toFixed(2)}%</small></span>
    <span class="route-detail-load">${load?`${load.load_kN.toFixed(2)} kN · ${ratio(load.ratio)}`:'—'}</span>
    <span class="route-detail-state ${section.summary.alerts.length?'route-alert':''}">${esc(findings.join('、')||'静力筛查满足')}</span></summary>
  <div class="route-figure-action">${routeDrawingButton(index+1,section.name)}</div>${roadLoadSummary(section,groups,true)}</details>`;
 });
 return `<section class="route-overview" data-export-scope><div class="route-overview-head"><div><h3>多路段工况对比</h3><p>共 ${route.sections.length} 个路段，${alert_count} 个需复核，${unchecked_count} 个附着待核。</p></div>
 <button type="button" class="button secondary" data-export="route_csv">导出 CSV</button></div>
 <div class="route-metrics">${controls.map(([label,value,detail,risk,section])=>`<div class="metric ${risk?'route-alert':''}">${label}<strong>${value}</strong><span>${esc(detail)}</span>${section?routeDrawingButton(Number(section),route.sections[Number(section)-1].name):''}</div>`).join('')}</div>
 <div class="route-list">${details.join('')}</div><p class="route-export-status" role="status" data-export-status></p></section>`;
}
function routeDrawingButton(index:number,name:string):string{
 return `<button type="button" class="text-button route-figure-link" data-route-drawing="${index}" aria-label="查看 ${esc(name)} 的力学工况图">查看工况图</button>`;
}
function collapseSummary(hydraulic:any): string {
 const scenarios=hydraulic.collapse as any[];
 if(!scenarios.length)return '';
 const cards=scenarios.map(s=>{
  const points=s.contacts.map((point:any)=>`第 ${point.axle} 轴线 · 第 ${point.column} 纵列`).join('、');
  const partial=s.unknown_stops?.length>0;
  const rotating=s.pivot?.length===2&&s.stage;
  const values: [string,string][]=[];
  if(s.stage)values.push(['阶段',s.stage]);
  if(points)values.push([partial?'按已知限位求得的首触点':'首触限位',points]);
  if(s.angle_deg!==undefined)values.push([partial?'按已知限位的接触转角':s.stage?'绕轴附加转角':'首次接触转角',s.angle_deg.toFixed(3)+'°']);
  if(s.margin_m!==undefined)values.push(['最小边线余量',(s.margin_m*1000).toFixed(1)+' mm']);
  if(s.stop_kN!==undefined)values.push([rotating?'按首触支承估算的限位静反力':'限位静反力',s.stop_kN.toFixed(2)+' kN']);
  if(s.stop_kN!==undefined&&hydraulic.stop_property_overrides){
   const rating=s.contacts[0]?.limit_kN??hydraulic.stop_limit_kN;
   values.push(['该处限位允许载荷',rating==null?'待核':`${rating} kN`]);
  }
  if(s.release_fraction!==undefined)values.push([rotating?'开始绕轴时已释放的反力比例':'已释放的初始反力比例',(s.release_fraction*100).toFixed(1)+'%']);
  if(s.failed_remaining_kN!==undefined)values.push([partial?'按已知限位求得的失压回路总反力':'首触时失压回路剩余总反力',s.failed_remaining_kN.toFixed(2)+' kN']);
  if(s.remaining_state)values.push(['转移完成后',s.remaining_state]);
  if(s.unknown_stops?.length)values.push(['待确认位置',s.unknown_stops.map((p:any)=>`${p.axle} 轴 / ${p.column} 列`).join('、')]);
  if(s.per_suspension_kN)values.push(['剩余回路单悬架',Object.entries<number>(s.per_suspension_kN).map(([group,v])=>`${group} · ${v.toFixed(2)} kN`).join(' / ')]);
  if(s.transfer_per_suspension_kN)values.push(['首触时单悬架',Object.entries<number>(s.transfer_per_suspension_kN).map(([group,v])=>`${group} · ${v.toFixed(2)} kN`).join(' / ')]);
  const height=s.height_range_m;
  if(height){
   const low=height.min_m.toFixed(3), high=height.max_m===null?'以上':`至 ${height.max_m.toFixed(3)} m`;
   values.push(['重心高度几何区间',`${low}${height.max_m===null?' m ': ' '}${high}`]);
  }
  return `<article class="collapse-card ${s.state==='静力条件满足'?'':'needs-review'}"><div class="collapse-card-head"><h4>${esc(s.group)} 回路失压</h4>${faultDrawingButton('collapse',s.group,'看首触图')}</div><strong>${esc(s.state)}</strong>
    <dl>${values.map(([label,value])=>`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl></article>`;
 });
 const settledCases=scenarios.flatMap(s=>{
  if(s.settled)return [s];
  if(s.state!=='载荷转移完成，未触限位')return [];
  const screen=hydraulic.failure_cases.find(item=>item.group===s.group);
  if(!screen||!Object.keys(screen.per_suspension_kN).length)return [];
  return [{...s,settled:{state:'未触限位 · '+screen.state,per_suspension_kN:screen.per_suspension_kN,
   contacts:[],overloaded_stops:[],reengaged_circuits:[],
   overloaded_circuits:Object.entries<number>(screen.per_suspension_kN)
    .filter(([group,load])=>load>circuitRating(hydraulic,group)+1e-9*hydraulic.normal_kN).map(([group])=>group)}}];
 });
 const expanded=settledCases.find(s=>s.settled.overloaded_circuits?.length||s.settled.overloaded_stops?.length)??settledCases[0];
 const counts=Object.fromEntries(hydraulic.circuits.map(c=>[c.group,c.count]));
 const settled=settledCases.map(s=>settledSummary(s.group,s.settled,s===expanded,counts,hydraulic.normal_kN,Boolean(hydraulic.stop_property_overrides)));
 return `<section class="collapse-summary" id="first-contact-cases"><h3>失压后首次机械接触</h3><p>逐个回路筛查。边线余量为负时，重心投影超出接触后的支承范围。</p><div class="collapse-cards ${cards.length===4?'four-collapse-cards':''}">${cards.join('')}</div></section>${settled.length?`<section class="collapse-summary" id="settled-cases" data-export-scope>
  <div class="settled-heading"><div><h3>完全失压后的静态承载</h3><p>展开回路，查看每组悬架的合力及各处限位反力。</p></div>
  <button class="button secondary" type="button" data-export="settled_csv">导出静载明细</button></div>
  ${settled.join('')}<p class="settled-export-status" role="status" data-export-status></p>
 </section>`:''}`;
}
function settledSummary(group: string, s: any, expanded: boolean,counts:Record<string,number>,normal:number,individual:boolean): string {
 const format=(load:number)=>load.toFixed(2)+' kN';
 const residual=(value:number,unit:string)=>value<.001?`小于 0.001 ${unit}`:`${value.toFixed(3)} ${unit}`;
 const stand=s.per_suspension_kN;
 const circuits=stand?Object.entries<number>(stand).map(([key,load])=>{
  const state=s.overloaded_circuits.includes(key)?'超载':s.reengaged_circuits.includes(key)?'恢复承压':load<=1e-8?'卸载':'';
  return {name:`${key} 回路`,count:String(counts[key]),unitLoad:load.toFixed(2),force:load*counts[key],compression:'—',state,stiffness:'—',capacity:'—'};
 }):[];
 const limits=stand?s.contacts.map((p:any)=>{
  const state=s.overloaded_stops.some((stop:any)=>stop.axle===p.axle&&stop.column===p.column)?'超载':individual&&p.limit_kN==null?'载荷待核':'';
  return {name:`限位 · ${p.axle} 轴 / ${p.column} 列`,count:'—',unitLoad:'—',force:p.force_kN,compression:p.compression_mm.toFixed(2),state,
   stiffness:p.stiffness_kN_mm??'—',capacity:p.limit_kN??'—'};
 }):[];
 const rows=[...circuits,...limits];
 const table=rows.length?`<div class="settled-table-scroll" role="region" aria-label="失压后支承法向力明细" tabindex="0">
  <table class="settled-table"><thead><tr><th scope="col">支承位置</th><th scope="col">悬架数</th><th scope="col">单悬架 / kN</th><th scope="col">合力 / kN</th><th scope="col">限位压缩 / mm</th>${individual?'<th scope="col">限位刚度 / kN/mm</th><th scope="col">限位允许载荷 / kN</th>':''}</tr></thead><tbody>
  ${rows.map(row=>`<tr><th scope="row">${esc(row.name)}${row.state?` <span class="${row.state==='超载'?'settled-overload':'settled-reengaged'}">${row.state}</span>`:''}</th>
    <td>${row.count}</td><td>${row.unitLoad}</td><td>${row.force.toFixed(2)}</td><td>${row.compression}</td>${individual?`<td>${row.stiffness}</td><td>${row.capacity}</td>`:''}</tr>`).join('')}</tbody></table></div>`:'';
 const reference=s.reference==='first_contact'?'首触后附加转角':'相对运输姿态转角';
 const attention=!stand||s.overloaded_circuits.length||s.overloaded_stops.length||s.state.includes('待核');
 const total=rows.reduce((sum,row)=>sum+row.force,0);
 const contact=typeof s.tilt_deg==='number';
 return `<details class="settled-reactions" data-export-scope ${expanded?'open':''}><summary><span>${esc(group)} 回路完全失压</span><strong class="${attention?'settled-overload':''}">${esc(s.state.replace(/^完全失压后/,''))}</strong></summary>
  ${table}${stand?`<p class="settled-balance">法向力合计 <b>${format(total)}</b> · 目标 ${format(normal)}${contact?` · 求解力矩残差 ${residual(s.moment_residual_kNm,'kN·m')}`:''}</p>`:''}
  ${contact?`<p>限位合计 ${format(s.total_stops_kN)} · 最小边线余量 ${(s.margin_m*1000).toFixed(1)} mm · ${reference} ${s.tilt_deg.toFixed(3)}°</p>`:''}
  <div class="settled-actions">${stand?faultDrawingButton(contact?'settled':'failure',group,contact?'看静载图':'看剩余三点图'):''}
   <button class="text-button" type="button" data-export="settled_csv" data-circuit="${esc(group)}">导出本回路明细</button></div>
  <p class="settled-export-status" role="status" data-export-status></p>
 </details>`;
}
function beamOverview(beam: any): string {
 if(!beam)return '';
 const checks=Object.values(beam.checks);
 const exceeded=checks.filter(value=>value===false).length;
 const missing=checks.filter(value=>value===null).length;
 const finding=exceeded?`${exceeded} 项超过输入限值`:checks.every(value=>value===true)?'各项均满足输入限值':'已计算纵梁内力和变形';
 return `<section class="beam-overview ${exceeded?'warn':''}"><div><strong>挂车受力与变形</strong><p>${finding}${missing?` · ${missing} 项未填写限值`:''}</p></div>
  <button class="button secondary" type="button" data-open-engineering>查看车架分析</button></section>`;
}
$('#result').addEventListener('click',(event:MouseEvent)=>{
 const target=event.target as HTMLElement;
 if(target.closest('[data-open-engineering]'))openResultPanel('engineering');
 const route=target.closest<HTMLButtonElement>('[data-route-drawing]');
 if(route)openResultPanel('drawings',{kind:'route_forces',section:Number(route.dataset.routeDrawing)});
});
function beamSummary(b: any): string {
 const check = (v: any) => v===null?'<span class="check na">未校核</span>':v?'<span class="check ok">✓ 满足</span>':'<span class="check bad">✗ 不满足</span>';
 const extremes=b.extremes;
 const governingShear=extremes.shear.filter(entry=>Math.abs(Math.abs(entry.value)-b.shear_kN)<1e-8);
 const positions=(entries:BeamExtreme[],includeZero=false)=>{
  const visible=entries.filter(entry=>includeZero||Math.abs(entry.value)>1e-8);
  const text=visible.flatMap(beamRegions).map(([lo,hi])=>lo===hi?lo.toFixed(3):`${lo.toFixed(3)}–${hi.toFixed(3)}`).join('、');
  return text?`<small class="beam-location">距前端 ${text} m</small>`:'';
 };
 const sectionLink=(entry?:BeamExtreme)=>entry?
  `<button type="button" class="text-button beam-location-link" data-show-beam-station="${entry.x_m}">定位截面</button>`:'';
 const metric=(label:string,value:number,unit:string,status:boolean|null,entries:BeamExtreme[])=>
  `<div class="metric">${label}<strong>${value.toFixed(2)} ${unit}</strong>${check(status)}${positions(entries)}
    ${Math.abs(value)>1e-8?sectionLink(entries[0]):''}</div>`;
 const profile=extremes.loaded_profile?.map((entry:BeamExtreme,index:number)=>`<div><strong>${index===0?'线形最高点':'线形最低点'}</strong>
    <span>${entry.value.toFixed(3)} mm</span>${positions([entry],true)}${sectionLink(entry)}</div>`).join('');
 const profileSummary=profile?`<div class="beam-profile-summary">${profile}<p>线形包含预拱。变形限值按弹性位移比较。</p></div>`:'';
 const sections=b.rigidity_sections?.length?`<details class="details beam-rigidity"><summary>查看分段抗弯刚度</summary><div class="support-table"><table>
  <thead><tr><th scope="col">距前端起点 / m</th><th scope="col">距前端终点 / m</th><th scope="col">合计抗弯刚度 / kN·m²</th></tr></thead>
  <tbody>${b.rigidity_sections.map(s=>`<tr><td>${s.start_m.toFixed(3)}</td><td>${s.end_m.toFixed(3)}</td><td>${s.ei_kNm2.toFixed(2)}</td></tr>`).join('')}</tbody></table></div></details>`:'';
 return `<div class="beam-analysis-summary"><p>计算货物静载作用下的纵梁合计内力。位移以车架两端连线为基准。</p><div class="metrics">
  ${metric('最大正弯矩',b.positive_moment_kNm,'kN·m',b.checks.positive,extremes.moment.slice(0,1))}
  ${metric('最小负弯矩',b.negative_moment_kNm,'kN·m',b.checks.negative,extremes.moment.slice(1))}
  ${metric('最大绝对剪力',b.shear_kN,'kN',b.checks.shear,governingShear)}
  ${metric('最大弹性位移',b.deflection_mm,'mm',b.checks.deflection,extremes.deflection)}
  </div>${profileSummary}${supportTable(b.supports)}${sections}</div>`;
}
const engineeringKinds = [['loading','装载布置图'],['beam_forces','纵梁受力简图'],['moment','弯矩图'],['shear','切向力图'],['deflection','变形图']];
const engineeringDrawingNames: Record<string,string>=Object.fromEntries(engineeringKinds);
function drawingFileName(kind: string):string {
 return engineeringDrawingNames[kind]??drawingSpec(kind)?.desktop_stem;
}
function exportPath(kind: string, circuit='', section=0): string {
 const query=new URLSearchParams();
 if(circuit)query.set('circuit',circuit);
 if(section)query.set('section',String(section));
 return '/api/export/'+kind+(query.size?`?${query}`:'');
}
async function exportFile(button: HTMLButtonElement, circuit=''){
 if(!resultModel||!button.dataset.export)return;
 const kind=button.dataset.export, snapshot=structuredClone(resultModel), current=revision;
 const message: HTMLElement = button.closest('[data-export-scope]')?.querySelector('[data-export-status]')??$('#export-message');
 const isCad=kind.endsWith('_dxf');
 const namedFiles:Record<string,string>={report:'计算报告.docx',route_csv:'路段工况明细.csv',beam_csv:'纵梁截面明细.csv',settled_csv:'失压静载明细.csv',axle_csv:'逐轴与逐悬架静载.csv',review_zip:'复核资料.zip'};
 const filename=namedFiles[kind]??drawingFileName(kind.replace(/_dxf$/,''))+(isCad?'.dxf':'.png');
 button.disabled=true;
 message.textContent=kind==='review_zip'?'正在汇集报告与图纸…':'正在生成文件…';
 try{
  const response=await fetch(exportPath(kind,circuit),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
  if(!response.ok){const data=await response.json();throw Error(String(data.error||'导出失败').includes('导出需要安装')?'缺少出图组件，请参阅使用手册。':friendlyError(data.error||'导出失败'))}
  const blob=await response.blob();
  if(current!==revision)return;
  const status=await saveExport(blob,projectFileStem(snapshot)+(circuit?`-${circuit}回路`:'')+'-'+filename);
  if(current===revision)message.textContent=status;
 }catch(error){
  if(current===revision)message.textContent='导出失败：'+error.message;
 }finally{
  if(kind!=='review_zip'||current===revision)button.disabled=false;
 }
}

async function saveExport(blob:Blob,filename:string):Promise<string>{
 const api=desktopProjects();
 if(api?.save_export){
  const data=await new Promise<string>((resolve,reject)=>{
   const reader=new FileReader();
   reader.onload=()=>resolve(String(reader.result).split(',',2)[1]);
   reader.onerror=()=>reject(Error('无法读取生成的文件。'));
   reader.readAsDataURL(blob);
  });
  const saved=await api.save_export(filename,data);
  if(saved?.error)throw Error(saved.error);
  return saved?.name?`已保存 ${saved.name}`:'已取消保存。';
 }
 const url=URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=url;
 link.download=filename;
 link.click();
 setTimeout(()=>URL.revokeObjectURL(url),600000);
 return '已发起下载。';
}
async function savePreview(control:HTMLElement,url:string,filename:string){
 if(control.getAttribute('aria-disabled')==='true')return;
 const message=control.closest('[data-export-scope]')?.querySelector('[data-export-status]')!;
 const current=revision;
 control.setAttribute('aria-disabled','true');
 try{
  const response=await fetch(url);
  if(!response.ok)throw Error('请重新打开图纸预览。');
  const status=await saveExport(await response.blob(),filename);
  if(current===revision)message.textContent=status;
 }catch(error){
  if(current===revision)message.textContent='导出失败：'+error.message;
 }finally{
  control.removeAttribute('aria-disabled');
 }
}
function linkPreview(link:HTMLAnchorElement,url:string,filename:string){
 link.href=url;
 link.download=filename;
 link.onclick=event=>{
  if(!desktopProjects()?.save_export)return;
  event.preventDefault();
  void savePreview(link,url,filename);
 };
}
async function saveCalculationData(event:MouseEvent){
 if(!resultModel)return;
 const current=revision;
 const button=event.currentTarget as HTMLButtonElement;
 const message=$('#export-message');
 const {drawing_catalog: _drawingCatalog, ...data}=result;
 const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});
 button.disabled=true;
 try{
  const status=await saveExport(blob,projectFileStem(resultModel)+'-计算结果.json');
  if(current===revision)message.textContent=status;
 }catch(error){
  if(current===revision)message.textContent='导出失败：'+error.message;
 }finally{
  button.disabled=false;
 }
}

let engineeringUrls: string[] = [];
const engineeringPreview = document.querySelector<HTMLDialogElement>('#engineering-preview')!;
const previewImage = engineeringPreview.querySelector<HTMLImageElement>('img')!;
const engineeringDownload = document.querySelector<HTMLButtonElement>('#engineering-preview-dxf')!;
const engineeringPng = document.querySelector<HTMLAnchorElement>('#engineering-preview-png')!;
engineeringDownload.onclick=()=>exportFile(engineeringDownload);
$('#review-export').onclick=()=>exportFile($('#review-export'));
engineeringPreview.addEventListener('close',()=>{
 previewImage.removeAttribute('src');
 engineeringPng.removeAttribute('href');
});
function clearEngineering(){
 if(engineeringPreview.open)engineeringPreview.close();
 engineeringUrls.forEach(url=>URL.revokeObjectURL(url));
 engineeringUrls=[];
 $('#engineering-content').innerHTML='';
}
type BeamExtreme = {x_m:number; value:number; regions_m?:[number,number][]};
function beamRegions(entry:BeamExtreme):[number,number][]{
 return entry.regions_m??[[entry.x_m,entry.x_m]];
}
function beamSectionDetails(beam: {
 shear_steps:{x:number;left_kN:number;right_kN:number}[];
 curve:{x:number;moment:number;deflection:number;loaded_profile_mm:number}[];
 extremes:{deflection:BeamExtreme[];loaded_profile?:BeamExtreme[]};
}): string {
 const points=new Map(beam.curve.map(point=>[point.x,point]));
 const display=(value:number)=>(Math.abs(value)<.0005?0:value).toFixed(3);
 const controlPoints=new Set([...beam.extremes.deflection,...beam.extremes.loaded_profile??[]].flatMap(beamRegions).flat());
 const stations=[...new Set([...beam.shear_steps.map(step=>step.x),...controlPoints])].sort((a,b)=>a-b);
 let previous=0;
 const rows=stations.map(x=>{
  while(beam.shear_steps[previous+1]?.x<=x)previous++;
  const step=beam.shear_steps[previous], point=points.get(x)!;
  const before=step.x===x?step.left_kN:step.right_kN;
  const values=[point.moment,before,step.right_kN,point.deflection,point.loaded_profile_mm];
  const mark=controlPoints.has(x)?'<span class="beam-section-mark">变形控制点</span>':'';
  return `<tr data-beam-station="${x}" tabindex="-1"><th scope="row" title="${x} m">${display(x)}${mark}</th>${values.map(value=>`<td>${display(value)}</td>`).join('')}</tr>`;
 }).join('');
 return `<details class="beam-sections" data-export-scope>
  <summary>纵梁截面明细 <span>${stations.length} 处</span></summary>
  <div class="beam-section-tools"><p>含横梁、托架、刚度变化处和变形控制点。位移向上为正。</p>
    <button type="button" class="button secondary" data-export="beam_csv">导出 CSV</button></div>
  <div class="beam-section-scroll" tabindex="0" role="region" aria-label="纵梁截面数据"><table>
    <thead><tr><th scope="col">距前端横梁 / m</th><th scope="col">弯矩 / kN·m</th>
      <th scope="col">前侧切向力 / kN</th><th scope="col">后侧切向力 / kN</th>
      <th scope="col">弹性变形 / mm</th><th scope="col">加载后线形 / mm</th></tr></thead><tbody>${rows}</tbody></table>
  </div><p class="engineering-export-status" role="status" data-export-status></p>
 </details>`;
}
function renderEngineering(snapshot: Model, current: number, structural: any){
 clearEngineering();
 const content=document.querySelector<HTMLElement>('#engineering-content')!;
 if(!structural){content.innerHTML='<div class="engineering-empty"><strong>尚未计算车架受力</strong><p>返回参数页，在“挂车受力与变形”中启用计算，填写货物支点和车架刚度后重新计算。</p></div>';return}
 const cards=engineeringKinds.map(([kind,title])=>`<article class="engineering-item ${kind==='deflection'?'engineering-wide':''}" data-beam-chart="${kind}" data-export-scope>
 <div class="engineering-title"><strong>${title}</strong><div class="engineering-actions">
 <button class="text-button" type="button" aria-label="放大${title}" data-beam-preview disabled>放大</button>
 <a class="text-button" aria-label="导出${title} PNG" data-beam-export hidden>PNG</a>
 <button class="text-button" type="button" aria-label="导出${title} DXF" data-export="${kind}_dxf" data-beam-dxf>DXF</button></div></div>
 <div class="engineering-picture"><img alt="${title}" hidden><span role="status" data-preview-status>正在生成…</span></div>
 <p class="engineering-export-status" role="status" data-export-status></p></article>`);
 content.innerHTML=`${beamSummary(structural)}${beamSectionDetails(structural)}<div class="engineering-grid">${cards.join('')}</div><p class="engineering-note">预览由 DXF 图纸渲染。图中荷载为货物静载，装载轮廓为示意。</p>`;
 const sectionsExport=content.querySelector<HTMLButtonElement>('[data-export="beam_csv"]')!;
 sectionsExport.onclick=()=>exportFile(sectionsExport);
 const table=content.querySelector<HTMLDetailsElement>('.beam-sections')!;
 content.querySelectorAll<HTMLButtonElement>('[data-show-beam-station]').forEach(button=>{
  button.onclick=()=>{
   const row=table.querySelector<HTMLTableRowElement>(`[data-beam-station="${button.dataset.showBeamStation}"]`);
   if(!row)return;
   table.open=true;
   row.focus({preventScroll:true});
   row.scrollIntoView({block:'nearest',inline:'nearest'});
  };
 });
 engineeringKinds.forEach(async ([kind,title])=>{
  const card=content.querySelector<HTMLElement>(`[data-beam-chart="${kind}"]`)!;
  const message=card.querySelector<HTMLElement>('[data-preview-status]')!;
  const cad=card.querySelector<HTMLButtonElement>('[data-beam-dxf]')!;
  cad.onclick=()=>exportFile(cad);
  try{
   const response=await fetch('/api/export/'+kind,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
   if(!response.ok){const data=await response.json();throw Error(data.error||'生成失败')}
   const blob=await response.blob();
   if(current!==revision)return;
   const url=URL.createObjectURL(blob);
   engineeringUrls.push(url);
   const image=card.querySelector<HTMLImageElement>('img')!;
   image.src=url;
   image.hidden=false;
   message.hidden=true;
   const exportLink=card.querySelector<HTMLAnchorElement>('[data-beam-export]')!;
   const filename=`${projectFileStem(snapshot)}-${title}.png`;
   linkPreview(exportLink,url,filename);
   exportLink.hidden=false;
   const preview=card.querySelector<HTMLButtonElement>('[data-beam-preview]')!;
   preview.onclick=()=>{
    $('#engineering-preview-title').textContent=title;
    previewImage.alt=title;
    previewImage.src=url;
    linkPreview(engineeringPng,url,filename);
    engineeringDownload.dataset.export=kind+'_dxf';
    engineeringPreview.querySelector<HTMLElement>('[data-export-status]')!.textContent='';
    engineeringPreview.showModal();
   };
   preview.disabled=false;
  }catch(e){if(current===revision)message.textContent='生成失败：'+friendlyError(e.message)}
 });
}
type DrawingKind = 'support' | 'geometry' | 'forces' | 'route_forces' | 'collapse' | 'failure' | 'settled';
type DrawingSelection = {circuit?:string; section?:number};
type DrawingSpec = {
  kind:string; label:string; caption:string; desktop_stem:string; cad:boolean;
  scope:'base'|'road'|'fault'|'beam';
};
function drawingSpec(kind: string): DrawingSpec|undefined {
  return (result?.drawing_catalog as DrawingSpec[]|undefined)?.find(entry=>entry.kind===kind);
}
let drawingKind: DrawingKind = 'support', drawingCircuit='', drawingSection=0;
let drawingUrls: Record<string,string> = {}, drawingToken=0;
const drawingCircuitSelect=document.querySelector<HTMLSelectElement>('#drawing-circuit')!;
const drawingRouteSelect=document.querySelector<HTMLSelectElement>('#drawing-route')!;
const displayedDrawings=new Map<string,Promise<Blob>>();
const drawingImage=document.querySelector<HTMLImageElement>('#drawing-image')!;
const drawingPng=document.querySelector<HTMLButtonElement>('#drawing-png')!;
const retryDrawing=document.querySelector<HTMLButtonElement>('#retry-drawing')!;
function drawingGroups(kind: DrawingKind): string[] {
 const hydraulic=result?.results.hydraulic;
 if(!hydraulic)return [];
 if(kind==='failure')return hydraulic.failure_cases.map((c:any)=>c.group);
 if(kind==='collapse'||kind==='settled')return hydraulic.collapse.map((c:any)=>c.group);
 return [];
}
function drawingKey(kind: DrawingKind, circuit: string, section: number): string {return `${kind}:${circuit}:${section}`}
function routeFigureName(index:number): string {return `路段${String(index).padStart(2,'0')}-力学工况图`}
let drawingScale=1, drawingX=0, drawingY=0, dragging=false, dragStartX=0, dragStartY=0;
function clearDrawings(){
  openedResultPanels.clear();
  clearComparison();
  clearEngineering();
  drawingToken++; Object.values(drawingUrls).forEach(url=>URL.revokeObjectURL(url)); drawingUrls={};
  displayedDrawings.clear();
  drawingCircuit='';
  drawingSection=0;
  drawingImage.removeAttribute('src');
  drawingPng.disabled=true;
  $('#drawing-card').hidden=true;
  $('#process-card').hidden=true;
  $('#process-content').replaceChildren();
  $('#drawing-export-status').textContent='';
}
function renderProcess(steps: any[]){
  const groups: Record<string, any[]> = {};
  for(const step of steps){const name=step.block || '其他'; (groups[name] ||= []).push(step)}
  $('#process-content').innerHTML=Object.entries(groups).map(([name,items],i)=>`<details class="process-group" ${i===0?'open':''}><summary>${esc(professionalText(name))} <span>（${items.length} 项）</span></summary><div class="process-list">${items.map(s=>`<div class="process-step"><strong>${esc(professionalText(plainTitle(s.title)))}</strong>${s.formula?`<div class="process-row"><span>计算公式</span><span>${esc(professionalText(s.formula))}</span></div>`:''}${s.substituted?`<div class="process-row"><span>数值代入</span><span>${esc(professionalText(s.substituted))}</span></div>`:''}${s.value!==null?`<div class="process-row value"><span>计算结果</span><span>${esc(s.value)} ${esc(s.unit)}</span></div>`:''}${s.note?`<div class="process-row"><span>说明</span><span>${esc(professionalText(s.note))}</span></div>`:''}</div>`).join('')}</div></details>`).join('');
}
function resetView(){drawingScale=1;drawingX=0;drawingY=0;applyView()}
function applyView(){ $('#drawing-image').style.transform=`translate(${drawingX}px,${drawingY}px) scale(${drawingScale})` }
function setZoom(factor: number){drawingScale=Math.max(.5,Math.min(5,drawingScale*factor));applyView()}
async function requestDrawing(kind: DrawingKind, circuit: string, section:number, snapshot: Model):Promise<Blob>{
 const response=await fetch(exportPath(kind,circuit,section),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(snapshot)});
 if(!response.ok){
  const {error}=await response.json();
  throw Error(String(error||'生成失败').includes('导出需要安装')?'缺少绘图组件，请参阅使用手册。':friendlyError(error||'生成失败'));
 }
 return response.blob();
}
function displayDrawing(url:string){
 drawingImage.src=url;
 drawingPng.disabled=false;
 $('#drawing-message').textContent='';
}
async function showDrawing(kind: DrawingKind, snapshot: Model, token: number,
 selection:DrawingSelection={circuit:drawingCircuit, section:drawingSection}){
  const spec=drawingSpec(kind);
  if(!spec){
    $('#drawing-message').textContent='图纸目录未加载，请重新打开软件后计算。';
    return;
  }
  const groups=drawingGroups(kind);
  const h=result?.results.hydraulic;
  const routeSections=kind==='route_forces'?h?.route_sections?.sections??[]:[];
  drawingKind=kind;
  drawingCircuit=groups.includes(selection.circuit??'')?selection.circuit!:'';
  drawingSection=routeSections[(selection.section??0)-1]?selection.section!:0;
  const selectedCircuit=drawingCircuit, selectedSection=drawingSection;
  const key=drawingKey(kind,selectedCircuit,selectedSection);
  drawingCircuitSelect.parentElement!.hidden=!groups.length;
  drawingCircuitSelect.replaceChildren(new Option('全部回路',''),...groups.map(group=>new Option(`${group} 回路`,group)));
  drawingCircuitSelect.value=selectedCircuit;
  drawingRouteSelect.parentElement!.hidden=!routeSections.length;
  drawingRouteSelect.replaceChildren(new Option('给定坡面','0'),
   ...routeSections.map((row:any,index:number)=>new Option(row.name,String(index+1))));
  drawingRouteSelect.value=String(selectedSection);
  resetView();
  document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(button=>{
    const active=button.dataset.drawing===kind;
    button.classList.toggle('active',active);
    button.setAttribute('aria-pressed',String(active));
  });
  $('#drawing-export').hidden=!spec.cad;
  $('#drawing-card').classList.toggle('cad-sheet',spec.cad);
  const route=routeSections[selectedSection-1];
  const detail=route?`第 ${selectedSection} 路段 · ${route.name}`:
    '给定坡面 · 力学工况';
  $('#drawing-description').textContent=kind==='forces'?'水平回路静载 · 单悬架法向荷载':kind==='route_forces'?detail:
    spec.cad?'预览由 DXF 图纸渲染，可导出 DXF 或 PNG。':'可缩放查看并导出 PNG。';
  $('#drawing-caption').textContent=kind==='support'&&snapshot.trailer_outline_enabled===true
      ? '黑线按输入绘制挂车外廓。外侧尺寸线标注挂车总长与总宽。' : spec.caption;
  $('#drawing-title').textContent=spec.label;
  $('#drawing-export-status').textContent='';
  drawingImage.removeAttribute('src');
  drawingImage.alt=(selectedCircuit?`${selectedCircuit} 回路 · `:'')+$('#drawing-title').textContent;
  drawingPng.disabled=true;
  retryDrawing.hidden=true;
  if(drawingUrls[key]){displayDrawing(drawingUrls[key]);return}
  $('#drawing-message').textContent='正在生成图纸…';
  const pending=displayedDrawings.get(key)??requestDrawing(kind,selectedCircuit,selectedSection,snapshot);
  displayedDrawings.set(key,pending);
  try{
    const blob=await pending;
    if(token!==drawingToken)return;
    const url=drawingUrls[key]??=URL.createObjectURL(blob);
    if(drawingKey(drawingKind,drawingCircuit,drawingSection)===key)displayDrawing(url);
  }catch(error){
    if(token===drawingToken&&drawingKey(drawingKind,drawingCircuit,drawingSection)===key){
      $('#drawing-message').textContent='图纸生成失败：'+error.message;
      retryDrawing.hidden=false;
    }
  }finally{
    if(displayedDrawings.get(key)===pending)displayedDrawings.delete(key);
  }
}
function prepareDrawings(){
  const loss=result.results.hydraulic;
  $('[data-drawing="route_forces"]').hidden=!loss?.road_loads && !loss?.route_sections?.sections?.length;
  $('[data-drawing="collapse"]').hidden=!loss?.collapse.length;
  $('[data-drawing="failure"]').hidden=!loss?.failure_cases.length;
  $('[data-drawing="settled"]').hidden=!loss?.collapse.some((entry:any)=>entry.settled?.support_m);
  document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(button=>{
    const spec=drawingSpec(button.dataset.drawing!);
    if(spec)button.textContent=spec.label;
  });
}
document.querySelectorAll<HTMLButtonElement>('[data-drawing]').forEach(b=>b.onclick=()=>{if(resultModel)showDrawing(b.dataset.drawing as DrawingKind,resultModel,drawingToken)});
$('#zoom-in').onclick=()=>setZoom(1.25);$('#zoom-out').onclick=()=>setZoom(.8);$('#zoom-reset').onclick=resetView;
drawingCircuitSelect.onchange=()=>{if(resultModel)showDrawing(drawingKind,resultModel,drawingToken,{circuit:drawingCircuitSelect.value})};
drawingRouteSelect.onchange=()=>{if(resultModel)showDrawing('route_forces',resultModel,drawingToken,{section:Number(drawingRouteSelect.value)})};
retryDrawing.onclick=()=>{if(resultModel)void showDrawing(drawingKind,resultModel,drawingToken)};
drawingPng.onclick=()=>{
 const url=drawingUrls[drawingKey(drawingKind,drawingCircuit,drawingSection)];
 if(!resultModel||!url)return;
 const circuit=drawingCircuit?`-${drawingCircuit}回路`:'';
 const title=drawingSection?routeFigureName(drawingSection):drawingFileName(drawingKind);
 void savePreview(drawingPng,url,`${projectFileStem(resultModel)}${circuit}-${title}.png`);
};
$('#drawing-export').onclick=()=>{
  const button=$('#drawing-export');
  if(!drawingSpec(drawingKind)?.cad)return;
  button.dataset.export=drawingKind+'_dxf';
  exportFile(button,drawingCircuit);
};
const viewport=$('#drawing-viewport');
viewport.addEventListener('wheel',(e: WheelEvent)=>{if(!$('#drawing-image').getAttribute('src'))return;e.preventDefault();setZoom(e.deltaY<0?1.12:1/1.12)},{passive:false});
viewport.addEventListener('pointerdown',(e: PointerEvent)=>{if(e.button!==0||!$('#drawing-image').getAttribute('src'))return;dragging=true;dragStartX=e.clientX-drawingX;dragStartY=e.clientY-drawingY;viewport.setPointerCapture(e.pointerId);viewport.classList.add('dragging')});
viewport.addEventListener('pointermove',(e: PointerEvent)=>{if(dragging){drawingX=e.clientX-dragStartX;drawingY=e.clientY-dragStartY;applyView()}});
function endDrag(){dragging=false;viewport.classList.remove('dragging')}
viewport.addEventListener('pointerup',endDrag);viewport.addEventListener('pointercancel',endDrag);

$('#back-input').onclick=()=>{$('#results-page').hidden=true;$('#input-page').hidden=false;document.body.classList.remove('results-mode');window.scrollTo(0,0)};
$('#calculate').onclick=run;
const practiceDialog=document.querySelector<HTMLDialogElement>('#practice-dialog')!;
let practiceIndex=0, practiceError='';
function trainingModel(input:Model|null): boolean{
 return typeof input?.training_case==='string'&&!!input.training_case.trim();
}
function currentPractice(input:Model|null): PracticeExample|undefined{
 return examples.find(example=>example.name===input?.training_case);
}
function exampleTitle(example:PracticeExample):string{
 return example.lesson?.title||exampleProjectName(String(example.model.case_name||example.name));
}
function formatLessonValue(value:unknown,check:LessonCheck):string{
 if(typeof value==='boolean')return value?'满足':'未满足';
 if(typeof value==='string')return value;
 if(typeof value!=='number'||!Number.isFinite(value))return '未计算';
 const digits=check.digits??0;
 const number=value.toLocaleString('zh-CN',{minimumFractionDigits:digits,maximumFractionDigits:digits});
 return check.unit?number+' '+check.unit:number;
}
function lessonValues(lesson:Lesson, calculated?:Model):string{
 const rows=lesson.checks.map(check=>{
  const expected=formatLessonValue(check.value,check);
  let value:any=calculated;
  if(calculated)for(const key of check.path)value=value?.[key];
  if(typeof value==='number')value*=check.factor??1;
  const actual=formatLessonValue(value,check);
  return `<tr><th scope="row">${esc(check.label)}</th><td>${esc(expected)}</td>${
    calculated?`<td class="${actual===expected?'':'practice-difference'}">${esc(actual)}</td>`:''}</tr>`;
 }).join('');
 return `<table class="practice-values"><thead><tr><th scope="col">指标</th><th scope="col">原案例</th>${
  calculated?'<th scope="col">本次计算</th>':''}</tr></thead><tbody>${rows}</tbody></table>`;
}
function renderPracticeNotice(){
 const active=trainingModel(model), example=currentPractice(model);
 $('#practice-notice').hidden=!active;
 $('#practice-notice-title').textContent=example?exampleTitle(example):String(model.case_name||'练习模型');
 $('#practice-input-help').hidden=!example;
}
function renderPracticeResult(calculated:Model){
 const active=trainingModel(resultModel), lesson=currentPractice(resultModel)?.lesson;
 $('#practice-result').open=false;
 $('#practice-result').hidden=!active;
 $('#practice-result-help').hidden=!lesson;
 $('#practice-result-note').textContent=lesson?.title||'本次计算基于练习模型。';
 $('#practice-result-values').innerHTML=lesson?lessonValues(lesson,calculated):'';
}
function renderPracticeDetail(){
 const item=examples[practiceIndex], lesson=item?.lesson;
 $('#practice-load').disabled=!item;
 $('#practice-list').querySelectorAll('button[data-practice]').forEach(button=>{
  button.setAttribute('aria-pressed',String(Number(button.dataset.practice)===practiceIndex));
 });
 const detail=$('#practice-detail');
 if(!item){
  detail.textContent=practiceError||'正在读取练习案例…';
 }else if(!lesson){
  detail.innerHTML=`<h3>${esc(exampleTitle(item))}</h3><p>载入后可按填写步骤查看参数、计算和出图。</p>`;
 }else{
  const preview=lesson.preview;
  const summary=preview?`<section class="practice-preview" data-state="${esc(preview.state)}">
    <strong>预期综合判定 · ${esc(preview.state)}</strong><b>${esc(preview.topic)}</b>
    <p>${esc(professionalText(preview.reason))}</p></section>`:'';
  detail.innerHTML=`<h3>${esc(lesson.title)}</h3>${summary}<p>${esc(professionalText(lesson.intro))}</p>
    <h4>操作步骤</h4><ol>${lesson.steps.map(step=>`<li>${esc(professionalText(step))}</li>`).join('')}</ol>
    <h4>结果对照</h4>${lessonValues(lesson)}
    <p class="practice-basis">方法来源 · ${esc(professionalText(lesson.basis))}</p>`;
 }
 detail.scrollTop=0;
}
function renderPractice(){
 const groups=new Map<string, string[]>();
 const ordered=Array.from(examples.entries()).sort(([,a],[,b])=>
  Number(b.lesson?.preview?.state==='满足')-Number(a.lesson?.preview?.state==='满足'));
 for(const [index,item] of ordered){
  const category=item.lesson?.category||'其他练习';
  if(!groups.has(category))groups.set(category,[]);
  const state=item.lesson?.preview?.state;
  const badge=state?`<small data-state="${esc(state)}">${esc(state)}</small>`:'';
  groups.get(category)!.push(`<button type="button" data-practice="${index}" aria-pressed="false">${esc(exampleTitle(item))}${badge}</button>`);
 }
 $('#practice-list').innerHTML=[...groups].map(([category,items])=>`<h3>${esc(category)}</h3>${items.join('')}`).join('');
 renderPracticeDetail();
}
function openPractice(){
 if(projectBusy||practiceDialog.open)return;
 const selected=examples.findIndex(example=>example.name===model.training_case);
 if(selected>=0)practiceIndex=selected;
 renderPractice();
 practiceDialog.showModal();
 $('#practice-list [data-practice="'+practiceIndex+'"]')?.focus();
}
$('#open-practice').onclick=openPractice;
$('#practice-input-help').onclick=openPractice;
$('#practice-result-help').onclick=openPractice;
$('#practice-list').onclick=event=>{
 const button=(event.target as HTMLElement).closest<HTMLButtonElement>('[data-practice]');
 if(!button)return;
 practiceIndex=Number(button.dataset.practice);
 renderPracticeDetail();
};
$('#practice-load').onclick=()=>projectAction(async()=>{
 const item=examples[practiceIndex];
 if(!item||!practiceDialog.open)return;
 practiceDialog.close();
 if(!await confirmProjectChange('载入练习')){
  practiceDialog.showModal();
  $('#practice-load').focus();
  return;
 }
 await desktopProjects()?.clear_project();
 displayProject({...structuredClone(item.model),training_case:item.name},null);
 $('#field-case_name')?.focus();
});

const basisDocs = ((window as any).STABILITY_DOCS || []) as Array<{id:string,title:string,html:string}>;
let basisIndex = 0;
let lastModalFocus: HTMLElement|null=null;
function renderBasis(){
  const tabs=$('#basis-tabs'), body=$('#basis-body');
  if(!basisDocs.length){ tabs.innerHTML=''; body.innerHTML='<p>未找到内置文档，请运行 tools/build_docs.py 重新生成 frontend/docs.js。</p>'; return }
  if(basisIndex>=basisDocs.length) basisIndex=0;
  tabs.innerHTML=basisDocs.map((doc,i)=>`<button type="button" role="tab" aria-selected="${i===basisIndex}" data-doc="${i}" class="${i===basisIndex?'active':''}">${esc(doc.title)}</button>`).join('');
  body.innerHTML=basisDocs[basisIndex].html; body.scrollTop=0; $('#doc-search').value=''; $('#doc-search-status').textContent=''; const headings=Array.from(body.querySelectorAll('h2')) as HTMLElement[]; $('#doc-toc').innerHTML=headings.map((h,i)=>`<button type="button" data-doc-heading="${i}">${esc(h.textContent)}</button>`).join('');
}
function openBasis(){
  $('#modal-kicker').textContent = '使用帮助 · 文档';
  $('#modal-title').textContent = '使用手册与参考资料';
  $('#modal-sub').textContent = '按主题选择文档，可使用目录和搜索定位内容。';
  $('#basis-tabs').hidden=false; lastModalFocus=document.activeElement as HTMLElement;
  $('#modal-foot').textContent = '参考资料用于追溯方法与适用范围。实际计算请使用经确认的工程资料，并核查适用标准。';
  renderBasis();
  $('#basis-modal').hidden=false; ($('#basis-modal button[data-modal-close]') as HTMLElement).focus();
}
function closeBasis(){ if($('#basis-modal').hidden)return; $('#basis-modal').hidden=true; lastModalFocus?.focus() }
$('#open-manual').onclick=()=>{basisIndex=0;openBasis()};
const settingsMenu = $('#settings-menu');
function closeMenu(){ settingsMenu.hidden=true; $('#settings').setAttribute('aria-expanded','false') }
$('#settings').onclick=e=>{
  e.stopPropagation();
  const willOpen = settingsMenu.hidden;
  settingsMenu.hidden = !willOpen;
  $('#settings').setAttribute('aria-expanded', String(willOpen));
};
document.addEventListener('click',e=>{ if(!settingsMenu.hidden && !(e.target as HTMLElement).closest('.settings-wrap')) closeMenu() });
settingsMenu.addEventListener('click',e=>{
  const item=(e.target as HTMLElement).closest('[data-menu]') as HTMLElement|null;
  if(!item) return;
  closeMenu();
  if(item.dataset.menu==='review')openReviewVerify();
  else if(item.dataset.menu==='recovery')openProjectRecovery();
  else openBasis();
});
$('#basis-modal').addEventListener('click',e=>{
  const target=e.target as HTMLElement;
  const reference=target.closest<HTMLAnchorElement>('#basis-body a[href]');
  if(reference && (reference.protocol==='https:'||reference.protocol==='http:') && reference.origin!==location.origin){
    reference.target='_blank';reference.rel='noopener noreferrer';
  }
  if(target.closest('[data-modal-close]')){ closeBasis(); return }
  const tab=target.closest('[data-doc]') as HTMLElement|null;
  if(tab){ basisIndex=Number(tab.dataset.doc)||0; renderBasis(); return }
  const heading=target.closest('[data-doc-heading]') as HTMLElement|null;
  if(heading){const h=$('#basis-body').querySelectorAll('h2')[Number(heading.dataset.docHeading)];if(h)h.scrollIntoView({block:'start'});return}
});
$('#doc-search').oninput=()=>{
 const body=$('#basis-body'), query=String($('#doc-search').value).trim();
 body.innerHTML=basisDocs[basisIndex].html;
 if(!query){$('#doc-search-status').textContent='';return}
 const walker=document.createTreeWalker(body,NodeFilter.SHOW_TEXT); const nodes: Text[]=[]; while(walker.nextNode()){const node=walker.currentNode as Text;if(!node.parentElement?.closest('math'))nodes.push(node)}
 let count=0, first:HTMLElement|null=null;
 nodes.forEach(node=>{const text=node.data, lower=text.toLocaleLowerCase(), q=query.toLocaleLowerCase();let start=0,index=lower.indexOf(q);if(index<0)return;const fragment=document.createDocumentFragment();while(index>=0){fragment.appendChild(document.createTextNode(text.slice(start,index)));const mark=document.createElement('mark');mark.textContent=text.slice(index,index+q.length);fragment.appendChild(mark);if(!first)first=mark;count++;start=index+q.length;index=lower.indexOf(q,start)}fragment.appendChild(document.createTextNode(text.slice(start)));node.replaceWith(fragment)});
 $('#doc-search-status').textContent=count?'找到 '+count+' 处':'没有找到';if(first)(first as HTMLElement).scrollIntoView({block:'center'});
};
document.addEventListener('keydown',e=>{ if(e.key==='Escape'){ closeBasis(); closeMenu() } });

let checkTimer:number|undefined;
let checkRequest=0;
model=normalizeModel(blankModel());
render();
fetch('/api/examples').then(async response=>{
 const data=await response.json();
 if(!response.ok||!Array.isArray(data)||!data.length)throw Error(data.error||'未找到练习案例，请检查项目文件是否齐全。');
 examples=data;
 comparisonExample.append(...examples.map(example=>{
  const state=example.lesson?.preview?.state;
  return new Option((example.lesson?.title||example.name)+(state?' · 预期'+state:''),example.name);
 }));
 comparisonExample.hidden=false;
 renderPracticeNotice();
 if(practiceDialog.open)renderPractice();
 if(resultModel&&result?.results&&!$('#results-page').hidden)renderPracticeResult(result.results);
}).catch(error=>{
 practiceError=error instanceof TypeError?'无法读取练习案例。':String(error.message);
 if(practiceDialog.open)renderPractice();
});

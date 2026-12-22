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

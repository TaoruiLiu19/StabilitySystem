type Model = Record<string, any>;
type Field = [string, string, string, (string | string[])?, string?];
type Group = { title: string; desc: string; fields: Field[] };
type LessonCheck={label:string;path:(number|string)[];value:number|string|boolean;unit?:string;digits?:number;factor?:number};
type LessonPreview={state:'满足'|'不满足';topic:string;reason:string};
type Lesson={title:string;category:string;intro:string;preview?:LessonPreview;steps:string[];basis:string;checks:LessonCheck[]};
type PracticeExample={name:string;model:Model;lesson:Lesson|null};
type InputIssue = {page:number; key:string; label:string; message:string};
type PreviewPoint = [number,number];
type LayoutPreview = {
 station_x_m:number[];
 column_y_m:number[];
 footprint_m:PreviewPoint[];
 trailer_outline_mm:[number,number,number,number]|null;
 circuits:{group:string; x_m:number; y_m:number; count:number}[];
};
type RouteImportRow = {line:number;values:Model};
type RouteImportPreview = {rows:RouteImportRow[];max_model_bytes:number};
type SupportConversion = {
 length_m:number; cargo_x_m:number;
 supports:{source_row:number; source_offset:number; x_m:number; offset_mm:number}[];
 fields:{beam_front_m:number;beam_rear_m:number;beam_extra_supports:string};
};
type ProjectLocation = {name:string;path:string;binding?:string};
type ReviewVerification = {
 archive_name:string;project_name:string;exported_at_utc:string;file_count:number;model:Model|null;
 same_engine:boolean;replay:'match'|'different'|'unavailable';differences:string[];reason:string;
};
type RecoveryError={error:string};
type RecoveryItem={id:string;title?:string;source_name?:string;saved_at?:string;error?:string};
type RecoveryRecord={model:Model;page:number;source_name:string;saved_at:string};
type ProjectBridge = {
 preview_project?():Promise<(ProjectLocation & {model:Model;as_copy?:boolean;token:string})|null>;
 confirm_project?(token:string):Promise<void>;
 open_project():Promise<(ProjectLocation & {model:Model;as_copy?:boolean})|null>;
 choose_reference_model():Promise<ComparisonReference|{error:string}|null>;
 verify_review():Promise<ReviewVerification|{error:string}|null>;
 save_project(model:Model,saveAs:boolean,binding:string|null):Promise<ProjectLocation|null>;
 save_export(filename:string,encoded:string):Promise<{name?:string;error?:string}|null>;
 clear_project():Promise<void>;
 project_ui_ready(pending?:{model:Model;page:number;source_name:string},pageId?:string):Promise<RecoveryError|null>;
 write_recovery(model:Model,page:number,sourceName:string,pageId?:string):Promise<RecoveryError|null>;
 clear_recovery(pageId?:string):Promise<RecoveryError|null>;
 list_recovery():Promise<RecoveryItem[]|RecoveryError>;
 preview_recovery(id:string):Promise<(RecoveryRecord & {digest:string})|RecoveryError>;
 restore_recovery(id:string,digest?:string,defer?:boolean):Promise<RecoveryRecord|RecoveryError>;
 confirm_recovery?(id:string,digest:string,pageId?:string):Promise<RecoveryError|null>;
 discard_recovery(id:string,pageId?:string):Promise<RecoveryError|{cancelled:true}|null>;
};
type ResultPanel = 'overview' | 'drawings' | 'engineering' | 'compare' | 'process';
type AxleLoadPhase = 'level'|'route';
type SuspensionLoad = {force_kN:number|null;state:string};
type AxleLoads = {
 columns_m:number[];
 rows:({axle:number;x_m:number;cells:({group:string|null}&Record<AxleLoadPhase,SuspensionLoad>)[]}
       &Record<AxleLoadPhase,{force_kN:number|null}>)[];
 total_kN:Record<AxleLoadPhase,number|null>;
};
type BeamExtreme = {x_m:number; value:number; regions_m?:[number,number][]};
type DrawingKind = 'support' | 'geometry' | 'forces' | 'route_forces' | 'collapse' | 'failure' | 'settled';
type DrawingSelection = {circuit?:string; section?:number};
type DrawingSpec = {
  kind:string; label:string; caption:string; desktop_stem:string; cad:boolean;
  scope:'base'|'road'|'fault'|'beam';
};

type BeamSupport = {x_m:number; force_kN:number; gap_mm:number};
type BeamResult = {
 shear_steps:{x:number;left_kN:number;right_kN:number}[];
 curve:{x:number;moment:number;deflection:number;loaded_profile_mm:number}[];
 extremes:{moment:BeamExtreme[];shear:BeamExtreme[];deflection:BeamExtreme[];loaded_profile?:BeamExtreme[]};
 positive_moment_kNm:number;
 negative_moment_kNm:number;
 shear_kN:number;
 deflection_mm:number;
 checks:Record<'positive'|'negative'|'shear'|'deflection',boolean|null>;
 supports:BeamSupport[];
 rigidity_sections?:{start_m:number;end_m:number;ei_kNm2:number}[];
};
type CircuitRating = {limit_kN:number; circuit_limits_kN?:Record<string,number>};
type CircuitSpring = {group:string; stiffness_kN_mm:number; rest_offset_mm:number};
type FailureCase = {group:string; state:string; per_suspension_kN:Record<string,number>};
type CalculationStep = {
 sid:string; title:string; formula:string; substituted:string; value:number|null;
 unit:string; note:string; level:string; block:string;
};
type CalculationResponse = {
 results:Model & {structural?:BeamResult};
 warnings:string[];
 steps:CalculationStep[];
 drawing_catalog:DrawingSpec[];
};
interface Window { pywebview?: {api?: ProjectBridge} }

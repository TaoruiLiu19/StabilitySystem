// Model replacement is restricted to initialization, project changes and vehicle application.
// invalidate owns editVersion and cancels outstanding calculations. Navigation has its own token.
let model: Model = {}, examples: PracticeExample[] = [], page=0, result: CalculationResponse | null = null, revision=0, resultModel: Model | null = null, changed=false;
let editVersion=0;
let axleCountPending=false;
let navigationId=0;
let invalidKeys = new Set<string>();
let inputIssuesRequested=false;
let overviewMode = false;
let checkTimer:number|undefined;
let checkRequest=0;
function invalidate(edited=true) {
  revision++;
  editVersion++;
  clearDrawings();
  if(inputIssuesRequested) paintInputIssues(collectInputIssues());
  $('#input-error').hidden=true;
  changed=edited;
  result=null;
  resultModel=null;
  $('#status').textContent='参数已修改';
  $('#status').className='status';
  $('#result').innerHTML='<div class="empty-icon">↗</div><h3>参数已修改</h3><p>请重新计算，以查看与当前参数对应的结果。</p>';
  paintProjectState();
  if(edited) scheduleRecovery();
  updateStepStates();
  scheduleCheck();
}

function replaceModel(input: Model) {
  model = input;
  axleCountPending = false;
}

function acceptCalculation(snapshot: Model, response: CalculationResponse) {
  result = response;
  resultModel = snapshot;
}

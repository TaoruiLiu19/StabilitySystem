const editor = new WorkbenchSession();
const drawingCache = new DrawingCache(URL);
let examples: PracticeExample[] = [], page=0;
let invalidKeys = new Set<string>();
let inputIssuesRequested=false;
let overviewMode = false;
let checkTimer:number|undefined;
let checkRequest=0;

function applyEdit(next:Model){
  editor.edit(next);
  refreshModelView();
}
function refreshModelView() {
  clearDrawings();
  if(inputIssuesRequested)paintInputIssues(collectInputIssues());
  $('#input-error').hidden=true;
  $('#status').textContent='参数已修改';
  $('#status').className='status';
  $('#result').innerHTML='<div class="empty-icon">↗</div><h3>参数已修改</h3><p>请重新计算，以查看与当前参数对应的结果。</p>';
  paintProjectState();
  if(editor.changed)scheduleRecovery();
  updateStepStates();
  scheduleCheck();
}

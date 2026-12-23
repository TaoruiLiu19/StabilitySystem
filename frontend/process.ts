// 过程页直接读取本次求解快照，避免沿用当前编辑区的参数。
type CalculationBasis = {
  original_k1?:number|null; solver_version:string; layout:string; beta1_mode:string; eval_boundary:string;
  parameters:Record<string,number|boolean>; defaults:string[]; curves:Record<string,string>;
};
function calculationBasisHTML(basis?:CalculationBasis):string {
  if(!basis)return '';
  const values={...basis.parameters,beta1_mode:basis.beta1_mode,eval_boundary:basis.eval_boundary};
  const lines=[
    [basis.layout, '求解器 '+basis.solver_version, '横坡分级 '+basis.beta1_mode, '评价边界 '+basis.eval_boundary].join(' · '),
    ['k1','k2','kc'].map(key=>key+'='+values[key]).join('，')
  ];
  if(basis.original_k1!=null)lines.push('原模型 k1='+basis.original_k1+'，本次按 k1='+values['k1']+' 复算。');
  if(basis.defaults.length)lines.push('采用缺省值　'+basis.defaults.map(key=>key+'='+values[key]).join('，'));
  if(Object.keys(basis.curves).length)lines.push('实测曲线替代　'+Object.entries(basis.curves).map(([k,v])=>k+' → '+v).join('，'));
  return '<div class="process-step" data-calculation-basis><strong>计算版本与参数来源</strong>'+
    lines.map(line=>'<div>'+esc(professionalText(line))+'</div>').join('')+'</div>';
}
function renderProcess(steps: CalculationStep[],basis?: CalculationBasis){
  const groups: Record<string, CalculationStep[]> = {};
  for(const step of steps){const name=step.block || '其他'; (groups[name] ||= []).push(step)}
  $('#process-content').innerHTML=calculationBasisHTML(basis)+Object.entries(groups).map(([name,items],i)=>`<details class="process-group" ${i===0?'open':''}><summary>${esc(professionalText(name))} <span>（${items.length} 项）</span></summary><div class="process-list">${items.map(s=>`<div class="process-step"><strong>${esc(professionalText(plainTitle(s.title)))}</strong>${s.formula?`<div class="process-row"><span>计算公式</span><span>${esc(professionalText(s.formula))}</span></div>`:''}${s.substituted?`<div class="process-row"><span>数值代入</span><span>${esc(professionalText(s.substituted))}</span></div>`:''}${s.value!==null?`<div class="process-row value"><span>计算结果</span><span>${esc(s.value)} ${esc(s.unit)}</span></div>`:''}${s.note?`<div class="process-row"><span>说明</span><span>${esc(professionalText(s.note))}</span></div>`:''}</div>`).join('')}</div></details>`).join('');
}

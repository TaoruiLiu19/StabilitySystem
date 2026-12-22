$('#back-input').onclick=()=>{$('#results-page').hidden=true;$('#input-page').hidden=false;document.body.classList.remove('results-mode');window.scrollTo(0,0)};
$('#calculate').onclick=run;
replaceModel(normalizeModel(blankModel()));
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

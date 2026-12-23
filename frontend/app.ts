$('#back-input').onclick=()=>{$('#results-page').hidden=true;$('#input-page').hidden=false;document.body.classList.remove('results-mode');window.scrollTo(0,0)};
$('#calculate').onclick=run;
editor.replaceModel(normalizeModel(blankModel()));
render();
loadExamples();

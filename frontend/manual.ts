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

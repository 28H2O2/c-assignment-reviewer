"use strict";
const commentLibrary={open:false,items:null,question:null,drafts:new Map(),message:'',error:false,busy:false};
function commentLibraryPanel(){
 const lib=commentLibrary,q=lib.question,draft=lib.drafts.get(q)||{text:'',id:null};
 const items=(lib.items||[]).filter(x=>x.question===q);
 return '<section class="comment-library" id="comment-library" aria-label="常见错误评语库"'+(lib.open?'':' hidden')+'><div class="comment-library-editor"><label>题目<select id="comment-library-question">'+Object.keys(state.data.questions).map(id=>'<option value="'+esc(id)+'"'+(id===q?' selected':'')+'>第 '+esc(id)+' 题</option>').join('')+'</select></label><label class="comment-library-input">'+(draft.id?'编辑评语':'常用评语')+'<textarea id="comment-library-text" rows="2" maxlength="2000" placeholder="粘贴要保存的评语">'+esc(draft.text)+'</textarea></label><div class="comment-library-actions"><button class="button primary" id="comment-library-save"'+(lib.busy?' disabled':'')+'>'+(lib.busy?'保存中…':draft.id?'保存修改':'保存')+'</button>'+(draft.id?'<button class="button" id="comment-library-cancel">取消编辑</button>':'')+'</div></div><div class="comment-library-list">'+(lib.items===null?'<p>正在读取…</p>':items.length?items.map(item=>'<article class="comment-template"><p>'+esc(item.text)+'</p><div><button type="button" data-comment-use="'+esc(item.id)+'">填入</button><button type="button" data-comment-edit="'+esc(item.id)+'">编辑</button><button type="button" data-comment-delete="'+esc(item.id)+'">删除</button></div></article>').join(''):'<p class="muted">该题还没有保存评语。</p>')+'</div><p class="message'+(lib.error?' error':'')+'" id="comment-library-message" role="status">'+esc(lib.message)+'</p></section>';
}
function mountCommentLibrary(){
 const tabs=document.querySelector('#workspace > .tabs');if(!tabs)return;
 const lib=commentLibrary;lib.question=state.question;
 const toggle=document.createElement('button');toggle.type='button';toggle.id='comment-library-toggle';toggle.textContent='常见错误';toggle.setAttribute('aria-expanded',String(lib.open));toggle.setAttribute('aria-controls','comment-library');
 toggle.onclick=()=>{lib.open=!lib.open;toggle.setAttribute('aria-expanded',String(lib.open));$('#comment-library').hidden=!lib.open;if(lib.open&&lib.items===null)loadCommentLibrary()};
 tabs.append(toggle);tabs.insertAdjacentHTML('afterend',commentLibraryPanel());bindCommentLibrary();
 if(lib.open&&lib.items===null)loadCommentLibrary();
}
function refreshCommentLibrary(){
 const current=$('#comment-library');if(!current)return;
 current.outerHTML=commentLibraryPanel();bindCommentLibrary();
}
async function loadCommentLibrary(){
 try{const r=await fetch('/api/comment-templates');const data=await r.json();if(!r.ok)throw Error(data.error||'读取失败');commentLibrary.items=data.items;commentLibrary.message='';commentLibrary.error=false;}
 catch(e){commentLibrary.message='评语库读取失败：'+e.message;commentLibrary.error=true;}
 refreshCommentLibrary();
}
function bindCommentLibrary(){
 const lib=commentLibrary;
 $('#comment-library-question').onchange=e=>{lib.question=e.target.value;lib.message='';refreshCommentLibrary()};
 $('#comment-library-text').oninput=e=>{const old=lib.drafts.get(lib.question)||{};lib.drafts.set(lib.question,{...old,text:e.target.value})};
 $('#comment-library-save').onclick=async()=>{
  const q=lib.question,draft=lib.drafts.get(q)||{text:''};
  if(!draft.text.trim()){lib.message='请先填写评语。';lib.error=true;refreshCommentLibrary();return}
  lib.busy=true;refreshCommentLibrary();
  try{
   const r=await fetch('/api/comment-templates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,text:draft.text,...(draft.id?{id:draft.id}:{})})});
   const data=await r.json();if(!r.ok)throw Error(data.error||'保存失败');lib.items=data.items;
   // Preserve edits made while the save request was pending.
   const now=lib.drafts.get(q);if(now?.text===draft.text&&now?.id===draft.id)lib.drafts.delete(q);
   lib.message='已保存';lib.error=false;
  }catch(e){lib.message=e.message;lib.error=true;}finally{lib.busy=false;refreshCommentLibrary();}
 };
 const cancel=$('#comment-library-cancel');if(cancel)cancel.onclick=()=>{lib.drafts.delete(lib.question);refreshCommentLibrary()};
 document.querySelectorAll('[data-comment-use]').forEach(button=>button.onclick=()=>{
  const item=lib.items.find(x=>x.id===button.dataset.commentUse),input=$('#final-comment');if(!item||!input)return;
  const start=input.selectionStart,end=input.selectionEnd;
  const before=input.value.slice(0,start),after=input.value.slice(end);
  const text=(before&&!before.endsWith('\n')?'\n':'')+item.text+(after&&!after.startsWith('\n')?'\n':'');
  if(before.length+text.length+after.length>2000){lib.message='填入后超过2000字，请先精简当前评语。';lib.error=true;refreshCommentLibrary();return}
  input.setRangeText(text,start,end,'end');input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();
 });
 document.querySelectorAll('[data-comment-edit]').forEach(button=>button.onclick=()=>{const item=lib.items.find(x=>x.id===button.dataset.commentEdit);if(!item)return;lib.drafts.set(lib.question,{id:item.id,text:item.text});lib.message='';refreshCommentLibrary();$('#comment-library-text').focus()});
 document.querySelectorAll('[data-comment-delete]').forEach(button=>button.onclick=async()=>{
  const id=button.dataset.commentDelete;if(!confirm('删除这条常用评语？'))return;
  button.disabled=true;
  try{const r=await fetch('/api/comment-templates/'+encodeURIComponent(id),{method:'DELETE'});const data=await r.json();if(!r.ok)throw Error(data.error||'删除失败');lib.items=data.items;for(const [q,draft] of lib.drafts)if(draft.id===id)lib.drafts.delete(q);lib.message='已删除';lib.error=false;}
  catch(e){lib.message=e.message;lib.error=true;}refreshCommentLibrary();
 });
}

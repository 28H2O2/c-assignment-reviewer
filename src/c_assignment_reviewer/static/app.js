"use strict";
const state={data:null,records:{},drafts:new Map(),draftVersion:0,selected:null,question:null,query:"",filter:"all",sort:"id",showNotes:true,celebratedMilestones:new Set()};
const $=(selector)=>document.querySelector(selector);
const esc=(v)=>String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
function studentLabel(id){
 const name=state.data?.students?.[id]?.display_name;
 return esc(id)+(name?' '+esc(name):'');
}
const score=(v)=>Number.isInteger(Number(v))?String(v):Number(v).toFixed(1);
const label={pass:"正确",minor:"小错误",wrong:"错",missing:"未交"};
const tabShort={minor:"小错",wrong:"错",missing:"未交"};
const aiShort={high:"明显AI",medium:"局部AI",low:"手写特征"};
const noteMeta={error:{badge:'✕ 问题',rank:4},warn:{badge:'! 提醒',rank:3},comment:{badge:'✎ 有趣注释',rank:2},idea:{badge:'✦ 思路猜测',rank:1}};
function hasInsight(file){return (file?.annotations||[]).some(a=>a.kind==='idea'||a.kind==='comment')}
function studentHasInsight(s){return Object.values(s.files||{}).some(hasInsight)}
function errorType(reason){
 if(reason==='配置用例结果及已识别方法要求通过')return null;
 const tagged=/^【([^】]+)】/.exec(reason);if(tagged)return tagged[1];
 return reason;
}
function errorStudents(q){
 const groups=new Map();
 for(const student of Object.values(state.data.students)){
  const types=new Set((student.files?.[q]?.reasons||[]).map(errorType).filter(Boolean));
  for(const type of types){if(!groups.has(type))groups.set(type,[]);groups.get(type).push(student.id)}
 }
 for(const ids of groups.values())ids.sort((a,b)=>a.localeCompare(b));
 return groups;
}
function errorCounts(q){return new Map([...errorStudents(q)].map(([type,ids])=>[type,ids.length]))}
function reasonWithCount(reason,q){const type=errorType(reason);return esc(reason)+(type?' <span class="error-count">'+errorCounts(q).get(type)+'人</span>':'')}
function showErrorStats(){
 $('#error-stats-content').innerHTML=Object.entries(state.data.questions).map(([q,question])=>{
  const entries=[...errorStudents(q)].sort((a,b)=>b[1].length-a[1].length||a[0].localeCompare(b[0],'zh'));
  const affected=Object.values(state.data.students).filter(student=>(student.files?.[q]?.reasons||[]).some(reason=>errorType(reason))).length;
  return '<section><h3>第 '+esc(q)+' 题 · '+esc(question.title||'')+'（'+entries.length+' 类 · 共 '+affected+' 人有错误提示）</h3>'+(entries.length?'<ul>'+entries.map(([type,ids])=>'<li><details><summary>'+esc(type)+' <span class="error-count">'+ids.length+'人</span></summary><div class="error-students">'+ids.map(id=>'<button type="button" data-stat-student="'+esc(id)+'" data-stat-question="'+esc(q)+'">'+studentLabel(id)+'</button>').join('')+'</div></details></li>').join('')+'</ul>':'<p>暂无错误提示</p>')+'</section>';
 }).join('');
 $('#error-stats').showModal();
}
$('#error-stats-open').onclick=()=>{if(state.data)showErrorStats()};
$('#error-stats-close').onclick=()=>$('#error-stats').close();
$('#error-stats-content').addEventListener('click',e=>{
 const button=e.target.closest('[data-stat-student]');if(!button)return;
 state.selected=button.dataset.statStudent;state.question=button.dataset.statQuestion;
 if(!visible().some(student=>student.id===state.selected)){
  state.query='';state.filter='all';$('#search').value='';$('#filter').value='all';
 }
 $('#error-stats').close();renderList();renderDetail();
 $('#detail').focus({preventScroll:true});
});
function showScoreStats(){
 const students=Object.values(state.data.students);
 const groups=new Map();
 let submitted=0,totalScore=0;
 for(const student of students){
  const val=effective(student);
  if(record(student))submitted++;
  totalScore+=val;
  if(!groups.has(val))groups.set(val,[]);
  groups.get(val).push(student.id);
 }
 for(const ids of groups.values())ids.sort((a,b)=>a.localeCompare(b));
 const entries=[...groups.entries()].sort((a,b)=>b[0]-a[0]);
 const total=students.length;
 const avg=total?(totalScore/total).toFixed(2):'0.00';
 $('#score-stats-content').innerHTML='<p class="score-summary">共 '+total+' 人 · 已保存 '+submitted+' 人 · 平均分 '+avg+'</p>'+(entries.length?'<ul>'+entries.map(([val,ids])=>{const pct=total?(ids.length*100/total).toFixed(1):'0.0';return '<li><details><summary><strong>'+esc(score(val))+' 分</strong> <span class="score-count">'+ids.length+' 人</span> <span class="muted">（'+pct+'%）</span></summary><div class="error-students">'+ids.map(id=>'<button type="button" data-score-student="'+esc(id)+'">'+studentLabel(id)+'</button>').join('')+'</div></details></li>'}).join('')+'</ul>':'<p>暂无成绩数据</p>');
 $('#score-stats').showModal();
}
$('#score-stats-open').onclick=()=>{if(state.data)showScoreStats()};
$('#score-stats-close').onclick=()=>$('#score-stats').close();
$('#score-stats-content').addEventListener('click',e=>{
 const button=e.target.closest('[data-score-student]');if(!button)return;
 state.selected=button.dataset.scoreStudent;
 if(!visible().some(student=>student.id===state.selected)){
  state.query='';state.filter='all';$('#search').value='';$('#filter').value='all';
 }
 $('#score-stats').close();renderList();renderDetail();
 $('#detail').focus({preventScroll:true});
});
function aiStudentPanel(s){
 const ai=s.ai_review;if(!ai)return '';
 const qPills=Object.keys(state.data.questions||{}).map(q=>{
  const fq=s.files?.[q]?.ai_review;if(!fq)return '';
  return '<button type="button" class="ai-q-pill ai-'+esc(fq.level)+'" data-question="'+esc(q)+'">第 '+esc(q)+' 题：<strong>'+esc(fq.score)+'分</strong> · '+esc(aiShort[fq.level]||fq.label)+'</button>';
 }).join('');
 return '<section class="panel ai-student-panel ai-border-'+esc(ai.level)+'" aria-label="AI 辅助程度综合评估"><div class="ai-header"><h3>AI 辅助程度综合评估 · <span class="ai-score-num">'+esc(ai.score)+'/100 分</span> · <span class="ai-inline-pill ai-'+esc(ai.level)+'">'+esc(ai.label)+'</span></h3><span class="ai-tag-badge">（'+esc(ai.tag||'AI 辅助参考')+'）</span></div>'+(qPills?'<div class="ai-q-pills">'+qPills+'</div>':'')+'<p class="ai-summary-text">'+esc(ai.summary)+'</p></section>';
}
function aiQuestionBox(f,q){
 const ai=f?.ai_review;if(!ai)return '';
 const sigs=(ai.signals||[]).map(x=>'<span class="ai-signal-chip">'+esc(x)+'</span>').join('');
 return '<div class="ai-question-box ai-border-'+esc(ai.level)+'"><div class="ai-header"><strong>第 '+esc(q)+' 题代码 AI 辅助程度评分：<span class="ai-score-num">'+esc(ai.score)+' / 100 分</span> · <span class="ai-inline-pill ai-'+esc(ai.level)+'">'+esc(ai.label)+'</span></strong><span class="ai-tag-badge">（'+esc(ai.tag||'AI 辅助参考')+'）</span></div>'+(sigs?'<div class="ai-signals">'+sigs+'</div>':'')+'<p class="ai-comment">'+esc(ai.comment)+'</p></div>';
}
function record(student){return state.records[student.id.toLowerCase()]||null}
function effective(student){return Number(record(student)?.score??student.final)}
function savedForm(student){const r=record(student);return {score:String(r?.score??student.final),comment:r?.comment??student.comment}}
function gradingForm(student){return state.drafts.get(student.id)||savedForm(student)}
function recordMessage(student){
 const form=gradingForm(student),saved=savedForm(student),r=record(student);
 if(form.score!==saved.score||form.comment!==saved.comment)return '有未保存修改，切换题目会保留；点击“保存提交记录”后写入最终记录。';
 return r?'首次记录：'+r.submitted_at+'；最近更新：'+r.updated_at:'分数与评论默认使用建议值，可自行修改。';
}
function rememberDraft(sid){
 const draft={score:$('#final-score').value,comment:$('#final-comment').value,version:++state.draftVersion};
 state.drafts.set(sid,draft);return draft;
}
function highlight(source){
 const tokens=/(^\s*#.*$)|(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(0x[0-9a-fA-F]+|\d+(?:\.\d+)?)\b|\b(int|char|float|double|void|return|if|else|for|while|do|switch|case|default|break|long|short|unsigned|const)\b|\b(printf|scanf|scanf_s|main|getchar)\b/gm;
 let out='',last=0;for(const m of source.matchAll(tokens)){out+=esc(source.slice(last,m.index));const cls=m[1]?'preprocessor':m[2]?'comment':m[3]?'string':m[4]?'number':m[5]?'keyword':'function';out+=m[0].split('\n').map(part=>'<span class="tok-'+cls+'">'+esc(part)+'</span>').join('\n');last=m.index+m[0].length}return out+esc(source.slice(last));
}
function codeBlock(source,annotations=[]){
 const byLine=new Map();
 for(const ann of annotations){if(!byLine.has(ann.line))byLine.set(ann.line,[]);byLine.get(ann.line).push(ann)}
 const body=highlight(source).split('\n').map((line,i)=>{
  const ln=i+1,notes=byLine.get(ln)||[];
  let topKind='';
  for(const n of notes){if(!topKind||noteMeta[n.kind].rank>noteMeta[topKind].rank)topKind=n.kind}
  const lineHtml='<span class="code-line'+(topKind?' code-line-'+esc(topKind):'')+'" data-line="'+ln+'"><span class="line-number">'+ln+'</span>'+line+'</span>';
  if(!notes.length)return lineHtml;
  const noteHtml=notes.map(n=>'<div class="code-note code-note-'+esc(n.kind)+'" data-note-line="'+ln+'"><div class="code-note-head"><span class="code-note-badge">'+(noteMeta[n.kind]?.badge||esc(n.kind))+'</span><span class="code-note-title">'+esc(n.title)+'</span></div><p class="code-note-body">'+esc(n.text)+'</p></div>').join('');
  return lineHtml+noteHtml;
 }).join('\n');
 const toolbar=annotations.length?'<div class="code-toolbar"><div class="code-jumps">'+annotations.map(a=>'<button type="button" class="note-jump note-jump-'+esc(a.kind)+'" data-jump-line="'+a.line+'">L'+a.line+' '+esc(a.title)+'</button>').join('')+'</div><button type="button" class="note-toggle">'+(state.showNotes?'隐藏批注':'显示批注')+'</button></div>':'';
 return toolbar+'<pre class="code'+(annotations.length&&!state.showNotes?' notes-hidden':'')+'"><code>'+body+'</code></pre>';
}
function scopeNotes(s){
 if(s.scope_notes)return s.scope_notes;
 return Object.entries(s.files||{}).flatMap(([q,f])=>(f.review_flags||[]).filter(x=>x.includes('尚未学习')).map(x=>({question:q,title:'可能使用未学内容',detail:x,lines:[],level:'boundary'})));
}
function scopePanel(s){
 const notes=scopeNotes(s);if(!notes.length)return '';
 return '<section class="panel scope-notice" aria-label="超纲内容提醒"><h3>⚑ 超纲内容提醒 · 待教师确认</h3><ul>'+notes.map(n=>'<li><strong>第 '+esc(n.question)+' 题 · '+esc(n.title)+'</strong>'+(n.level==='boundary'?' <span class="scope-boundary">范围待核实</span>':'')+(n.lines?.length?' <span class="scope-lines">（第 '+n.lines.map(esc).join('、')+' 行）</span>':'')+'：'+esc(n.detail)+'</li>').join('')+'</ul><p>确认超纲后整份作业扣 0.5 分并提示重做；多题、多种内容只扣一次，请在最终成绩中确认并保存。</p></section>';
}
function reviewPanel(s,f){
 let html='';const flags=(s.review_flags||[]).filter(x=>!scopeNotes(s).length||!x.includes('尚未学习'));
 if(flags.length)html+='<section class="panel review-panel"><h3>待人工复核 · 不自动扣未学内容分</h3><ul>'+flags.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul><p class="muted">确认未学内容后，按整份作业扣 0.5 分并提示重做；修改最终分数和评论后保存。</p></section>';
 if(f.selection_reason)html+='<details class="panel"><summary>所选文件与版本依据</summary><p>'+esc(f.selection_reason)+'</p>'+(f.candidates||[]).map(c=>'<details><summary>'+esc(c.filename)+' · '+label[c.status]+(c.ai_review?' · AI '+esc(c.ai_review.score)+'分（'+esc(c.ai_review.tag||'AI 辅助参考')+'）':'')+(c.filename===f.filename?' · 当前选用':'')+'</summary><p>'+c.reasons.map(esc).join('；')+'</p>'+(c.ai_review?'<p class="ai-cand-note">'+esc(c.ai_review.comment)+'</p>':'')+codeBlock(c.source)+'</details>').join('')+'</details>';
 if(s.similarity?.length)html+='<section class="panel"><h3>相似代码 · 仅供核查</h3><p class="muted">课堂解法容易相似；不能凭相似度认定抄袭或自动记 0 分。</p>'+s.similarity.map(pair=>{const peer=state.data.students[pair.other];return '<details><summary>第 '+esc(pair.question)+' 题 · '+esc(pair.other)+' · '+Math.round(pair.ratio*100)+'%</summary><div class="compare"><div><h4>当前学生</h4>'+codeBlock(s.files[pair.question].source)+'</div><div><h4>'+esc(pair.other)+'</h4>'+codeBlock(peer.files[pair.question].source)+'</div></div></details>'}).join('')+'</section>';
 return html;
}
function testPanel(t){const status=t.diagnostic?'诊断 · 不参与评分':(t.check?({pass:'通过',minor:'小错误',wrong:'错误',review:'待核查'}[t.check.status]||t.check.status):(t.run.compile_ok?'已编译':'编译失败'));return '<article class="test"><div class="test-heading"><strong>'+esc(t.name)+'</strong><span class="chip">'+esc(status)+'</span></div><pre class="test-preview">'+esc(t.run.stdout||t.run.compile_error||t.run.stderr||(t.run.timed_out?'运行超时，无标准输出':'（无标准输出）'))+'</pre><details><summary>查看输入、期望与运行详情</summary><p>'+esc(t.check?.reason||'')+'</p><p>标准输入</p><pre>'+esc(t.input)+'</pre><p>期望结果</p><pre>'+esc(t.expected===undefined?'仅诊断':typeof t.expected==='object'?JSON.stringify(t.expected):t.expected)+'</pre><p>实际输出</p><pre>'+esc(t.run.stdout)+'</pre><p>运行状态</p><p>耗时 '+esc(t.run.duration_ms)+'ms'+(t.run.measurement_runs?'（预热后重复计时，不含编译）':'')+' · 兼容模式 '+(t.run.compatibility_mode?'是':'否')+'</p><pre>'+esc((t.run.compatibility_notes||[]).join('；'))+'</pre>'+(t.run.measurement_runs?'<p>重复测量（ms）：'+t.run.measurement_runs.map(r=>esc(r.duration_ms)+(r.timed_out?' 超时':'')).join('、')+'</p>':'')+(t.run.rand_calls!==undefined?'<p>rand调用 '+esc(t.run.rand_calls)+' 次 · 替身序列'+(t.run.rand_exhausted?'已耗尽（需复核）':'未耗尽')+'</p>':'')+'<p>退出码 '+esc(t.run.exit_code)+' · 超时 '+(t.run.timed_out?'是':'否')+' · 截断 '+(t.run.output_truncated?'是':'否')+' · '+esc(t.run.sandbox_mode)+'</p><pre>'+esc(t.run.compile_error||t.run.stderr||'无编译/运行错误')+'</pre>'+(t.run.compile_warnings?'<p>编译警告</p><pre>'+esc(t.run.compile_warnings)+'</pre>':'')+'</details></article>'}

function visible(){const list=Object.values(state.data.students).filter(s=>{if(!s.id.toLowerCase().includes(state.query.toLowerCase()))return false;if(state.filter==='submitted')return !!record(s);if(state.filter==='pending')return !record(s);if(state.filter==='review')return !!s.needs_review&&!record(s);if(state.filter==='issues')return Object.values(s.statuses).some(v=>v!=='pass')||s.deductions.length>0;if(state.filter==='late')return s.late;if(state.filter==='naming')return s.naming_notes.length>0;if(state.filter==='insights')return studentHasInsight(s);if(state.filter==='ai-high')return s.ai_review?.level==='high';if(state.filter==='ai-medium')return s.ai_review?.level==='medium';if(state.filter==='ai-low')return s.ai_review?.level==='low';return true});return list.sort((a,b)=>state.sort==='asc'?effective(a)-effective(b)||a.id.localeCompare(b.id):state.sort==='desc'?effective(b)-effective(a)||a.id.localeCompare(b.id):state.sort==='ai-desc'?(b.ai_review?.score??-1)-(a.ai_review?.score??-1)||a.id.localeCompare(b.id):state.sort==='ai-asc'?(a.ai_review?.score??999)-(b.ai_review?.score??999)||a.id.localeCompare(b.id):a.id.localeCompare(b.id))}
function renderList(){const list=visible();$('#visible-count').textContent=list.length+' / '+Object.keys(state.data.students).length;$('#empty').hidden=list.length>0;$('#students').innerHTML=list.map(s=>'<button class="student" type="button" role="option" data-id="'+esc(s.id)+'" aria-selected="'+(s.id===state.selected)+'"><span><strong>'+studentLabel(s.id)+'</strong><small>'+Object.entries(s.statuses).map(([q,v])=>esc(q)+':'+label[v]).join(' · ')+(record(s)?' · ✓ 已批改':s.needs_review?' · 待复核':'')+'</small>'+(studentHasInsight(s)?'<small class="roster-insight-tag">✦ 思路/趣评</small>':'')+(s.ai_review?'<small class="ai-roster-line"><span class="ai-dot ai-'+esc(s.ai_review.level)+'"></span>AI '+esc(s.ai_review.score)+'分 · '+esc(aiShort[s.ai_review.level]||s.ai_review.label)+'（'+esc(s.ai_review.tag||'AI 辅助参考')+'）</small>':'')+'</span><span class="score">'+score(effective(s))+'</span></button>').join('');renderProgress()}
function renderDetail(){const s=state.data.students[state.selected];if(!s){$('#workspace').innerHTML='<p class="empty-detail">没有可显示的学生。</p>';return}const r=record(s),form=gradingForm(s),questions=Object.keys(state.data.questions);if(!questions.includes(state.question))state.question=questions[0];const f=s.files[state.question];const deduct=s.deductions.map(d=>esc(d.reason)+' (-'+score(d.amount)+')').join('；')||'无';$('#workspace').innerHTML='<div class="identity"><div><h2>'+studentLabel(s.id)+'</h2><p>建议结果冻结于 '+esc(state.data.meta.frozen_at||state.data.meta.generated_at)+'</p><div class="chips">'+Object.entries(s.statuses).map(([q,v])=>'<span class="chip '+esc(v)+'">第 '+esc(q)+' 题 '+label[v]+'</span>').join('')+(s.late?'<span class="chip">补交</span>':'')+'</div></div><div><span class="muted">'+(r?'教师最终分':'建议分')+'</span><div class="big-score">'+score(effective(s))+'</div></div></div><section class="ledger"><div><h3>分数账本</h3><p>建议基础档次：'+score(s.tier)+'</p><p>独立扣分：'+deduct+'</p><p>建议最终分：'+score(s.final)+'</p><p class="muted">运行核查不会修改成绩。</p>'+(s.late_status?'<p class="muted">迟交：'+esc(s.late_status)+'</p>':'')+'</div><div>'+esc(r?'已记录提交':'待记录提交')+'</div></section><section class="panel"><h3>最终提交记录</h3><div class="form-grid"><label>最终分数<input id="final-score" class="score-input" type="number" min="0" max="'+score(state.data.max_score||5)+'" step="'+esc(state.data.score_step||0.5)+'" value="'+esc(form.score)+'"></label><label>最终评论<textarea id="final-comment" class="comment-input" maxlength="2000">'+esc(form.comment)+'</textarea></label></div><div class="actions"><button class="button primary" id="save-record" type="button">保存提交记录</button>'+(r?'<button class="button" id="remove-record" type="button">撤销记录</button>':'')+'</div><p id="record-message" class="message" aria-live="polite">'+esc(recordMessage(s))+'</p></section><div class="tabs" role="tablist" aria-label="题目">'+questions.map(q=>{const st=s.statuses?.[q]||'pass';const fq=s.files?.[q]?.ai_review;return '<button type="button" role="tab" class="tab-status-'+esc(st)+'" data-question="'+esc(q)+'" aria-selected="'+(q===state.question)+'">第 '+esc(q)+' 题'+(tabShort[st]?'<span class="tab-status-tag">'+tabShort[st]+'</span>':'')+(hasInsight(s.files?.[q])?' <span class="tab-insight-dot" title="含思路猜测或有趣注释">✦</span>':'')+(fq?' <span class="tab-ai-pill ai-'+esc(fq.level)+'">AI '+esc(fq.score)+'分</span>':'')+'</button>'}).join('')+'</div><section class="panel" data-question-summary><div class="question-summary-head"><div><h3>'+esc(state.data.questions[state.question].title||'第 '+state.question+' 题')+' <span class="status-badge status-'+esc(f.status)+'">'+label[f.status]+'</span></h3><p>'+esc(f.filename||'未交')+'</p></div><button class="button primary" id="save-record-top" type="button">保存提交记录</button></div>'+(f.source_feedback?'<p class="source-feedback"><strong>做法说明：</strong>'+esc(f.source_feedback.summary)+(f.source_feedback.lines?.length?' <span class="muted">相关源码：第 '+f.source_feedback.lines.map(esc).join('、')+' 行</span>':'')+'</p>':'')+'<ul>'+f.reasons.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>'+aiQuestionBox(f,state.question)+'</section><section class="panel"><h3>测试证据</h3>'+(f.tests||[]).map(testPanel).join('')+(f.evidence?.length?'<details><summary>原始判定证据</summary><ul>'+f.evidence.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></details>':'')+'</section><section class="panel"><h3>源码</h3>'+codeBlock(f.source||'',f.annotations||[])+'</section>'+reviewPanel(s,f)+(f.path?'<section class="panel"><h3>运行核查</h3><label>预设输入<select id="preset-input">'+(f.tests||[]).map((t,i)=>'<option value="'+i+'">'+esc(t.name)+(t.diagnostic?'（诊断）':'')+'</option>').join('')+'</select></label><label for="stdin">标准输入</label><textarea class="stdin" id="stdin">'+esc(f.tests?.[0]?.input||'')+'</textarea><div class="actions"><button type="button" class="button primary" id="run-source">运行当前题</button></div><p class="message">真实编译与执行；运行不会修改已保存的成绩。</p><pre id="run-output" class="output" hidden></pre></section>':'');arrangeWorkspace();bindDetail()}
function arrangeWorkspace(){
 const root=$('#workspace'),identity=root.querySelector('.identity'),tabs=root.querySelector('.tabs');
 const stu=state.data.students[state.selected];
 const reasonList=root.querySelector('[data-question-summary]');
 if(reasonList){const list=reasonList.querySelector('ul');if(list)list.innerHTML=(stu.files[state.question].reasons||[]).map(x=>'<li>'+reasonWithCount(x,state.question)+'</li>').join('')}
 const scope=document.createElement('div');scope.innerHTML=scopePanel(stu);const notice=scope.firstElementChild;
 const aiBox=document.createElement('div');aiBox.innerHTML=aiStudentPanel(stu);const aiNotice=aiBox.firstElementChild;
 const sections=[...root.children].filter(node=>node.tagName==='SECTION');
 const ledger=root.querySelector('.ledger');
 const tests=sections.find(node=>node.querySelector('h3')?.textContent==='测试证据');
 const form=sections.find(node=>node.querySelector('#save-record'));
 const runner=sections.find(node=>node.querySelector('#run-source'));
 const columns=document.createElement('div');columns.className='review-columns';
 const evidence=document.createElement('div');evidence.className='evidence-column';
 const actions=document.createElement('aside');actions.className='action-column';actions.setAttribute('aria-label','运行与评分');
 [...root.children].forEach(node=>{if(![identity,tabs,ledger,form,runner,tests].includes(node))evidence.append(node)});
 if(runner){runner.classList.add('runner-panel');actions.append(runner)}
 if(form){form.classList.add('grading-panel');actions.append(form)}
 if(ledger){const details=document.createElement('details');details.className='ledger-details';const summary=document.createElement('summary');summary.textContent='分数账本与迟交状态';details.append(summary,ledger);actions.append(details)}
 columns.append(evidence,actions);root.replaceChildren(identity,...(aiNotice?[aiNotice]:[]),...(notice?[notice]:[]),tabs,columns);
 const scoreInput=$('#final-score');scoreInput.type='text';scoreInput.inputMode='decimal';scoreInput.value=gradingForm(stu).score;
 if(tests){tests.classList.add('test-evidence-bottom');root.append(tests)}
 mountCommentLibrary();
 $('#detail').scrollTop=0;
}
const MILESTONES=[
 {key:'q1',ratio:0.25,badge:'进度 1/4',title:'已经完成四分之一啦',btn:'继续批改',text:(done,total,remain)=>'节奏已经稳住了！前 '+done+' 份已经批完，还剩 '+remain+' 份，顺手喝口水再继续吧。'},
 {key:'q2',ratio:0.5,badge:'进度 1/2',title:'过半啦，辛苦了！',btn:'继续冲',text:(done,total,remain)=>'已经批完 '+done+' / '+total+' 份，进入下半场。歇一下眼睛，剩下的会越来越顺手。'},
 {key:'q3',ratio:0.75,badge:'进度 3/4',title:'四分之三达成，胜利在望！',btn:'冲向终点',text:(done,total,remain)=>'已经批完 '+done+' 份，只剩最后 '+remain+' 份，稳稳收尾！'},
 {key:'all',ratio:1,badge:'全部完成 · 1/1',title:'全部批改完成！',btn:'太棒了',text:(done,total)=>total+' 份作业已全部保存记录，辛苦啦！现在可以直接导出成绩 CSV 或成绩报告。'}
];
function progressStats(){
 const students=Object.values(state.data?.students||{});
 const total=students.length;
 const done=students.filter(s=>!!record(s)).length;
 return {done,total,pct:total?Math.round(done*100/total):0};
}
function milestoneTarget(total,ratio){return ratio>=1?total:Math.ceil(total*ratio)}
function initMilestones(){
 state.celebratedMilestones.clear();
 const {done,total}=progressStats();
 if(!total)return;
 for(const m of MILESTONES){if(done>=milestoneTarget(total,m.ratio))state.celebratedMilestones.add(m.key)}
}
function renderProgress(){
 const box=$('#roster-progress');if(!box||!state.data)return;
 const {done,total,pct}=progressStats();
 const exactPct=total?(done*100/total):0;
 $('#progress-count').textContent=done+' / '+total;
 $('#progress-pct').textContent=pct+'%';
 $('#progress-fill').style.width=exactPct.toFixed(2)+'%';
 const track=box.querySelector('.progress-track');
 if(track)track.setAttribute('aria-valuenow',String(pct));
 box.classList.toggle('is-complete',total>0&&done>=total);
}
function showMilestone(m,done,total){
 const dlg=$('#milestone-dialog');if(!dlg)return;
 const remain=Math.max(0,total-done);
 const pct=total?Math.round(done*100/total):0;
 dlg.classList.toggle('milestone-all',m.key==='all');
 $('#milestone-badge').textContent=m.badge;
 $('#milestone-title').textContent=m.title;
 $('#milestone-text').textContent=m.text(done,total,remain);
 $('#milestone-meter-fill').style.width=(total?done*100/total:0).toFixed(2)+'%';
 $('#milestone-meter-stats').textContent='已批改 '+done+' / '+total+' 份（'+pct+'%）'+(remain?' · 剩余 '+remain+' 份':' · 全部已保存');
 $('#milestone-close').textContent=m.btn;
 if(dlg.open)dlg.close();
 dlg.showModal();
}
function checkMilestone(before,after,total){
 if(!total||after<=before)return;
 let hit=null;
 for(const m of [...MILESTONES].reverse()){
  const target=milestoneTarget(total,m.ratio);
  if(before<target&&after>=target&&!state.celebratedMilestones.has(m.key)){hit=m;break}
 }
 for(const m of MILESTONES){if(after>=milestoneTarget(total,m.ratio))state.celebratedMilestones.add(m.key)}
 if(hit)showMilestone(hit,after,total);
}
$('#milestone-close')?.addEventListener('click',()=>$('#milestone-dialog')?.close());
$('#milestone-dialog')?.addEventListener('click',e=>{const dlg=$('#milestone-dialog');if(e.target===dlg)dlg.close()});
function bindDetail(){
 const sid=state.selected;
 const preset=$('#preset-input');
 if(preset)preset.onchange=()=>{$('#stdin').value=state.data.students[sid].files[state.question].tests[Number(preset.value)].input};
 const edited=()=>{rememberDraft(sid);$('#record-message').textContent=recordMessage(state.data.students[sid]);$('#record-message').classList.remove('error')};
 $('#final-score').oninput=edited;
 $('#final-comment').oninput=edited;
 document.querySelectorAll('[data-question]').forEach(b=>b.onclick=()=>{state.question=b.dataset.question;renderDetail()});
 document.querySelectorAll('.note-toggle').forEach(b=>b.onclick=()=>{
  state.showNotes=!state.showNotes;
  const codeEl=b.closest('.panel')?.querySelector('.code');
  if(codeEl)codeEl.classList.toggle('notes-hidden',!state.showNotes);
  b.textContent=state.showNotes?'隐藏批注':'显示批注';
 });
 document.querySelectorAll('.note-jump').forEach(b=>b.onclick=()=>{
  const panel=b.closest('.panel'),codeEl=panel?.querySelector('.code');
  if(!state.showNotes&&codeEl){state.showNotes=true;codeEl.classList.remove('notes-hidden');const tog=panel.querySelector('.note-toggle');if(tog)tog.textContent='隐藏批注'}
  const lineEl=panel?.querySelector('.code-line[data-line="'+b.dataset.jumpLine+'"]');
  if(lineEl){lineEl.scrollIntoView({behavior:'smooth',block:'center'});lineEl.classList.remove('code-line-pulse');void lineEl.offsetWidth;lineEl.classList.add('code-line-pulse')}
 });
 const showError=message=>{if(state.selected===sid){$('#record-message').textContent=message;$('#record-message').classList.add('error')}};
 const saveRecord=async()=>{
  const draft=rememberDraft(sid);
  const rawScore=draft.score.trim();
  const numericScore=Number(rawScore),step=state.data.score_step,max=state.data.max_score;
  if(!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(rawScore)||!Number.isFinite(numericScore)||numericScore<0||numericScore>max||Math.abs(numericScore/step-Math.round(numericScore/step))>1e-9){showError('请输入 0 到 '+score(max)+' 之间、以 '+score(step)+' 为间隔的分数，例如 4.5。');return}
  const payload={submitted:true,score:numericScore,comment:draft.comment};
  try{
   const response=await fetch('/api/submission-records/'+encodeURIComponent(sid),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
   const body=await response.json();
   if(!response.ok){showError(body.error);return}
   const beforeStats=progressStats();
   state.records[sid]=body.record;
   // A successful older request must not discard edits made while it was pending.
   if(state.drafts.get(sid)?.version===draft.version)state.drafts.delete(sid);
   renderList();if(state.selected===sid)renderDetail();
   const afterStats=progressStats();
   checkMilestone(beforeStats.done,afterStats.done,afterStats.total);
  }catch(error){showError('保存失败，修改仍保留：'+String(error))}
 };
 $('#save-record').onclick=saveRecord;
 if($('#save-record-top'))$('#save-record-top').onclick=saveRecord;
 const remove=$('#remove-record');
 if(remove)remove.onclick=async()=>{
  try{
   const response=await fetch('/api/submission-records/'+encodeURIComponent(sid),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({submitted:false})});
   if(response.ok){delete state.records[sid];renderList();if(state.selected===sid)renderDetail()}
   else{const body=await response.json();showError(body.error)}
  }catch(error){showError('撤销失败：'+String(error))}
 };
 const run=$('#run-source');
 if(run)run.onclick=async()=>{
  run.disabled=true;const output=$('#run-output');output.hidden=false;output.textContent='正在编译运行…';
  try{
   const response=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({student_id:sid,question:state.question,stdin:$('#stdin').value,test_index:Number($('#preset-input').value)})});
   const result=await response.json();
   output.textContent=response.ok?'编译：'+(result.compile_ok?'成功':'失败')+' / 兼容模式：'+(result.compatibility_mode?'是':'否')+' / 沙箱：'+result.sandbox_mode+' / 耗时：'+result.duration_ms+'ms / 退出码：'+result.exit_code+' / 超时：'+(result.timed_out?'是':'否')+' / 输出截断：'+(result.output_truncated?'是':'否')+'\n\n标准输出：\n'+result.stdout+'\n标准错误或编译错误：\n'+(result.compile_error||result.stderr):result.error;
  }catch(error){output.textContent=String(error)}finally{run.disabled=false}
 };
}
async function init(){try{const [r1,r2]=await Promise.all([fetch('/api/results'),fetch('/api/submission-records')]);if(!r1.ok||!r2.ok)throw new Error('请先运行 audit，再刷新页面');state.data=await r1.json();state.records=(await r2.json()).records;$('#title').textContent=state.data.meta.title;document.title=state.data.meta.title;$('#stamp').textContent='建议结果：'+state.data.meta.generated_at+' · '+state.data.meta.student_count+' 人 / '+state.data.meta.file_count+' 份源码 · 人工最终记录独立保存';state.selected=Object.keys(state.data.students)[0];state.question=Object.keys(state.data.questions)[0];state.data.max_score=state.data.grading?.tiers?.all_pass||5;state.data.score_step=state.data.grading?.score_step||0.5;initMilestones();renderList();renderDetail()}catch(error){$('#workspace').textContent=String(error)}}
$('#students').addEventListener('click',e=>{const row=e.target.closest('[data-id]');if(row){state.selected=row.dataset.id;state.question=Object.keys(state.data.questions)[0];renderList();renderDetail()}});$('#students').addEventListener('keydown',e=>{if(!['ArrowDown','ArrowUp'].includes(e.key))return;const rows=[...document.querySelectorAll('.student')];const i=rows.indexOf(document.activeElement);const next=rows[Math.max(0,Math.min(rows.length-1,i+(e.key==='ArrowDown'?1:-1)))];if(next){e.preventDefault();next.focus()}});$('#search').addEventListener('input',e=>{state.query=e.target.value;renderList()});$('#filter').addEventListener('change',e=>{state.filter=e.target.value;renderList()});$('#sort').addEventListener('change',e=>{state.sort=e.target.value;renderList()});init();

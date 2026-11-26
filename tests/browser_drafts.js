// Run with playwright-cli run-code --filename=tests/browser_drafts.js.
// All grade APIs are intercepted with fictional data; no teacher records are written.
async page => {
  const expect = (condition, message, details) => {
    if (!condition) throw new Error(message + ': ' + JSON.stringify(details));
  };
  const questions = Object.fromEntries(['1','2','3','4'].map(q => [q,{title:'测试题'+q}]));
  const student = id => ({id,final:5,tier:5,comment:'机器建议 '+id,deductions:[],naming_notes:[],similarity:[],review_flags:[],needs_review:false,
    statuses:Object.fromEntries(Object.keys(questions).map(q=>[q,'pass'])),
    files:Object.fromEntries(Object.keys(questions).map(q=>[q,{status:'pass',filename:'fictional.c',path:'',source:'int main(void){return 0;}',reasons:['通过'],tests:[],evidence:[]}]))});
  const data={meta:{title:'未保存评语回归测试',generated_at:'fixture',student_count:2,file_count:8},questions,grading:{tiers:{all_pass:5},score_step:.1},students:{demoa:student('demoa'),demob:student('demob')}};
  const records={demoa:{score:4.5,comment:'原先保存的评语A',submitted_at:'fixture-original',updated_at:'fixture-original'}};
  let posts=0, failNext=false, holdNext=false, releaseSave;
  let notifyHeld;
  const held=new Promise(resolve=>{notifyHeld=resolve;});
  await page.route('**/api/results',route=>route.fulfill({json:data}));
  await page.route('**/api/submission-records**',async route=>{
    const request=route.request();
    if(request.method()==='GET')return route.fulfill({json:{records}});
    posts++;
    const sid=decodeURIComponent(new URL(request.url()).pathname.split('/').pop());
    const payload=request.postDataJSON();
    if(failNext){failNext=false;return route.fulfill({status:400,json:{error:'虚构保存失败'}});}
    if(holdNext){holdNext=false;await new Promise(resolve=>{releaseSave=resolve;notifyHeld();});}
    if(payload.submitted){records[sid]={score:payload.score,comment:payload.comment,submitted_at:records[sid]?.submitted_at||'fixture-new',updated_at:'fixture-update-'+posts};}
    else delete records[sid];
    return route.fulfill({json:{student_id:sid,record:records[sid]||null}});
  });
  const baseUrl=/^http:\/\/127\.0\.0\.1:\d+/.test(page.url())?new URL('/',page.url()).href:'http://127.0.0.1:8767';
  await page.goto(baseUrl);
  await page.getByRole('heading',{name:data.meta.title,exact:true}).waitFor();
  const tab=q=>page.getByRole('tab',{name:'第 '+q+' 题',exact:true}).click();
  const select=id=>page.locator('#students [data-id="'+id+'"]').click();
  const values=async()=>({comment:await page.locator('#final-comment').inputValue(),score:await page.locator('#final-score').inputValue()});
  const draft='尚未保存的中文评语\n第二行 <b>原样保留</b>';
  await page.locator('#final-comment').fill(draft);
  await page.locator('#final-score').fill('3.6');
  const before=await values();
  await tab('2');
  const after=await values();
  expect(after.comment===draft && after.score==='3.6','切题丢失未保存表单',{before,after});
  await tab('4');await tab('1');
  expect((await values()).comment===draft,'连续切题丢失评语',await values());
  expect(posts===0 && records.demoa.comment==='原先保存的评语A','切题不应自动保存',{posts,records});
  await select('demob');
  expect((await values()).comment==='机器建议 demob','草稿串到其他学生',await values());
  await page.locator('#final-comment').fill('学生B的独立草稿');
  await select('demoa');
  expect((await values()).comment===draft,'切学生后丢失草稿',await values());
  await page.locator('#final-comment').fill('');await page.locator('#final-score').fill('');
  await tab('2');
  expect((await values()).comment==='' && (await values()).score==='','空草稿被默认值替换',await values());
  await page.locator('#final-comment').fill('保存失败仍保留');await page.locator('#final-score').fill('4.1');
  failNext=true;
  await page.getByRole('button',{name:'保存提交记录',exact:true}).click();
  await page.getByText('虚构保存失败',{exact:true}).waitFor();
  await tab('3');
  expect((await values()).comment==='保存失败仍保留','失败后切题丢失草稿',await values());
  await page.locator('#final-comment').fill('成功保存的评语');await page.locator('#final-score').fill('3.3');
  await page.getByRole('button',{name:'保存提交记录',exact:true}).click();
  await page.getByText(/最近更新：fixture-update-2/).waitFor();
  await tab('1');
  expect((await values()).comment==='成功保存的评语' && records.demoa.score===3.3,'保存后显示不一致',{form:await values(),records});
  await page.locator('#final-comment').fill('等待保存的版本');
  holdNext=true;
  const response=page.waitForResponse(r=>r.url().endsWith('/api/submission-records/demoa')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'保存提交记录',exact:true}).click();
  await held;
  await page.locator('#final-comment').fill('保存请求期间继续修改的新草稿');
  await select('demob');
  releaseSave();await response;
  await tab('2');
  expect((await values()).comment==='学生B的独立草稿' && !records.demob,'异步保存覆盖其他学生',{form:await values(),records});
  await select('demoa');await tab('4');
  expect((await values()).comment==='保存请求期间继续修改的新草稿','保存响应覆盖了较新的编辑',await values());
  expect(records.demoa.comment==='等待保存的版本' && posts===3,'保存请求或写入内容错误',{posts,records});
  return {status:'passed',questionSwitch:true,studentIsolation:true,emptyDraft:true,failedSave:true,successfulSave:true,inFlightEditing:true,posts,realTeacherWrites:0};
}

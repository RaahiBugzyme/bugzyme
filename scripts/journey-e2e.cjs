const { chromium }=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const identities=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../test-results/journey/fixtures.json')));
const base='http://127.0.0.1:4178',api='http://127.0.0.1:5257';
const artifacts=path.resolve(__dirname,process.env.JOURNEY_E2E_FLOW_ONLY === '1' ? '../test-results/journey/browser-final-flow' : '../test-results/journey/browser');fs.mkdirSync(artifacts,{recursive:true});
async function request(who,url,method='GET',body){const r=await fetch(api+url,{method,headers:{Authorization:'Bearer '+identities[who].token,...(body instanceof FormData?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body)});const data=await r.json();assert.ok(r.ok,`${method} ${url}: ${r.status} ${JSON.stringify(data)}`);return data;}
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});let context;
 const errors=[],results=[];
 try{
  async function open(who='member',width=390){const c=await browser.newContext({viewport:{width,height:844},reducedMotion:'reduce'});await c.addInitScript(token=>localStorage.setItem('raahi.authToken.v1',token),identities[who].token);const page=await c.newPage();page.on('pageerror',e=>errors.push(e.message));return {c,page};}
  ({c:context,page}=await open());
  const initial=await request('member','/api/v1/journey');if(!initial.completed.includes('privacy')) {
  await page.goto(base+'/setup/resume');await page.waitForURL('**/setup/age');
  await page.getByLabel('Display name',{exact:true}).fill('Ava Test');await page.getByLabel('Date of birth',{exact:true}).fill('1995-01-01');await page.getByLabel('Gender',{exact:true}).selectOption('female');await page.getByRole('button',{name:'Save age details'}).click();
  await page.getByLabel(/Selfie.*Private/).setInputFiles(path.resolve(__dirname,'../test-results/journey/photo.png'));await page.getByRole('button',{name:'Submit selfie',exact:true}).click();await page.getByText(/Selfie saved privately/).waitFor();
  assert.equal(await page.getByRole('button',{name:/I'm real, let me in/}).isDisabled(),true);
  await page.getByRole('button',{name:'Govt ID',exact:true}).click();await page.getByLabel(/Government ID.*Private/).setInputFiles(path.resolve(__dirname,'../test-results/journey/photo.png'));await page.getByRole('button',{name:'Submit government ID',exact:true}).click();await page.getByText(/Government ID saved privately/).waitFor();
  await page.getByRole('button',{name:/I'm real, let me in/}).click();await page.waitForURL('**/onboarding/era');
  await page.goto(base+'/onboarding/era');await page.getByRole('button',{name:/^Next/}).click();await page.waitForURL('**/setup/welcome');
  async function next(expected){await page.getByRole('button',{name:/Save & continue/}).click();await page.waitForURL('**/setup/'+expected);await page.locator('.journey-panel h1').waitFor();}
  await next('identity');await page.getByLabel(/^Display name/).fill('Ava Test');await page.getByLabel(/^Date of birth/).fill('1995-01-01');await page.getByLabel(/^Gender/).selectOption('female');await next('photos');
  await page.getByLabel('Choose photos',{exact:true}).setInputFiles(path.resolve(__dirname,'../test-results/journey/photo.png'));await page.getByRole('button',{name:'Apply photo action',exact:true}).click();await page.getByText('Pending',{exact:true}).waitFor();await next('introduction');
  await page.getByLabel('A little about you',{exact:false}).fill('Books, board games, and good conversations.');await next('purposes');
  assert.equal(await page.getByRole('radio').count(),7);
  for (const name of ['Dating','Marriage','Friendship & companionship','Conversation & learning','Travel, activities & partner in crime','Exploring','Long-term relationship','Dating']) {
    await page.getByRole('radio',{name,exact:true}).check();
    assert.equal(await page.locator('input[name="connection-purpose"]:checked').count(),1);
  }
  await page.getByRole('radio',{name:'Dating',exact:true}).focus(); await page.keyboard.press('ArrowDown');
  assert.equal(await page.getByRole('radio',{name:'Long-term relationship',exact:true}).isChecked(),true);
  await page.getByRole('radio',{name:'Dating',exact:true}).check(); await next('boundaries');
  assert.deepEqual((await request('member','/api/v1/journey')).data.purposes.selected,['dating']);
  await page.goto(base+'/setup/purposes'); await page.getByRole('radio',{name:'Dating',exact:true}).waitFor();
  assert.equal(await page.getByRole('radio',{name:'Dating',exact:true}).isChecked(),true);
  assert.equal(await page.locator('input[name="connection-purpose"]:checked').count(),1);
  await next('boundaries'); await page.getByRole('button',{name:'Everyone',exact:true}).click(); await next('interests');
  await page.getByRole('button',{name:'Books',exact:true}).click();await next('personality');await next('communication');await next('education_work');await next('lifestyle');await next('preferences');await next('location');await next('privacy');
  await page.getByLabel('Share interests',{exact:true}).check();await next('review');await page.getByLabel('I have reviewed my profile and privacy choices').check();await Promise.all([page.waitForResponse(r=>r.url()===api+'/api/v1/journey'&&r.request().method()==='PATCH'&&r.status()===200),page.getByRole('button',{name:'Save changes',exact:true}).click()]);
  }else{await page.goto(base+'/setup/review');await page.locator('.journey-panel h1').waitFor();}
  let state=await request('member','/api/v1/journey');assert.equal(state.published,false);assert.equal(state.data.review.confirmed,true);
  const browsing=await fetch(api+'/api/v1/journey/discovery?purpose=dating',{headers:{Authorization:'Bearer '+identities.member.token}});assert.equal(browsing.status,200);
  await page.getByRole('link',{name:'Discover people',exact:true}).click();await page.waitForURL('**/discover');await page.locator('[data-candidate-id="'+identities.candidate.id+'"]').getByRole('heading',{name:'Mira Test, 31'}).waitFor();await page.goto(base+'/setup/review');await page.locator('.journey-panel h1').waitFor();results.push('Two pending uploads unlock real discovery without awarding verification or publishing unreviewed content');
  const pending=await request('reviewer','/api/v1/reviewer/verifications');
  if(!state.data.identity?.date_of_birth) throw new Error('Identity draft missing');
  const memberQueue=(await request('reviewer','/api/v1/journey/review/queue')).find(r=>r.user_id===identities.member.id);
  if(!memberQueue.verification_id&&!pending.items.some(item=>item.user_id===identities.member.id&&item.verification_type==='id_govt')){await page.goto(base+'/verification');await page.getByRole('button',{name:'Govt ID',exact:true}).click();await page.getByLabel(/Government ID.*Private/).setInputFiles(path.resolve(__dirname,'../test-results/journey/photo.png'));await page.getByRole('button',{name:'Submit government ID',exact:true}).click();await page.getByText(/Government ID saved privately/).waitFor();await page.goto(base+'/setup/review');await page.locator('.journey-panel h1').waitFor();}

  const reviewer=await open('reviewer');await reviewer.page.goto(base+'/review');const panel=reviewer.page.locator(`[data-review-user-id="${identities.member.id}"]`);await panel.getByRole('heading',{name:'Ava Test'}).waitFor();await reviewer.page.getByLabel('Review reason').fill('Reviewed test evidence, photo and adult birth date');
  const governmentEvidence=panel.getByText(/id_govt.*Pending/).locator('..');if(await governmentEvidence.count()){await governmentEvidence.getByRole('button',{name:'Inspect evidence'}).click();await reviewer.page.getByAltText('Private identity evidence').waitFor();await governmentEvidence.getByRole('button',{name:'Approve identity evidence',exact:true}).click();await governmentEvidence.waitFor({state:'detached'});}
  await panel.getByRole('button',{name:'Approve photo',exact:true}).click();await panel.getByRole('button',{name:'Approve photo',exact:true}).waitFor({state:'visible'});await panel.getByLabel(/I checked the approved government ID/).check();await panel.getByRole('button',{name:'Approve adult profile & content',exact:true}).click();await panel.getByText(/Content: approved.*Safety: clear/).waitFor();await reviewer.c.close();
  await page.getByRole('button',{name:'Refresh review status'}).click();await page.getByRole('button',{name:'Publish my profile'}).click();await page.waitForURL('**/discover');await page.getByRole('button',{name:'Dating',exact:true}).click();await page.locator(`[data-candidate-id="${identities.candidate.id}"]`).getByRole('heading',{name:'Mira Test, 31'}).waitFor();results.push('Real UI onboarding, ID review, photo moderation, adult assurance and publication');
  await page.locator(`[data-candidate-id="${identities.candidate.id}"]`).getByRole('link',{name:/Connect/}).click();page.once('dialog',d=>d.accept());await page.getByRole('button',{name:'Send connection request'}).click();await page.getByText(/Request sent/).waitFor();let requests=await request('candidate','/api/v1/journey/connections');assert.equal(requests[0].status,'pending');assert.equal(requests[0].chat_id,null);
  const candidate=await open('candidate');await candidate.page.goto(base+'/matches');await candidate.page.getByRole('button',{name:'Accept',exact:true}).click();await candidate.page.getByRole('button',{name:'Connected',exact:true}).click();await candidate.page.getByRole('link',{name:'Chat',exact:true}).waitFor();const accepted=(await request('member','/api/v1/journey/connections'))[0];assert.ok(accepted.chat_id);results.push('Bilateral purpose acceptance creates one chat; pending request grants no chat');
  await candidate.page.getByRole('link',{name:'Chat',exact:true}).click();await candidate.page.getByLabel('Write a message').fill('Hello from our accepted friendship');await candidate.page.getByRole('button',{name:'Send message',exact:true}).click();await candidate.page.getByRole('log',{name:'Conversation messages'}).getByText('Hello from our accepted friendship',{exact:true}).waitFor();
  await page.goto(base+'/conversations/'+accepted.chat_id);await page.getByRole('log',{name:'Conversation messages'}).getByText('Hello from our accepted friendship',{exact:true}).waitFor();await page.getByLabel('Write a message').fill('Happy to connect with you');await page.getByRole('button',{name:'Send message',exact:true}).click();await candidate.page.getByRole('log',{name:'Conversation messages'}).getByText('Happy to connect with you',{exact:true}).waitFor();results.push('Both members send and receive real chat messages after acceptance');await candidate.c.close();
  await page.goto(base+`/discover/${identities.super_candidate.id}?purpose=dating`);await page.getByRole('button',{name:'Super Like and send a first message'}).waitFor();page.once('dialog',d=>d.accept());await page.getByRole('button',{name:'Super Like and send a first message'}).click();await page.waitForURL('**/conversations/*');await page.getByLabel('Write a message').fill('A Super Like opening hello');await page.getByRole('button',{name:'Send message',exact:true}).click();await page.getByRole('log',{name:'Conversation messages'}).getByText('A Super Like opening hello',{exact:true}).waitFor();await page.getByText('Conversation is read-only',{exact:true}).waitFor();
  const superRecipient=await open('super_candidate');await superRecipient.page.goto(base+'/matches');await superRecipient.page.getByRole('link',{name:'View message',exact:true}).click();await superRecipient.page.getByRole('log',{name:'Conversation messages'}).getByText('A Super Like opening hello',{exact:true}).waitFor();await superRecipient.page.getByText('Conversation is read-only',{exact:true}).waitFor();await superRecipient.page.goto(base+'/matches');await superRecipient.page.getByRole('button',{name:'Accept',exact:true}).click();await superRecipient.page.getByRole('button',{name:'Connected',exact:true}).click();await superRecipient.page.getByRole('link',{name:'Chat',exact:true}).click();await superRecipient.page.getByLabel('Write a message').fill('Accepted your Super Like');await superRecipient.page.getByRole('button',{name:'Send message',exact:true}).click();await superRecipient.page.getByRole('log',{name:'Conversation messages'}).getByText('Accepted your Super Like',{exact:true}).waitFor();await superRecipient.c.close();results.push('Woman Super Like permits one opening text; recipient reads and accepts before replying');
  await page.goto(base+'/profile');await page.getByRole('heading',{name:'My profile',exact:true}).waitFor();await page.screenshot({path:path.join(artifacts,'profile-390.png'),fullPage:true});
  for(const theme of (process.env.JOURNEY_E2E_FLOW_ONLY === '1' ? [] : ['genz','zillenial','millennial'])){
   state=await request('member','/api/v1/journey');await request('member','/api/v1/journey','PATCH',{request_id:crypto.randomUUID().replaceAll('-',''),revision:state.revision,section:'welcome',value:{theme},complete:true});
   for(const width of [320,375,390,430,768,1024,1440]){console.log('Responsive',theme,width);
    await page.setViewportSize({width,height:844});
    for(const route of [...state.steps.map(step=>'/setup/'+step),'/profile','/discover','/matches','/review']){
     if(route==='/review')continue;
     await page.goto(base+route);await page.locator('.journey-panel h1,.journey-content h1').first().waitFor();
     const sizes=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,overflows:[...document.querySelectorAll('.journey-panel,.journey-content,.journey-field input,.journey-field select')].filter(el=>el.scrollWidth>el.clientWidth+2).map(el=>el.className)}));
     assert.ok(sizes.document<=width+1,`${theme} ${width} ${route} horizontal document overflow ${JSON.stringify(sizes)}`);
     if(width===390&&route==='/setup/purposes')await page.screenshot({path:path.join(artifacts,theme+'-purposes-390.png'),fullPage:true});
     results.push({theme,width,route,noHorizontalScroll:true});
    }
   }
  }
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(artifacts,'results.json'),JSON.stringify({results,pageErrors:errors},null,2));console.log(JSON.stringify({passed:results.length,pageErrors:errors,artifacts}));
 }catch(e){if(typeof page!=='undefined'){console.log('FAILURE PAGE',page.url(),(await page.locator('body').innerText()).slice(-3500));await page.screenshot({path:path.join(artifacts,'failure.png'),fullPage:true})}throw e}finally{await context?.close();await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

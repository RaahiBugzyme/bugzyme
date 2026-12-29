const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MAIBEE_UI_TEST_BASE || 'http://127.0.0.1:4192';
const out = path.resolve(process.env.MOBILE_AUDIT_DIR || 'test-results/mobile-ui'); fs.mkdirSync(out, { recursive:true });
const photo = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500"><rect width="400" height="500" fill="#624080"/></svg>');
const longName = 'Alexandria Verylongfamilyname';
const partner = { id:2, username:'partner', full_name:longName, is_online:true, photo_url:photo, photos:[photo], bio:'A relaxed introduction about books and travel.' };
const message = { id:7, chat_id:9, sender_id:2, content:'LongMessageWithoutSpaces'.repeat(8), created_at:'2026-12-28T10:00:00Z', message_type:'text', reactions:[], reaction_revision:0 };
const match = { id:3, chat_id:9, matched_user:partner, photos:[photo], is_active:true, city:'Thiruvananthapuram', era:'genz', matched_at:'2026-12-28T10:00:00Z' };
const profile = { id:1, user_id:1, full_name:longName, date_of_birth:'1995-01-01', gender:'female', city:'Thiruvananthapuram', era:'genz', bio:'A little about me.', photos:[{ id:1, photo_url:photo, is_primary:true, display_order:1 }], interests:['Books'], verification_status:'pending', is_face_verified:false, is_id_verified:false, match_era_preference:'any', target_gender_preference:'any' };
const setup = ['welcome','identity','photos','introduction','purposes','boundaries','interests','personality','communication','lifestyle','preferences','location','privacy','review'];
const routes = ['/', '/login','/register','/forgot-password','/reset-password','/onboarding/era','/setup/age','/setup/verification',...setup.map(s=>'/setup/'+s),'/discover','/discover/2?purpose=dating&priority=1','/matches','/conversations','/conversations/9','/matches/3/details','/profile','/settings','/community','/privacy','/help','/review'];
(async()=>{
  const browser = await chromium.launch({ channel:'msedge', headless:true });
  const results=[];
  try {
    const scenarios = process.env.MOBILE_QUICK === '1' ? [{ theme:'genz', width:320 },{ theme:'genz', width:390 }] : ['genz','zillenial','millennial'].flatMap(theme=>(theme==='genz'?[320,390,430,768,1280]:[390]).map(width=>({theme,width})));
    for (const { theme,width } of scenarios) {
      const context = await browser.newContext({ viewport:{ width,height:process.env.MOBILE_LANDSCAPE === '1' ? 430 : 844 }, reducedMotion:'reduce' });
      await context.addInitScript(theme=>{
        localStorage.setItem('raahi.authToken.v1','mock-only'); localStorage.setItem('raahiGenerationTheme.v1',theme);
        window.WebSocket=class {static OPEN=1; readyState=1; constructor(){setTimeout(()=>this.onopen?.(),10)} send(){} close(){this.readyState=3}};
      },theme);
      const candidate={user_id:2,name:longName,age:31,photos:[photo,photo],photo_url:photo,bio:'A relaxed introduction about books and travel.',prompt:'What are you reading?',shared_interests:['books'],interests:['books'],languages:['en'],availability:['evenings'],city:'Thiruvananthapuram',purpose:'dating',priority:1,reason:'Shared interests',review_pending:true,verification_status:'pending',photo_review_status:'pending'};
      const journey={revision:1,review_on_hold:true,published:true,paused:false,can_publish:true,auto_publish_ready:true,can_discover:true,government_id_required:false,eligibility_message:null,safety_state:'pending',content_status:'pending',is_reviewer:true,completed:setup,steps:setup,next_step:'review',needs_theme:false,cities:[{id:'1',label:'Thiruvananthapuram, India'}],catalogs:{dating:[]},upload_requirements:{categories:['face','government'],count:2,required:2,ready:true},photos:[1,2,3,4].map(id=>({id,url: id % 2 ? photo+'#'+id : photo.replace('height%3D%22500%22', 'height%3D%22250%22')+'#'+id,primary:id===1,status:'pending',reason:null})),data:{welcome:{theme},identity:{display_name:longName,date_of_birth:'1995-01-01',gender:'female'},photos:{},introduction:{bio:'A little about me.',languages:['en'],prompt:'Tell me about your favourite book.'},purposes:{selected:['dating']},boundaries:{romantic_genders:['everyone']},interests:{interests:['books','music']},personality:{},communication:{},lifestyle:{profession:'Software Engineer',education:'Bachelors',work:'Platform Lead',company:'Example Company',institute:'Example Institute'},preferences:{criteria:{},discovery:{mode:'global'},by_intent:{}},location:{city_id:'1'},privacy:{discoverable:true},review:{confirmed:true}}};
      if(process.env.PROFILE_SHARED_TEST==='1'){journey.content_status='approved';journey.data.privacy.share_profession=true;}
      await context.route('**/*',async route=>{
        const url=new URL(route.request().url()),p=url.pathname;
        if(url.origin===base&&!p.startsWith('/api/')&&!['/me','/health','/chats'].includes(p)&&!p.startsWith('/messages/')) {
          if(!base.startsWith('http://127.0.0.1:'))return route.continue();
          const root=path.resolve('dist'), asset=path.resolve(root,'.'+p);
          return route.fulfill({path:asset.startsWith(root+path.sep)&&fs.existsSync(asset)&&fs.statSync(asset).isFile()?asset:path.join(root,'index.html')});
        }
        let body={};
        if(p==='/me')body={id:1,username:'member',full_name:longName,email:'member@example.test',activity_status_enabled:true,ai_provider_processing_enabled:false};
        else if(p==='/health')body={status:'ok'};
        else if(p==='/api/v1/auth/google/url')body={enabled:false};
        else if(p==='/api/v1/auth/capabilities')body={email:true,sms_login:false,sms_registration:false};
        else if(p==='/api/v1/profile/me')body={...profile,era:theme};
        else if(p==='/api/v1/journey')body=journey;
        else if(p==='/api/v1/journey/discovery'||p==='/api/v1/journey/discovery/search')body={profiles:[candidate],next_cursor:null};
        else if(p==='/api/v1/journey/profiles/2')body=candidate;
        else if(p==='/api/v1/journey/notifications')body={requests:[],reminders:[]};
        else if(p==='/api/v1/journey/connections')body=[{id:1,candidate_id:2,name:longName,purpose:'dating',status:'accepted',incoming:true,chat_id:9,updated_at:'2026-12-28T10:00:00Z'}];
        else if(p==='/api/v1/journey/review/queue')body=[{user_id:2,revision:1,name:longName,date_of_birth:'1995-01-01',bio:'An introduction waiting for review.',photos:[{id:2,url:photo,status:'pending'}],safety_state:'pending',content_status:'pending'}];
        else if(p==='/api/v1/reviewer/verifications')body={items:[]};
        else if(p==='/api/v1/verification/status')body={verification_available:true,verifications:[{id:1,verification_type:'face',status:'pending'},{id:2,verification_type:'id_govt',status:'pending'}],current_status:'pending'};
        else if(p==='/chats')body=[{chat_id:9,can_message:true,user:partner,last_message:message,unread_count:1}];
        else if(p.startsWith('/messages/'))body=[message,{...message,id:8,sender_id:1,reply_to_id:7}];
        else if(p==='/api/v1/matches')body={matches:[match],total:1,has_more:false};
        else if(p==='/api/v1/matches/3')body=match;
        else if(p==='/api/v1/communities')body=[{key:'books',name:'Books and conversations',joined:true}];
        else if(p.endsWith('/posts'))body=[{id:1,user_id:2,name:longName,body:'What are you reading?'}];
        else if(p.includes('blocked')||p.endsWith('/games')||p.includes('reminders'))body=[];
        return route.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:JSON.stringify(body)});
      });
      const page=await context.newPage(); let errors=[]; page.on('pageerror',error=>errors.push(error.message));
      for (const route of (process.env.PROFILE_GALLERY_TEST === '1' ? ['/profile', '/discover/2?purpose=dating&priority=1'] : process.env.MOBILE_ROUTE ? routes.filter(route=>route===process.env.MOBILE_ROUTE) : routes)) {
        errors=[];
        await page.goto(base+route,{waitUntil:'domcontentloaded'});
        await page.waitForTimeout(160);
        if (process.env.PROFILE_GALLERY_TEST === '1') {
          if (route === '/profile') {
            await page.getByRole('heading', {name:'Your photos', exact:true}).waitFor();
            assert.equal(await page.locator('.journey-profile-gallery img').count(), 4);
            await page.getByRole('button', {name:'Preview my profile', exact:true}).click();
            await page.getByRole('region', {name:'Public profile preview'}).waitFor();
            assert.equal(await page.locator('.journey-profile-gallery img').count(), 4);
            const content = await page.locator('.journey-profile-details').innerText();
            assert.equal(content.includes('Software Engineer'), process.env.PROFILE_SHARED_TEST === '1', 'Profession follows share consent');
            assert.equal(content.includes('A little about me.'), process.env.PROFILE_SHARED_TEST === '1', 'Introduction follows public moderation visibility');
            assert.ok(!content.includes('Your introduction will appear here'));
            assert.equal(await page.locator('.journey-profile-details p:empty, .journey-profile-details blockquote:empty').count(), 0);
          }
          await page.locator('.journey-profile-gallery img').first().waitFor();
          const images = await page.locator('.journey-profile-gallery img').evaluateAll(images => images.map(img => ({width:img.clientWidth,height:img.clientHeight,naturalWidth:img.naturalWidth,naturalHeight:img.naturalHeight,fit:getComputedStyle(img).objectFit})));
          for (const img of images) { assert.equal(img.fit, 'contain'); assert.ok(img.naturalWidth > 0); assert.ok(Math.abs(img.width/img.height-img.naturalWidth/img.naturalHeight)<0.02, 'Photo preserves its original ratio'); }
          await page.screenshot({path:path.join(out,`profile-${width}-${theme}-${route==='/profile'?'preview':'public'}.png`),fullPage:true});
        }
        const issues=await page.evaluate(()=>{
          const issues=[];
          if(document.documentElement.scrollWidth>innerWidth+2)issues.push({kind:'page-overflow',width:document.documentElement.scrollWidth});
          for(const el of document.querySelectorAll('button,input,select,textarea,a,summary')){
            if(!el.checkVisibility()||el.closest('[aria-hidden="true"]'))continue;
            const r=el.getBoundingClientRect(),s=getComputedStyle(el);
            if(!r.width||!r.height||s.visibility==='hidden'||s.display==='none')continue;
            if(r.left < -2||r.right>innerWidth+2)issues.push({kind:'outside-viewport',tag:el.tagName,css:String(el.className),text:el.textContent?.trim().slice(0,45),left:Math.round(r.left),right:Math.round(r.right)});
            if(el.matches('button,select,input:not([type=checkbox]):not([type=radio]):not([type=file])')&&r.height<43)issues.push({kind:'small-control',tag:el.tagName,css:String(el.className),text:el.textContent?.trim().slice(0,45),height:Math.round(r.height),computedHeight:s.height,ancestors:[el.parentElement,el.parentElement?.parentElement,el.parentElement?.parentElement?.parentElement].filter(Boolean).map(p=>({css:p.className,transform:getComputedStyle(p).transform,zoom:getComputedStyle(p).zoom}))});
            if(innerWidth<=768&&el.matches('input:not([type=checkbox]):not([type=radio]):not([type=file]),select,textarea')&&parseFloat(s.fontSize)<16)issues.push({kind:'small-input-font',css:String(el.className),font:s.fontSize});
          }
          return issues;
        });
        if(errors.length)issues.push({kind:'runtime',errors});
        results.push({theme,width,route,actualPath:new URL(page.url()).pathname,issues});
        fs.writeFileSync(path.join(out,'audit.json'),JSON.stringify(results,null,2));
        if(width===390&&theme==='genz'&&['/discover','/setup/privacy','/setup/review','/conversations/9','/settings'].includes(route))await page.screenshot({path:path.join(out,route.replaceAll('/','-').slice(1)+'.png'),fullPage:true});
      }
      await context.close();
      console.log(JSON.stringify({theme,width,screens:results.filter(r=>r.theme===theme&&r.width===width).length,issues:results.filter(r=>r.theme===theme&&r.width===width).reduce((n,r)=>n+r.issues.length,0)}));
    }
    fs.writeFileSync(path.join(out,'audit.json'),JSON.stringify(results,null,2));
    const failures=results.filter(r=>r.issues.some(i=>['page-overflow','outside-viewport','runtime'].includes(i.kind)));
    console.log(JSON.stringify({totalScreens:results.length,layoutFailures:failures.length}));
    if(results.some(r=>r.issues.length))process.exitCode=1;
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

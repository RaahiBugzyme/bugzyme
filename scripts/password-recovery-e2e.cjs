// UI regression tests. Email HTTP is intercepted; no external messages are sent.
const {chromium}=require('playwright-core');
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../dist');
const server=http.createServer((req,res)=>{let file=path.join(root,new URL(req.url,'http://localhost').pathname);if(!file.startsWith(root)||!fs.existsSync(file)||fs.statSync(file).isDirectory())file=path.join(root,'index.html');res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':file.endsWith('.svg')?'image/svg+xml':'text/html');res.end(fs.readFileSync(file))});
(async()=>{
 await new Promise(resolve=>server.listen(4182,'127.0.0.1',resolve));
 const browser=await chromium.launch({channel:'msedge',headless:true});
const errors=[],calls=[];let failSend=false,healthCalls=0;
 try{
  const page=await browser.newPage({viewport:{width:390,height:844}});page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/health',route=>{healthCalls++;return route.fulfill({status:healthCalls===1?503:200,json:{status:healthCalls===1?'starting':'ok'}})});
  await page.route('**/api/v1/auth/password-reset/**',async route=>{const request=route.request();calls.push({url:request.url(),body:request.postDataJSON()});await route.fulfill({status:failSend?503:200,json:failSend?{detail:'Email service is temporarily unavailable.'}:{success:true,message:'If this email is registered, a code has been sent.'}})});
  await page.goto('http://127.0.0.1:4182/forgot-password');await page.getByLabel('Email address').fill('recovery@example.test');
  failSend=true;await page.getByLabel('Email address').press('Enter');await page.getByRole('alert').getByText('Email service is temporarily unavailable.').waitFor();assert.equal(await page.getByRole('heading',{name:'Forgot your password?'}).count(),1);
  failSend=false;await page.getByLabel('Email address').press('Enter');await page.getByRole('heading',{name:'Enter verification code'}).waitFor();assert.equal(await page.getByText('We sent a 6-digit code',{exact:false}).count(),0);
  await page.getByLabel('6-Digit Code',{exact:true}).fill('123456');await page.getByLabel(/^New Password/).fill('ExampleSecure!9');await page.getByLabel('Confirm New Password',{exact:true}).fill('ExampleSecure!9');await page.getByRole('button',{name:'Reset password',exact:true}).click();await page.getByRole('heading',{name:'Password updated!'}).waitFor();assert.equal(calls.at(-1).body.otp,'123456');
  await page.goto('http://127.0.0.1:4182/forgot-password');await page.getByLabel('Email address').fill('recovery@example.test');await page.getByRole('button',{name:/Password Reset Link/}).click();await page.getByRole('button',{name:'Send password reset link',exact:true}).click();await page.getByRole('heading',{name:'Check your email'}).waitFor();assert.ok(calls.at(-1).url.endsWith('/send-link'));assert.equal(await page.getByText("We've sent a secure password reset link",{exact:false}).count(),0);
  await page.goto('http://127.0.0.1:4182/reset-password?email=recovery%40example.test&token=synthetic-local-test-token');await page.getByLabel(/^New Password/).fill('ExampleSecure!9');await page.getByLabel('Confirm New Password',{exact:true}).fill('ExampleSecure!9');await page.getByRole('button',{name:'Save new password',exact:true}).click();await page.getByRole('heading',{name:/Password (updated|reset)/}).waitFor();assert.ok(calls.at(-1).url.endsWith('/confirm-link'));
  for(const width of [320,390,768]){await page.setViewportSize({width,height:844});await page.goto('http://127.0.0.1:4182/forgot-password');await page.getByLabel('Email address').waitFor();assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
  assert.equal(calls.filter(call=>call.url.endsWith('/send-otp')).length,2);assert.ok(healthCalls>=6);assert.deepEqual(errors,[]);console.log(JSON.stringify({passed:['Cold start retries health without duplicating reset requests','Enter submits recovery','Delivery error stays on email form','OTP reset','Link request','Link reset','Three viewport widths'],browserErrors:errors,externalEmailsSent:0}));
 }finally{await browser.close();server.close()}
})().catch(error=>{console.error(error);server.close();process.exitCode=1});


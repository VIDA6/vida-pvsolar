import {SHARED_CAPABILITIES} from './plans.js';
import {loadPublicPlans} from './api-client.js';
import {authDemo,isDemoSignedIn,selectedPlan,selectPlan,requestDemoCode,verifyDemoCode,googleAuthAvailable,startGoogleAuth} from './auth-api.js';
const safe=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $=s=>document.querySelector(s);let ctx,ticker;
const LOGIN_NOTICES={
  GOOGLE_STATE_INVALID:['Google sign-in expired. Start again.','ورود گوگل منقضی شد. دوباره شروع کنید.'],
  GOOGLE_VERIFICATION_FAILED:['Google did not confirm this sign-in.','گوگل این ورود را تأیید نکرد.'],
  GOOGLE_LINK_REFUSED:['This email is already registered with another sign-in method.','این ایمیل قبلاً با روش دیگری ثبت شده است.'],
  GOOGLE_NOT_CONFIGURED:['Google sign-in is not configured on the server.','ورود با گوگل روی سرور پیکربندی نشده است.'],
  GOOGLE_EMAIL_UNVERIFIED:['The Google account email is not verified.','ایمیل حساب گوگل تأیید نشده است.'],
  GOOGLE_TOKEN_MISSING:['Google did not return a verified identity.','گوگل هویت قابل تأییدی برنگرداند.'],
  GOOGLE_SUBJECT_MISSING:['Google did not return an account id.','شناسه حساب گوگل دریافت نشد.'],
  GOOGLE_CALLBACK_INCOMPLETE:['Google did not return a complete sign-in. Start again.','بازگشت از گوگل کامل نبود. دوباره وارد شوید.'],
  ACCOUNT_DISABLED:['This account is disabled.','این حساب غیرفعال است.'],
  PANEL_DB_UNAVAILABLE:['Sign-in storage is unavailable on the server.','ذخیرهٔ ورود روی سرور در دسترس نیست.'],
  PANEL_SECRET_MISSING:['Sign-in is not configured on the server.','ورود روی سرور پیکربندی نشده است.'],
  EMAIL_DELIVERY_FAILED:['The sign-in email could not be sent.','ایمیل ورود ارسال نشد.'],
  EMAIL_DELIVERY_NOT_CONFIGURED:['Email sign-in is not configured.','ورود با ایمیل پیکربندی نشده است.'],
};
function loginFailureText(error,fallback){const message=error&&error.message?String(error.message).trim():'';if(!message||message.length>300||/internal server error/i.test(message)||message.startsWith('<'))return fallback;return message;}
function showLoginNotice(c){const params=new URLSearchParams(location.search);const fromUrl=params.get('notice')||'';if(/^[A-Z0-9_]{1,40}$/.test(fromUrl))sessionStorage.setItem('vidaLoginNotice',fromUrl);const code=sessionStorage.getItem('vidaLoginNotice')||'';if(!code)return;const box=$('#flow-error');const pair=LOGIN_NOTICES[code];if(box)box.textContent=pair?c.t(pair[0],pair[1]):c.t('Sign-in did not finish.','ورود انجام نشد.');if(fromUrl){params.delete('notice');const query=params.toString();history.replaceState(null,'',location.pathname+(query?'?'+query:'')+location.hash);}}
const text=(pair,c)=>c.t(...pair);
const number=(n,c,dec=0)=>new Intl.NumberFormat(c.lang(),{minimumFractionDigits:dec,maximumFractionDigits:dec}).format(n);
let publicPlans=null;
let planGeneration=0;

function periodDaysFromNote(note){
  const textNote=String(note||'');
  const western=textNote.match(/\d{2,4}/);
  if(western)return Number(western[0]);
  const eastern=textNote.match(/[۰-۹]{2,4}/);
  if(!eastern)return null;
  const digits=eastern[0].replace(/[۰-۹]/g,ch=>String('۰۱۲۳۴۵۶۷۸۹'.indexOf(ch)));
  const value=Number(digits);
  return Number.isInteger(value)?value:null;
}
export function normalizePublicPlans(data){
  const rows=Array.isArray(data?.plans)?data.plans:null;
  if(!rows||!rows.length)throw new Error('PLAN_CATALOG_EMPTY');
  const plans=rows.filter(plan=>plan&&plan.key&&plan.visible_in_vida_ai_ui!==false);
  if(!plans.length)throw new Error('PLAN_CATALOG_EMPTY');
  return plans.map(plan=>{
    const price=Number(plan.price_usd??plan.price_eur);
    const quota=Number(plan.quota_limit);
    const duration=plan.duration_days==null?null:Number(plan.duration_days);
    if(!Number.isFinite(price)||price<0)throw new Error('PLAN_PRICE_INVALID');
    if(!Number.isInteger(quota)||quota<0)throw new Error('PLAN_QUOTA_INVALID');
    if(duration!=null&&(!Number.isInteger(duration)||duration<0))throw new Error('PLAN_DURATION_INVALID');
    return {...plan,price_usd:price,quota_limit:quota,duration_days:duration,lifetime:plan.lifetime===true||duration==null};
  });
}
function planTitle(plan,c){return safe(c.lang()==='fa'?(plan.name_fa||plan.name||plan.key):(plan.name||plan.name_fa||plan.key));}
function priceText(plan,c){
  const digits=Math.round(plan.price_usd*100)%100===0?0:2;
  return `<span dir="ltr">${number(plan.price_usd,c,digits)}</span> ${c.t('USD','دلار')}`;
}
function billingText(plan,c){
  if(plan.lifetime||plan.key==='lifetime'||plan.duration_days==null)return c.t('One-time','یک‌بار');
  if(plan.key==='annual')return c.t('Yearly','سالانه');
  if(plan.key==='monthly')return c.t('Monthly','ماهانه');
  return Number(plan.duration_days)>=300?c.t('Yearly','سالانه'):c.t('Monthly','ماهانه');
}
function accessText(plan,c){
  if(plan.lifetime||plan.duration_days==null)return c.t('No expiry','بدون انقضا');
  const days=number(plan.duration_days,c,0);
  return c.t(`${days} days`,`${days} روز`);
}
function quotaText(plan,c){
  const runs=number(plan.quota_limit,c,0);
  if(plan.lifetime||plan.duration_days==null){
    const days=periodDaysFromNote(plan.fair_use_note);
    if(!days)return c.t(`${runs} runs`,`${runs} اجرا`);
    const dayText=number(days,c,0);
    return c.t(`${runs} runs per ${dayText}-day period`,`${runs} اجرا در هر دورهٔ ${dayText}روزه`);
  }
  return c.t(`${runs} runs in the subscription period`,`${runs} اجرا در دورهٔ اشتراک`);
}
function resetText(plan,c){
  if(plan.lifetime||plan.duration_days==null){
    const days=periodDaysFromNote(plan.fair_use_note);
    if(!days)return safe(plan.fair_use_note||'');
    const dayText=number(days,c,0);
    return c.t(`Every ${dayText} days`,`هر ${dayText} روز`);
  }
  return c.t('On subscription renewal','با تمدید اشتراک');
}
function lifetimeNote(plan,c){
  if(!(plan.lifetime||plan.duration_days==null))return '';
  const days=periodDaysFromNote(plan.fair_use_note);
  const runs=number(plan.quota_limit,c,0);
  if(!days)return safe(plan.fair_use_note||'');
  const dayText=number(days,c,0);
  return c.t(`Access does not expire, and the quota of ${runs} tool runs renews every ${dayText} days.`,`دسترسی بدون انقضا است و سهمیهٔ ${runs} اجرای ابزار، هر ${dayText} روز تجدید می‌شود.`);
}
function selectedPlanLabel(c){
  const id=selectedPlan();
  const plan=(publicPlans||[]).find(item=>item.key===id);
  return plan?planTitle(plan,c):safe(id);
}
function sharedCapabilities(c){
  return `<div class="shared-capabilities"><h3>${c.t('Shared by all three plans','امکانات مشترک هر سه پلن')}</h3><ul>${SHARED_CAPABILITIES.map(item=>`<li><span aria-hidden="true">✓</span>${text(item,c)}</li>`).join('')}</ul></div>`;
}
function comparisonTable(plans,c){
  const head=`<tr><th>${c.t('Detail','مشخصات')}</th>${plans.map(plan=>`<th>${planTitle(plan,c)}</th>`).join('')}</tr>`;
  const rows=[
    [c.t('Subscription price','قیمت اشتراک'),plan=>priceText(plan,c)],
    [c.t('Billing period','دورهٔ پرداخت'),plan=>billingText(plan,c)],
    [c.t('Access length','مدت دسترسی'),plan=>accessText(plan,c)],
    [c.t('Calculation-tool quota','سهمیهٔ اجرای ابزار محاسباتی'),plan=>quotaText(plan,c)],
    [c.t('Quota renewal','تجدید سهمیه'),plan=>resetText(plan,c)]
  ];
  const body=rows.map(([label,cell])=>`<tr><td>${label}</td>${plans.map(plan=>`<td>${cell(plan)}</td>`).join('')}</tr>`).join('');
  return `<table><thead>${head}</thead><tbody>${body}</tbody></table>`;
}
function planCard(plan,c){
  return `<article class="cap tilt plan-card ${plan.key==='lifetime'?'featured lifetime':''}"><div class="plan-top"><span class="eyebrow">${planTitle(plan,c)}</span></div><div class="price">${priceText(plan,c)} <small>/ ${billingText(plan,c)}</small></div><ul class="plan-facts"><li><span>${c.t('Access length','مدت دسترسی')}</span><b>${accessText(plan,c)}</b></li><li><span>${c.t('Calculation-tool quota','سهمیهٔ اجرای ابزار محاسباتی')}</span><b>${quotaText(plan,c)}</b></li><li><span>${c.t('Quota renewal','تجدید سهمیه')}</span><b>${resetText(plan,c)}</b></li></ul><button class="${plan.key==='lifetime'?'primary':''}" data-choose-plan="${safe(plan.key)}">${c.t('Choose this plan','انتخاب این پلن')} ↗</button></article>`;
}
export function planCatalogHtml(plans,c){
  const life=plans.find(plan=>plan.lifetime||plan.duration_days==null);
  const lifeHtml=life?`<p class="pricing-disclaimer">${lifetimeNote(life,c)}</p>`:'';
  return `<div class="grid">${plans.map(plan=>planCard(plan,c)).join('')}</div><div class="comparison"><h3>${c.t('Compare the plans','پلن‌ها را مقایسه کنید')}</h3><p>${c.t('Shared capabilities, with different access length and tool-run quota.','امکانات مشترک، با مدت دسترسی و سهمیهٔ اجرای ابزار متفاوت.')}</p>${sharedCapabilities(c)}<div class="table-scroll">${comparisonTable(plans,c)}</div><p class="pricing-disclaimer">${c.t('Quota is consumed when a calculation tool runs. Chat without a tool run does not use this quota.','سهمیه هنگام اجرای ابزار محاسباتی مصرف می‌شود. گفتگوی بدون اجرای ابزار از این سهمیه کم نمی‌کند.')}</p>${lifeHtml}</div>`;
}
function planStatusHtml(c,kind){
  if(kind==='loading')return `<p class="pricing-disclaimer" role="status">${c.t('Loading plan settings…','در حال دریافت تنظیمات پلن‌ها…')}</p>`;
  return `<div class="plan-catalog-error" role="alert"><p>${c.t('Plan settings could not be loaded. Prices and quotas stay hidden until the public catalog responds.','تنظیمات پلن‌ها دریافت نشد. تا پاسخ کاتالوگ عمومی، قیمت و سهمیه نمایش داده نمی‌شود.')}</p><button type="button" data-reload-plans>${c.t('Try again','تلاش مجدد')}</button></div>`;
}
async function ensurePlans(fresh=false){
  if(publicPlans&&!fresh)return publicPlans;
  const plans=normalizePublicPlans(await loadPublicPlans());
  publicPlans=plans;
  return plans;
}
function bindPlanRetry(root,c){
  root.querySelector('[data-reload-plans]')?.addEventListener('click',()=>{
    const token=++planGeneration;
    refreshPlanSurfaces(c,token,true);
  });
}
async function refreshPlanSurfaces(c,token,fresh=false){
  const catalog=document.getElementById('plan-catalog');
  const checkout=document.getElementById('checkout-catalog');
  if(catalog)catalog.innerHTML=planStatusHtml(c,'loading');
  try{
    const plans=await ensurePlans(fresh);
    if(token!==planGeneration)return;
    if(catalog?.isConnected)catalog.innerHTML=planCatalogHtml(plans,c);
    if(checkout?.isConnected)checkout.innerHTML=checkoutBody(c,plans);
    const selected=document.querySelector('.selected-plan');
    if(selected&&selectedPlan())selected.textContent=`${c.t('Selected plan','پلن انتخاب‌شده')}: ${selectedPlanLabel(c)}`;
  }catch{
    if(token!==planGeneration)return;
    if(fresh)publicPlans=null;
    if(catalog?.isConnected){catalog.innerHTML=planStatusHtml(c,'error');bindPlanRetry(catalog,c);}
    if(checkout?.isConnected){checkout.innerHTML=planStatusHtml(c,'error');bindPlanRetry(checkout,c);}
  }
}
export function pricingSection(c){
  return `<section class="section pricing" id="pricing"><div class="section-title"><div><div class="eyebrow">04 / ${c.t('MEMBERSHIP','اشتراک')}</div><h2>${c.t('Build your next energy idea.','ایده بعدی انرژی را بسازید.')}</h2></div><p>${c.t('Three subscription plans. Live payment stays disabled until merchant credentials are configured.','سه پلن اشتراک. پرداخت واقعی تا تنظیم اطلاعات درگاه غیرفعال می‌ماند.')}</p></div><div id="plan-catalog">${planStatusHtml(c,'loading')}</div></section>`;
}
function checkoutBody(c,plans){
  const plan=plans.find(item=>item.key===selectedPlan());
  const intro=`<div class="eyebrow">${c.t('CHECKOUT','پرداخت')}</div><h1>${c.t('Your next chapter of engineering.','فصل بعدی مهندسی شما.')}</h1><span class="demo-tag">${c.t('PAYMENT NOT ACTIVATED YET','پرداخت هنوز فعال نشده')}</span>`;
  if(!plan)return `${intro}<div class="empty-checkout"><h2>${c.t('Choose your plan first.','ابتدا پلن خود را انتخاب کنید.')}</h2><p>${c.t('Compare the three plans to continue.','برای ادامه، سه پلن را مقایسه کنید.')}</p><button class="primary" data-route="pricing">${c.t('View plans','مشاهده پلن‌ها')} ↗</button></div>`;
  return `${intro}<div class="checkout-grid"><section class="checkout-details"><span class="eyebrow">${planTitle(plan,c)}</span><ul class="plan-facts"><li><span>${c.t('Billing period','دورهٔ پرداخت')}</span><b>${billingText(plan,c)}</b></li><li><span>${c.t('Access length','مدت دسترسی')}</span><b>${accessText(plan,c)}</b></li><li><span>${c.t('Calculation-tool quota','سهمیهٔ اجرای ابزار محاسباتی')}</span><b>${quotaText(plan,c)}</b></li><li><span>${c.t('Quota renewal','تجدید سهمیه')}</span><b>${resetText(plan,c)}</b></li></ul><button data-route="pricing">← ${c.t('Change plan','تغییر پلن')}</button></section><aside class="order-summary"><div class="eyebrow">${c.t('ORDER SUMMARY','خلاصه سفارش')}</div><h2>${planTitle(plan,c)}</h2><div class="price">${priceText(plan,c)}</div><hr><div class="summary-row"><span>${c.t('Billing period','دورهٔ پرداخت')}</span><b>${billingText(plan,c)}</b></div><p>${c.t('No charge is taken while payment mode is disabled.','تا غیرفعال بودن حالت پرداخت، مبلغی دریافت نمی‌شود.')}</p><button class="primary full" data-flow-action="payment">${c.t('Continue to payment','ادامه به پرداخت')} ↗</button><button class="full" data-route="dashboard">${c.t('Open workspace','ورود به محیط کار')}</button></aside></div>`;
}
function authTitle(kind,verify,c){return verify?c.t('Verify Your Email','تأیید ایمیل'):kind==='signup'?c.t('Create Your VIDA AI Account','حساب VIDA AI خود را بسازید'):kind==='recover-access'?c.t('Recover Your Access','بازیابی دسترسی'):c.t('Welcome Back','خوش آمدید');}
function detailsFields(kind,c){return `${kind==='signup'?`<label for="full-name">${c.t('Full name','نام و نام خانوادگی')}</label><input id="full-name" autocomplete="name" value="${safe(authDemo.name)}" aria-describedby="name-error"><span class="error" id="name-error"></span>`:''}<label for="auth-email">${c.t('Email address','آدرس ایمیل')}</label><input id="auth-email" type="email" dir="ltr" autocomplete="email" placeholder="you@example.com" value="${safe(authDemo.email)}" aria-describedby="email-error"><span class="error" id="email-error"></span>${kind==='signup'?`<div class="form-columns"><div><label for="country">${c.t('Country','کشور')}</label><select id="country" aria-describedby="country-error"><option value="">${c.t('Select country','انتخاب کشور')}</option>${[['IR','Iran','ایران'],['DK','Denmark','دانمارک'],['NL','Netherlands','هلند'],['FR','France','فرانسه'],['DE','Germany','آلمان'],['GB','United Kingdom','بریتانیا'],['US','United States','ایالات متحده'],['AE','United Arab Emirates','امارات'],['OTHER','Other','سایر']].map(([id,en,fa])=>`<option value="${id}" ${id===authDemo.country?'selected':''}>${c.t(en,fa)}</option>`).join('')}</select><span class="error" id="country-error"></span></div><div><label for="preferred-language">${c.t('Preferred language','زبان ترجیحی')}</label><select id="preferred-language"><option value="en" ${authDemo.language==='en'?'selected':''}>English</option><option value="fa" ${authDemo.language==='fa'?'selected':''}>فارسی</option></select></div></div>`:''}<button class="primary full" type="submit">${kind==='signup'?c.t('Create account','ایجاد حساب کاربری'):kind==='recover-access'?c.t('Continue','ادامه'):c.t('Continue with email','ادامه با ایمیل')} ↗</button>${kind!=='recover-access'?`<div class="divider">${c.t('or continue with','یا ادامه با')}</div><button type="button" class="full google-demo" data-flow-action="google"><b>G</b> ${c.t('Continue with Google','ادامه با گوگل')}</button><p class="auth-links">${kind==='signup'?c.t('Already have an account?','قبلاً ثبت‌نام کرده‌اید؟'):c.t("Don't have an account?",'حساب کاربری ندارید؟')} <button type="button" class="iconbtn" data-auth-route="${kind==='signup'?'login':'signup'}">${kind==='signup'?c.t('Log in','ورود'):c.t('Sign Up','ثبت‌نام')}</button></p><button type="button" class="auth-link" data-auth-route="recover-access">${c.t('Recover access','بازیابی دسترسی')}</button>`:`<button type="button" class="auth-link" data-auth-route="login">${c.t('Back to login','بازگشت به ورود')}</button>`}`;}
function verifyFields(c){return `<p class="verify-email" dir="ltr">${safe(authDemo.email||c.t('No email selected','ایمیل انتخاب نشده'))}</p><p class="demo-code">${c.t('Enter the 6-digit code sent to your email.','کد شش‌رقمی ارسال‌شده به ایمیل را وارد کنید.')}</p><label id="otp-label">${c.t('Six-digit verification code','کد تأیید شش‌رقمی')}</label><div class="otp-boxes" role="group" aria-labelledby="otp-label" dir="ltr">${Array.from({length:6},(_,i)=>`<input class="otp-digit" inputmode="numeric" maxlength="1" pattern="[0-9]" autocomplete="${i===0?'one-time-code':'off'}" aria-label="${c.t('Digit','رقم')} ${i+1}" data-digit="${i}">`).join('')}</div><button type="submit" class="primary full">${c.t('Verify & continue','تأیید و ادامه')} ↗</button><div class="verify-tools"><span id="resend-count" aria-live="off"></span><button type="button" data-flow-action="resend" id="resend-code">${c.t('Resend code','ارسال مجدد کد')}</button></div><button type="button" class="auth-link" data-flow-action="change-email">${c.t('Change email','تغییر ایمیل')}</button>`;}
function authContent(kind,c){if(kind==='verify-email'&&!authDemo.email)return `<div class="auth-stage"><span class="demo-tag">${c.t('EMAIL VERIFICATION','تأیید ایمیل')}</span><h1>${c.t('Start with your email','ابتدا ایمیل خود را وارد کنید')}</h1><p>${c.t('There is no pending email verification. Enter your email on the login page to continue.','درخواستی برای تأیید ایمیل وجود ندارد. ابتدا در صفحه ورود ایمیل خود را وارد کنید.')}</p><button class="primary full" data-auth-route="login">${c.t('Back to Login','بازگشت به ورود')} ↗</button><button class="auth-link" data-auth-route="signup">${c.t('Create an account','ایجاد حساب')}</button></div>`;const verify=authDemo.step==='verify'||kind==='verify-email';return `<div class="auth-stage reveal"><div class="auth-progress"><span class="${verify?'':'active'}">01 ${c.t('Your details','اطلاعات شما')}</span><i></i><span class="${verify?'active':''}">02 ${c.t('Verification','تأیید')}</span></div><h1>${authTitle(kind,verify,c)}</h1><p>${verify?c.t('Enter the 6-digit verification code sent to your email.','کد تأیید شش‌رقمی ایمیل خود را وارد کنید.'):kind==='recover-access'?c.t('Enter your email address to receive a new sign-in code.','ایمیل خود را برای دریافت کد ورود جدید وارد کنید.'):kind==='signup'?c.t('Join the next generation of engineering intelligence.','به نسل تازه هوشمندی مهندسی بپیوندید.'):c.t('Sign in to continue your engineering journey.','برای ادامه مسیر مهندسی خود وارد شوید.')}</p><span class="demo-tag">${c.t('SECURE EMAIL OTP','ورود امن با کد ایمیل')}</span>${selectedPlan()?`<div class="selected-plan">${c.t('Selected plan','پلن انتخاب‌شده')}: ${selectedPlanLabel(c)}</div>`:''}<form id="flow-auth-form" novalidate>${verify?verifyFields(c):detailsFields(kind,c)}<p class="error" id="flow-error" role="alert"></p></form><p class="auth-footnote">${c.t('OTP appears only after you submit a valid email.','کادر OTP فقط پس از ارسال ایمیل معتبر نمایش داده می‌شود.')}</p><a href="/" data-route="home" class="auth-link">← ${c.t('Back to home','بازگشت به خانه')}</a></div>`;}
export function authPage(kind,c){if(kind==='verify-email')authDemo.step='verify';else{authDemo.step='details';authDemo.flow=kind;}return `${c.header()}<main class="login-layout"><section class="login-art"><div class="eyebrow">${c.t('INTELLIGENCE FOR A BETTER ENERGY FUTURE','هوشمندی برای آینده بهتر انرژی')}</div>${c.scene().replace('class="engineering-viewport"','class="engineering-viewport network-mode"').replace('class="selected" data-view="plant"','data-view="plant"').replace('data-view="network"','class="selected" data-view="network"')}<h2>${c.t('Complex systems.<br>Clearer possibilities.','سیستم‌های پیچیده.<br>مسیرهای روشن‌تر.')}</h2><p>${c.t('A dedicated workspace for your next engineering idea.','محیطی اختصاصی برای ایده مهندسی بعدی شما.')}</p></section><section class="login-form"><div class="form-card auth-card">${c.brand()}<div id="auth-content">${authContent(kind,c)}</div></div></section></main>`;}
async function swapAuth(kind,c,route){const host=$('#auth-content');if(!host)return;const animate=!document.body.classList.contains('motion-off')&&!matchMedia('(prefers-reduced-motion: reduce)').matches;host.style.height=host.getBoundingClientRect().height+'px';if(animate){host.classList.add('auth-leaving');await new Promise(r=>setTimeout(r,130));}if(!document.contains(host))return;if(route)history.pushState(null,'',route==='pricing'?'/vida-ui/pricing':'/'+route);host.innerHTML=authContent(kind,c);host.classList.remove('auth-leaving');host.style.height=host.firstElementChild.getBoundingClientRect().height+'px';bindAuthForm(kind,c);host.querySelector('input')?.focus({preventScroll:true});setTimeout(()=>{if(document.contains(host))host.style.height='';},animate?300:0);}
function setLoading(btn,label){btn.disabled=true;btn.textContent=label;}
function bindAuthForm(kind,c){clearInterval(ticker);const form=$('#flow-auth-form');if(!form)return;showLoginNotice(c);form.querySelector('#auth-email')?.addEventListener('input',e=>authDemo.email=e.target.value);form.querySelector('#full-name')?.addEventListener('input',e=>authDemo.name=e.target.value);form.querySelector('#country')?.addEventListener('change',e=>authDemo.country=e.target.value);form.querySelector('#preferred-language')?.addEventListener('change',e=>authDemo.language=e.target.value);const verify=authDemo.step==='verify'||kind==='verify-email';if(verify){const digits=[...form.querySelectorAll('.otp-digit')];const latinDigits=value=>value.replace(/[۰-۹]/g,n=>String('۰۱۲۳۴۵۶۷۸۹'.indexOf(n))).replace(/[٠-٩]/g,n=>String('٠١٢٣٤٥٦٧٨٩'.indexOf(n)));function distribute(value,start=0){const clean=latinDigits(value).replace(/[^0-9]/g,'').slice(0,6-start);[...clean].forEach((ch,i)=>digits[start+i].value=ch);digits[Math.min(5,start+clean.length)]?.focus();}digits.forEach((input,i)=>{input.oninput=()=>{input.value=latinDigits(input.value).replace(/[^0-9]/g,'').slice(-1);if(input.value)digits[i+1]?.focus();};input.onkeydown=e=>{if(e.key==='Backspace'&&!input.value)digits[i-1]?.focus();if(e.key==='ArrowLeft')digits[Math.max(0,i-1)].focus();if(e.key==='ArrowRight')digits[Math.min(5,i+1)].focus();};input.onpaste=e=>{e.preventDefault();distribute(e.clipboardData.getData('text'),i);};});const tick=()=>{const remain=Math.max(0,Math.ceil((authDemo.resendAt-Date.now())/1000));const span=$('#resend-count'),btn=$('#resend-code');if(span)span.textContent=remain?`${c.t('Resend in','ارسال مجدد پس از')} ${number(remain,c)} ${c.t('s','ثانیه')}`:c.t('You can request a new demo code.','می‌توانید کد نمایشی جدید درخواست کنید.');if(btn)btn.disabled=remain>0;};tick();ticker=setInterval(tick,1000);}
form.onsubmit=async e=>{e.preventDefault();sessionStorage.removeItem('vidaLoginNotice');const btn=form.querySelector('[type=submit]');$('#flow-error').textContent='';if(verify){const code=[...form.querySelectorAll('.otp-digit')].map(d=>d.value).join('');if(code.length!==6){$('#flow-error').textContent=c.t('Enter all six digits.','هر شش رقم را وارد کنید.');return;}setLoading(btn,c.t('Verifying…','در حال تأیید…'));const status=await verifyDemoCode(code);if(!document.contains(form))return;if(status!=='success'){$('#flow-error').textContent=status==='expired'?c.t('Code expired. Request a new code.','کد منقضی شده؛ کد جدید درخواست کنید.'):status==='invalid'?c.t('Incorrect verification code.','کد تأیید نادرست است.'):(authDemo.lastError||c.t('Sign-in did not finish.','ورود انجام نشد.'));btn.disabled=false;btn.textContent=c.t('Verify & continue','تأیید و ادامه');return;}clearInterval(ticker);c.toast(c.t('Signed in successfully.','ورود با موفقیت انجام شد.'));if(authDemo.flow==='signup')c.setLanguage(authDemo.language);authDemo.step='details';c.go(selectedPlan()?'checkout':'dashboard');}else{authDemo.email=$('#auth-email').value.trim();let valid=true;$('#email-error').textContent='';$('#auth-email').setAttribute('aria-invalid','false');if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(authDemo.email)){$('#auth-email').setAttribute('aria-invalid','true');$('#email-error').textContent=c.t('Enter a valid email address.','ایمیل معتبر وارد کنید.');valid=false;}if(kind==='signup'){authDemo.name=$('#full-name').value.trim();authDemo.country=$('#country').value;authDemo.language=$('#preferred-language').value;$('#name-error').textContent=authDemo.name?'':c.t('Enter your full name.','نام و نام خانوادگی را وارد کنید.');$('#country-error').textContent=authDemo.country?'':c.t('Select your country.','کشور را انتخاب کنید.');valid=valid&&!!authDemo.name&&!!authDemo.country;}if(!valid)return;authDemo.flow=kind;setLoading(btn,c.t('Sending code…','در حال ارسال کد…'));try{await requestDemoCode();if(!document.contains(form))return;await swapAuth('verify-email',c,'verify-email');c.toast(c.t('The sign-in code was sent.','کد ورود ارسال شد.'));}catch(err){$('#flow-error').textContent=loginFailureText(err,c.t('Could not request a code.','درخواست کد ممکن نشد.'));btn.disabled=false;btn.textContent=kind==='signup'?c.t('Create account','ایجاد حساب کاربری'):c.t('Continue with email','ادامه با ایمیل');}}};}
export function checkoutPage(c){const body=publicPlans?checkoutBody(c,publicPlans):`<div class="eyebrow">${c.t('CHECKOUT','پرداخت')}</div>${planStatusHtml(c,'loading')}`;return `${c.header()}<main class="wrap checkout-page"><div id="checkout-catalog">${body}</div></main>`;}
export function mountFlows(c,kind){ctx=c;clearInterval(ticker);if(['login','signup','recover-access','verify-email'].includes(kind))bindAuthForm(kind,c);let token=0;if(document.getElementById('plan-catalog')||document.getElementById('checkout-catalog')){token=++planGeneration;refreshPlanSurfaces(c,token,false);}return()=>{clearInterval(ticker);if(token)planGeneration++;};}
export function choosePlan(id,c){if(!publicPlans?.some(plan=>plan.key===id))return;selectPlan(id);authDemo.step='details';c.go(isDemoSignedIn()?'checkout':'login');}
export async function flowAction(action,c){if(action==='payment'){c.modal(`<h2>${c.t('Payment not activated','پرداخت فعال نیست')}</h2><p>${c.t('Live payment stays disabled until merchant credentials and payment mode are configured. No charge has been made. Existing commercial records were not modified.','پرداخت واقعی تا تنظیم اطلاعات پذیرنده و حالت پرداخت غیرفعال می‌ماند. مبلغی دریافت نشد. سوابق تجاری موجود تغییر نکردند.')}</p><button data-route="dashboard" class="primary">${c.t('Open workspace','ورود به محیط کار')}</button>`);}if(action==='google'){const btn=$('[data-flow-action=google]');if(btn)setLoading(btn,c.t('Checking…','در حال بررسی…'));try{const ready=await googleAuthAvailable();if(ready){startGoogleAuth();return;}c.modal(`<h2>${c.t('Google Sign-In','ورود با گوگل')}</h2><p>${c.t('Google login is configured on the server only when client credentials exist. Email OTP remains available.','ورود گوگل فقط وقتی در سرور پیکربندی شده باشد فعال است. ورود با ایمیل همچنان در دسترس است.')}</p>`);}catch{c.modal(`<h2>${c.t('Google Sign-In','ورود با گوگل')}</h2><p>${c.t('Could not verify Google login status. Use email OTP instead.','وضعیت ورود گوگل بررسی نشد. از کد ایمیل استفاده کنید.')}</p>`);}finally{if(btn){btn.disabled=false;btn.innerHTML=`<b>G</b> ${c.t('Continue with Google','ادامه با گوگل')}`;}} }if(action==='change-email'){authDemo.step='details';swapAuth(authDemo.flow,c,authDemo.flow);}if(action==='resend'){if(Date.now()<authDemo.resendAt)return;const btn=$('#resend-code');if(btn)setLoading(btn,c.t('Sending…','در حال ارسال…'));try{await requestDemoCode();if($('#auth-content'))swapAuth('verify-email',c);c.toast(c.t('A new code was requested.','کد جدید درخواست شد.'));}catch(err){$('#flow-error').textContent=err.message||c.t('Could not resend the code.','ارسال مجدد ممکن نشد.');if(btn){btn.disabled=false;btn.textContent=c.t('Resend code','ارسال مجدد کد');}}} }

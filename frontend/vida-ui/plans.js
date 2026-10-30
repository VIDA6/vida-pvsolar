// Fictional product catalog for UI review. No purchase entitlement is guaranteed.
export const USD_TO_IRR_RATE=2712000;
export const FEATURES=[
 ['AI Engineering Chat','گفتگوی هوشمند مهندسی انرژی'],
 ['Solar PV System Design','طراحی سیستم‌های فتوولتائیک'],
 ['Energy Storage Calculations','محاسبات ذخیره‌سازی انرژی'],
 ['Energy Production and Consumption Analysis','تحلیل تولید و مصرف انرژی'],
 ['Project Financial Analysis','تحلیل اقتصادی پروژه‌ها'],
 ['Engineering Project Management','مدیریت پروژه‌های مهندسی'],
 ['Saved Conversations','ذخیره و مشاهده گفتگوها'],
 ['Engineering Reports','تولید گزارش‌های مهندسی'],
 ['Thermodynamics and Exergy Analysis','تحلیل ترمودینامیکی و اگزرژی'],
 ['Wind Energy Analysis','تحلیل سیستم‌های بادی'],
 ['Energy Systems Optimization','بهینه‌سازی سیستم‌های انرژی'],
 ['VIDA Engineering Tools','دسترسی به ابزارهای مهندسی VIDA'],
 ['Persian and English Support','پشتیبانی از زبان فارسی و انگلیسی'],
 ['Eligible Subscription Updates','دریافت به‌روزرسانی‌های مشمول اشتراک']
];
export const PLANS=[
 {id:'monthly',name:['VIDA Monthly','ویدا ماهانه'],cents:999,cycle:['Monthly','ماهانه'],duration:['1 month','۱ ماه'],renewal:true,description:['Flexible access to intelligent engineering tools.','دسترسی انعطاف‌پذیر به ابزارهای هوشمند مهندسی'],cta:['Choose Monthly Plan','انتخاب اشتراک ماهانه']},
 {id:'annual',name:['VIDA Annual','ویدا سالانه'],cents:9900,cycle:['Yearly','سالانه'],duration:['1 year','۱ سال'],renewal:true,description:['More value for long-term engineering projects.','انتخابی اقتصادی برای پروژه‌های مهندسی بلندمدت'],cta:['Choose Annual Plan','انتخاب اشتراک سالانه']},
 {id:'lifetime',name:['VIDA Lifetime','ویدا مادام‌العمر'],cents:29900,cycle:['One-time payment','یک‌بار'],duration:['Lifetime plan terms*','مادام‌العمر*'],renewal:false,description:['One payment. Long-term access to VIDA AI.','یک‌بار پرداخت، دسترسی مادام‌العمر به امکانات مشمول پلن'],cta:['Get Lifetime Access','خرید دسترسی مادام‌العمر']}
].map(p=>({...p,features:FEATURES.map(()=>true)}));
export const annualSavings=()=>({cents:PLANS[0].cents*12-PLANS[1].cents,percent:Math.round((1-PLANS[1].cents/(PLANS[0].cents*12))*1000)/10});
export const irr=p=>p.cents*USD_TO_IRR_RATE/100;

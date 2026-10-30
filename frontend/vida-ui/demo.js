// Isolated demo adapter. Replace this module with an authorized API adapter later.
export const monthly=[38,43,58,65,73,78,80,75,65,54,42,35];
export async function demoReply(prompt){await new Promise(r=>setTimeout(r,1100));if(/error|خطا/i.test(prompt))throw new Error('Demo error');return {capacity:500,annual:706,pr:81.2,panels:800,module:625,area:4200,monthly,kind:/battery|باتری/i.test(prompt)?'battery':/economic|financial|اقتصاد/i.test(prompt)?'finance':'solar'};}

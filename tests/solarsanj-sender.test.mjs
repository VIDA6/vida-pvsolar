import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
const html=readFileSync(new URL('../integrations/solarsanj/website/calculator3.html',import.meta.url),'utf8');
const start=html.indexOf('function bindVidaProjectTransfer()');
const end=html.indexOf('document.addEventListener("DOMContentLoaded", () => { bindVidaProjectTransfer(); init(); });',start);
const source=html.slice(start,end);
function setup({blocked=false,missing=false}={}){
 const links=[{},{}],status={},events=new Map(),storage=new Map([
  ['solar_calc_step1',JSON.stringify({city:'یزد',lat:31.89,lng:54.23})],
  ['solar_calc_step2',JSON.stringify({system_type:'hybrid'})],
  ['solar_calc_step3_output',JSON.stringify({state:'preliminary'})]
 ]);
 if(missing)storage.delete('solar_calc_step1');
 let url,posted=[];const popup={postMessage:(p,o)=>posted.push([p,o])};
 const win={open:u=>(url=u,blocked?null:popup),addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
 const ctx={crypto:webcrypto,Uint8Array,TextEncoder,JSON,Array,Error,console,window:win,
  document:{createElement:()=>status,querySelector:()=>({append(){}}),querySelectorAll:()=>links.map(l=>({setAttribute(){},addEventListener:(n,f)=>l.click=f}))},
  sessionStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},
  items:[{watts:500,count:2,start:'10:00',end:'16:00'}],DATA_VERSION:'2025-STEP3-V2',
  computeSummary:()=>({totalWh:6000,peakW:1000}),finalStage3Output(){},setTimeout:()=>1,clearTimeout(){} };
 status.setAttribute=()=>{};status.style={};vm.createContext(ctx);vm.runInContext(source+'\nbindVidaProjectTransfer();',ctx);
 return {links,status,events,storage,popup,click:async i=>links[i].click({preventDefault(){}}),url:()=>url,posted};
}
test('logo and CTA send stages 1–3 to exact VIDA origin without private data in URL',async()=>{
 const x=setup();await x.click(0);
 assert.match(x.url(),/^https:\/\/vida-ai\.solarsanj\.ir\/chat#solarsanj-transfer=[a-f0-9]{32}$/);
 assert.ok(!x.url().includes('31.89'));assert.equal(x.posted[0][1],'https://vida-ai.solarsanj.ir');
 const p=x.posted[0][0];assert.equal(p.payload.step1.city,'یزد');assert.equal(p.payload.step2.system_type,'hybrid');
 assert.equal(p.payload.step3.summary.totalWh,6000);assert.equal(p.payload.step3.output.state,'preliminary');
 const listener=x.events.get('message');
 listener({origin:'https://evil.test',source:x.popup,data:{type:'vida-stage3-received',nonce:p.nonce}});
 assert.ok(x.events.has('message'));
 listener({origin:'https://vida-ai.solarsanj.ir',source:x.popup,data:{type:'vida-stage3-received',nonce:p.nonce}});
 assert.ok(!x.events.has('message'));assert.ok(x.status.textContent.includes('پس از ورود'));
 await x.click(1);assert.equal(x.posted.at(-1)[0].payload.transfer_id,p.payload.transfer_id);
});
test('missing stages and popup blocks show a real failure rather than transfer success',async()=>{
 const missing=setup({missing:true});await missing.click(1);assert.equal(missing.url(),undefined);assert.ok(missing.status.textContent.includes('کامل'));
 const blocked=setup({blocked:true});await blocked.click(1);assert.equal(blocked.posted.length,0);assert.ok(blocked.status.textContent.includes('مسدود'));
});

import assert from 'node:assert/strict';
import test from 'node:test';
import {rememberStage3Transfer,stage3PayloadFromMessage,installStage3Receiver,flushStage3Transfer,STAGE3_STORAGE_KEY,TRANSFER_TTL} from '../frontend/vida-ui/stage3-bridge.js';
const memory=()=>{const m=new Map();return {setItem:(k,v)=>m.set(k,v),getItem:k=>m.get(k)||null,removeItem:k=>m.delete(k)}};
const packet=()=>({type:'vida-stage3-transfer',nonce:'a'.repeat(32),payload:{schema:'solarsanj.project.v1',transfer_id:'b'.repeat(32),step1:{city:'یزد'},step2:{system_type:'hybrid'},step3:{summary:{totalWh:30000,peakW:5000},items:[{device:'pump',watts:500,count:1}]},token:'secret'}});

test('accepts full stages only from exact HTTPS origins and drops unrelated secrets',()=>{
 const p=packet();assert.equal(stage3PayloadFromMessage('https://solarsanj.ir',p).step1.city,'یزد');
 assert.equal(stage3PayloadFromMessage('https://www.solarsanj.ir',p).step2.system_type,'hybrid');
 for(const o of ['https://evil.test','http://solarsanj.ir','https://solarsanj.ir.evil.test'])assert.equal(stage3PayloadFromMessage(o,p),null);
 assert.ok(!JSON.stringify(stage3PayloadFromMessage('https://solarsanj.ir',p)).includes('secret'));
 const old={type:p.type,payload:{summary:{totalWh:1},items:[]}};
 assert.equal(stage3PayloadFromMessage('https://solarsanj.ir',old),null);
});

test('receiver checks opener, nonce and origin, persists before acknowledgement and severs opener',()=>{
 const storage=memory(),sent=[],listeners=new Map();let received=0;
 const opener={postMessage:(data,origin)=>sent.push({data,origin})};
 const win={opener,location:{hash:'#solarsanj-transfer='+'a'.repeat(32),pathname:'/chat',search:''},sessionStorage:storage,
 history:{replaceState:(a,b,url)=>assert.equal(url,'/chat')},setInterval:()=>1,clearInterval:()=>{},
 addEventListener:(n,f)=>listeners.set(n,f),removeEventListener:n=>listeners.delete(n)};
 installStage3Receiver(win,{onReceived:()=>received++});
 const listener=listeners.get('message');
 for(const e of [{source:{},origin:'https://solarsanj.ir',data:packet()},
  {source:opener,origin:'https://evil.test',data:packet()},
  {source:opener,origin:'https://solarsanj.ir',data:{...packet(),nonce:'wrong'}}])listener(e);
 assert.equal(storage.getItem(STAGE3_STORAGE_KEY),null);
 listener({source:opener,origin:'https://solarsanj.ir',data:packet()});
 assert.equal(received,1);assert.equal(win.opener,null);assert.ok(storage.getItem(STAGE3_STORAGE_KEY));
 assert.equal(sent.at(-1).data.type,'vida-stage3-received');assert.equal(listeners.size,0);
});

test('requires fresh verified session, imports no existing conversation and retries a lost response safely',async()=>{
 const store=memory();rememberStage3Transfer(store,'https://solarsanj.ir',packet(),1000);
 let attempts=0;const bodies=[];
 const api=async(path,options)=>{
  if(path==='/panel/api/session')return {user:{id:'current-user'}};
  assert.equal(path,'/panel/api/solarsanj/project-transfer');bodies.push(options.body);attempts++;
  if(attempts===1)throw Object.assign(new Error('network'),{status:503});
  return {project_id:'new-project',conversation_id:'new-conversation'};
 };
 await assert.rejects(flushStage3Transfer(api,store,1100));assert.ok(store.getItem(STAGE3_STORAGE_KEY));
 const result=await flushStage3Transfer(api,store,1200);assert.equal(result.project_id,'new-project');
 assert.equal(bodies[0].transfer_id,bodies[1].transfer_id);assert.equal(bodies[0].account_id,'current-user');
 assert.ok(!('conversation_id' in bodies[0]));assert.equal(store.getItem(STAGE3_STORAGE_KEY),null);
});

test('keeps pending data across sign-in and rejects account switching, expiry and oversized messages',async()=>{
 const store=memory();rememberStage3Transfer(store,'https://solarsanj.ir',packet(),1000);
 await assert.rejects(flushStage3Transfer(async()=>{throw Object.assign(new Error('login'),{status:401})},store,1100));
 assert.ok(store.getItem(STAGE3_STORAGE_KEY));
 const pending=JSON.parse(store.getItem(STAGE3_STORAGE_KEY));pending.account_id='first-account';store.setItem(STAGE3_STORAGE_KEY,JSON.stringify(pending));
 await assert.rejects(flushStage3Transfer(async()=>({user:{id:'other-account'}}),store,1200),{code:'SOLARSANJ_ACCOUNT_CHANGED'});
 rememberStage3Transfer(store,'https://solarsanj.ir',packet(),1000);
 await assert.rejects(flushStage3Transfer(()=>assert.fail('expired data must not send'),store,1001+TRANSFER_TTL),{code:'SOLARSANJ_TRANSFER_EXPIRED'});
 const huge=packet();huge.payload.step1.description='x'.repeat(100001);assert.equal(stage3PayloadFromMessage('https://solarsanj.ir',huge),null);
});

test('simultaneous flushes send the transfer only once',async()=>{
 const store=memory();rememberStage3Transfer(store,'https://solarsanj.ir',packet(),1000);let posts=0;
 const api=async path=>path==='/panel/api/session'?{user:{id:'user-id'}}:(posts++,{project_id:'p',conversation_id:'c'});
 const [a,b]=await Promise.all([flushStage3Transfer(api,store,1100),flushStage3Transfer(api,store,1100)]);
 assert.equal(posts,1);assert.deepEqual(a,b);
});

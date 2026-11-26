import test from 'node:test';
import assert from 'node:assert/strict';
import {tilesFor,geometrySvg,renderLoads,renderViews} from '../../frontend/vida-ui/project-views.js';
const esc=s=>String(s).replaceAll('<','&lt;').replaceAll('>','&gt;');
const c={t:(en,fa)=>fa,esc,projectId:'p'};
test('map centers the saved coordinates using the Web Mercator grid',()=>{
 const tiles=tilesFor({latitude:0,longitude:0},320,1);
 const center=tiles.find(t=>t.url.endsWith('/1/1/1'));assert.equal(center.left,160);assert.equal(center.top,120);
 assert.ok(tiles.every(t=>t.url.startsWith('https://server.arcgisonline.com/')));
});
test('no map or invented geometry is generated without project data',()=>{
 const h=renderViews({},c);assert.ok(h.includes('مختصات پروژه موجود نیست'));assert.ok(h.includes('مرز متریک پنل‌ها'));
 assert.ok(!h.includes('<polygon'));assert.equal(geometrySvg(null),'');
});
test('view projects only saved polygons and responds to angle changes',()=>{
 const layout={features:[{properties:{panel_id:'<P1>'},geometry:{coordinates:[[[0,0,3],[2,0,3.2],[2,1,3.2],[0,1,3],[0,0,3]]]}}]};
 const a=geometrySvg(layout),b=geometrySvg(layout,80,60);
 assert.equal((a.match(/<polygon/g)||[]).length,1);assert.ok(a.includes('&lt;P1&gt;'));assert.notEqual(a,b);
});
test('source device energy and page navigation are rendered without inventing missing energy',()=>{
 const h=renderLoads({total:120,offset:0,limit:50,next_offset:50,rows:[{row:1,device:'پمپ',count:2,watts:500,start:'00:00',end:'24:00',hours:24,daily_energy_kwh:24,day_energy_kwh:12,night_energy_kwh:null}]},c);
 assert.ok(h.includes('پمپ')&&h.includes('kWh/day')&&h.includes('24:00')&&h.includes('—'));
 assert.ok(h.includes('data-offset="50"'));
});
test('revised durations show calculated energy without retaining the old time interval',()=>{
 const h=renderLoads({total:1,offset:0,limit:50,next_offset:null,profile_modified:true,
   rows:[{row:1,device:'پمپ',count:1,watts:1500,start:null,end:null,hours:4,
     day_energy_kwh:3,night_energy_kwh:3,daily_energy_kwh:6,schedule_status:'CLOCK_TIMES_UNKNOWN'}]},c);
 assert.ok(h.includes('زمان دقیق نامشخص')&&h.includes('پیک هم‌زمانی'));
 assert.ok(!h.includes('06:00–24:00'));
});

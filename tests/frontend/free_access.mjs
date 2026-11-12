import assert from 'node:assert/strict';
import {pricingSection, checkoutPage, planCatalogHtml, authPage} from '../../frontend/vida-ui/flows.js';
const c={t:(en,fa)=>fa,header:()=>'<header>VIDA</header>',brand:()=>'<b>VIDA</b>',controls:()=>'',scene:()=>'<div></div>',lang:()=> 'fa'};
for(const html of [pricingSection(c),checkoutPage(c),planCatalogHtml([],c)]){
 assert.ok(!html.includes('<h2>'));
 assert.ok(!html.includes('<p>'));
 assert.ok(html.includes('data-route="dashboard"'));
 assert.ok(!html.includes('data-choose-plan'));
 assert.ok(!html.includes('در حال دریافت تنظیمات'));
}
for(const kind of ['login','signup','recover-access','verify-email']) {
 const html=authPage(kind,c);
 assert.ok(html);
 assert.ok(!html.includes('selected-plan'));
}
console.log('7 free access and authentication UI surfaces passed.');

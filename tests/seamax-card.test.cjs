const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
function setup(){const html=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');const elements={};const ctx=vm.createContext({document:{getElementById(id){return elements[id]??={innerHTML:'',textContent:'',hidden:false};}}});vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1],ctx);return {ctx,elements};}
const url='https://jonj360.github.io/apps/seamax/';
test('SeaMax invoice card exists once and points to deployed app route',()=>{const {ctx}=setup();const cards=JSON.parse(vm.runInContext('JSON.stringify(APPS.filter(a=>a.glyph==="SEA"))',ctx));assert.equal(cards.length,1);assert.equal(cards[0].url,url);assert.equal(cards[0].live,true);assert.equal(cards[0].ownerUid,'b605d98f-498e-4a94-94cf-e055ed2b5fcc');assert.equal(cards[0].confirmedMemberEmail,'andy@seamaxalaska.com');});
test('SeaMax is restricted to exact Jon or server-verified confirmed Andy, without widening other cards',()=>{const {ctx,elements}=setup();const cases=[[null,false],[{id:'other',email:'else@example.com',email_confirmed_at:'2026-12-16'},false],[{id:'other',email:'andy@seamaxalaska.com'},false],[{id:'other',email:'ANDY@SEAMAXALASKA.COM',email_confirmed_at:'2026-12-16'},true],[{id:'b605d98f-498e-4a94-94cf-e055ed2b5fcc'},true],[null,false]];for(const [user,expected] of cases){ctx.user=user;vm.runInContext('renderApps(user)',ctx);assert.equal(elements.live.innerHTML.includes(url),expected);if(user?.id==='other'){for(const privateUrl of ['/corporate/','/insurance/','/requests/','/SMI-AP-CRM/'])assert.equal(elements.live.innerHTML.includes(privateUrl),false);}}});

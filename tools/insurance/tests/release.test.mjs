import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
test('release manifest packages the attention dependency and matches visible version',()=>{
 execFileSync(process.execPath,[path.join(root,'tools/insurance/build.mjs')],{cwd:root});
 const m=JSON.parse(fs.readFileSync(path.join(root,'insurance/release-manifest.json'),'utf8'));
 const html=fs.readFileSync(path.join(root,'insurance/index.html'),'utf8');
 assert.equal(m.version,'1.3.2');assert.ok(html.includes('v'+m.version));
 assert.ok(m.files.some(f=>f.path==='attention.mjs'));assert.ok(m.files.some(f=>f.path==='renewals.mjs'));
 for(const f of m.files)assert.ok(fs.existsSync(path.join(root,'insurance',f.path)));
 const versioned=file=>'./'+file+'?v='+m.version;
 const app=fs.readFileSync(path.join(root,'insurance/app.mjs'),'utf8'),attention=fs.readFileSync(path.join(root,'insurance/attention.mjs'),'utf8'),renewals=fs.readFileSync(path.join(root,'insurance/renewals.mjs'),'utf8');
 for(const file of ['model.mjs','renewals.mjs']){assert.ok(app.includes(versioned(file)),file+' app cache key');assert.ok(attention.includes(versioned(file)),file+' attention cache key');}
 assert.ok(renewals.includes(versioned('model.mjs')),'renewal exclusion dependency uses current model');
});

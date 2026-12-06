import fs from 'node:fs';import path from 'node:path';import crypto from 'node:crypto';import {fileURLToPath} from 'node:url';
const app=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../insurance');
const allowed=['index.html','styles.css','app.mjs','api.mjs','model.mjs','attention.mjs','renewals.mjs'];
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
for(const file of allowed){const b=fs.readFileSync(path.join(app,file));if(/BEGIN (?:RSA |EC )?PRIVATE KEY|service_role['"]?\s*[:=]\s*['"]eyJ|C:\\\\Users\\\\|source-review\//i.test(b.toString()))throw new Error('Private content marker in '+file)}
const manifest={app:'insurance',version:'1.3.1',files:allowed.map(file=>{const b=fs.readFileSync(path.join(app,file));return{path:file,bytes:b.length,sha256:hash(b)}})};
fs.writeFileSync(path.join(app,'release-manifest.json'),JSON.stringify(manifest,null,2)+'\n');console.log(JSON.stringify({allowlisted_files:allowed.length,manifest:'insurance/release-manifest.json',version:manifest.version}));

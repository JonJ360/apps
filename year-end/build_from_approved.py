"""Rebuild public shell/styles from intact approved HTML, never its embedded records."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent
approved=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End Close Design/Year-End Close Grid.html').read_text(encoding='utf-8')
head=approved.split('<script>')[0]
head=head.replace('360 · Year-End Checklist — Design Preview','360 · Year-End Close v1.0.0')
head=re.sub(r'<div class="preview">.*?</div>','<div class="preview"><b>v1.0.0 · SHARED UPDATES</b> · Individual sign-in · Server-saved checkboxes and notes · Times shown in Central time.</div>',head)
head=head.replace('<main>','<main hidden>')
head=head.replace('id="account"','id="account" hidden').replace('<span class="avatar">JJ</span>','<span class="avatar">●</span>').replace('id="userlabel">JONJ','id="userlabel">Account')
head=head.replace('<button class="btn" id="historyToggle"','<button class="btn" id="refresh">Refresh</button><button class="btn" id="historyToggle"')
head=head.replace('<span class="live">PREVIEW</span>','<span class="live">SHARED</span><button class="btn" id="closeHistory" aria-label="Close activity and notes">×</button>')
head=head.replace('Preview changes saved on this device only.','Server-saved · Updates refresh every 30 seconds.').replace('Live version: one shared link','v1.0.0 · one shared link')
head=head.replace('<div class="titlebar">','<div id="message" role="status" hidden></div><div class="titlebar">')
head=head[:head.index('<dialog id="login">')]+'''<dialog id="login"><form id="loginForm"><h2>Year-End Close</h2><p>Sign in to the shared checklist. Create your own account to record changes under your username.</p><label for="username">Username</label><input id="username" maxlength="32" required autocomplete="username"><label for="password">Password</label><input id="password" type="password" required autocomplete="current-password"><p id="authError" role="alert" hidden></p><div class="buttons"><button type="button" class="btn" id="register">Create account</button><button id="signIn" class="btn primary" type="submit">Sign in</button></div></form></dialog><dialog id="accountDialog"><h2>Account</h2><p>Your account identity is set by the server and cannot be renamed here.</p><div class="buttons"><button class="btn" id="closeAccount">Close</button><button class="btn primary" id="logout">Log out</button></div></dialog><script src="app.js" defer></script></body></html>'''
head=head.replace('</style>','.titlebar{flex-wrap:wrap}.titlebar>div{flex:1 1 240px}#closeHistory{padding:4px 9px} [hidden]{display:none!important}#message{padding:12px;border:1px solid #a8bed5;background:#edf4fb;margin-bottom:12px;border-radius:5px;overflow-wrap:anywhere}#authError{color:#a32727;margin-top:12px}button:disabled,input:disabled{cursor:wait;opacity:.65}body.locked main,body.locked #account{display:none!important}</style>')
(ROOT/'index.html').write_text(head,encoding='utf-8')
# Preserve approved table and history renderers; remove all local persistence.
render=approved[approved.index('function render(){'):approved.index('function record(')]
render=render.replace("state.user;","(typeof state.user==='string'?state.user:state.user?.username)||'Account';")
render=render.replace("(selected===r.id?'selected':'')","(selected===r.id?'selected':'')")
render=render.replace("(v==='done'?'checked':'')","(v==='done'?'checked':'')+' '+(pending.has(r.id+':'+c.key)?'disabled':'')")
render=render.replace("'Check or uncheck any box to try the activity record.'","'Server-recorded account and timestamp for shared changes.'")
render=render.replace('No preview changes yet.','No shared changes yet.').replace('Try a checkbox. The account, company, item and exact time will appear here.','Confirmed changes show the account, company, item and server time here.')
render=render.replace("document.getElementById('note').value=state.notes[selected]||''","document.getElementById('note').value=drafts.has(selected)?drafts.get(selected):(state.notes[selected]||'');document.getElementById('saveNote').disabled=pending.has(selected+':note')")
render=render.replace("const row=BASE.companies.find(r=>r.id===selected);", "const row=BASE.companies.find(r=>r.id===selected)||{name:'No companies'};")
render=render.replace("esc(e.action)","esc(e.action)+' · '+esc(e.before)+' → '+esc(e.after)")
(ROOT/'render.js.part').write_text(render,encoding='utf-8')
runtime=(ROOT/'runtime.js.part').read_text(encoding='utf-8')
(ROOT/'app.js').write_text(runtime.replace('// APPROVED_RENDER',render),encoding='utf-8')
print('Built public shell from approved intact HTML; source records excluded.')

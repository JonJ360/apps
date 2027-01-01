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
head=head.replace('v1.0.0','v1.1.3').replace('</head>','<link rel="stylesheet" href="status.css?v=1.1.3"><link rel="stylesheet" href="completion.css?v=1.1.3"></head>').replace('src="app.js"','src="app.js?v=1.1.3"')
head=head.replace('<button class="btn" id="refresh">','<div id="overallCompletion" aria-label="Overall checklist completion"></div><button class="btn" id="refresh">')
head=head.replace('id="historyToggle" aria-expanded="true">Activity history', 'id="historyToggle" aria-expanded="false" aria-controls="activityNotes">Show activity &amp; notes')
head=head.replace('<button class="btn" id="refresh">','<div class="checklist-actions"><button class="btn" id="refresh">').replace('Show activity &amp; notes</button>','Show activity &amp; notes</button></div>')
head=head.replace('class="workspace" id="workspace"', 'class="workspace hide-history" id="workspace"')
head=head.replace('<aside aria-label="Change history">', '<aside id="activityNotes" aria-label="Activity and notes">')
head=head.replace('Create your own account to record changes under your username.','Create your own account to record changes under your username. Your sign-in is remembered on this browser for up to seven days. Use Log out on shared devices.')
legend='<div class="legend"><span><span class="status-sample done" aria-hidden="true">✓</span> Done</span><span><span class="status-sample process" aria-hidden="true">✓</span> In process</span><span><span class="status-sample" aria-hidden="true"></span> Not worked on</span><span>N/A Not applicable</span><span class="cycle-hint">Click: blank → orange → green → blank</span></div>'
head=re.sub(r'<div class="legend">.*?</div>',lambda m:legend,head,flags=re.S)
# Additive private financial panel; approved checklist geometry remains unchanged.
head=head.replace('1.1.3','1.2.0')
head=head.replace('</head>','<link rel="stylesheet" href="financial-review.css?v=1.2.0"></head>')
head=head.replace('<button class="btn" id="refresh">','<button class="btn" id="financialReviewOpen">Review financials</button><button class="btn" id="refresh">')
financial_panel=(ROOT/'financial-review.html.part').read_text(encoding='utf-8')
head=head.replace('<script src="app.js?v=1.2.0" defer></script>',financial_panel+'<script src="app.js?v=1.2.0" defer></script><script src="financial-review.js?v=1.2.0" defer></script>')
head=head.replace('1.2.0','1.2.2')
head=head.replace('<label for="username">','<p id="sharedStatus" role="status">Existing 360 sign-in for jonj@360-llc.com uses the existing JONJ account. Staff keep their Year-End username and password.</p><p><a href="https://jonj360.github.io/SMI-AR-CRM/" target="_blank" rel="noopener">Open AR CRM to sign in</a></p><button type="button" class="btn" id="sharedSignIn">Use existing 360 sign-in</button><label for="username">')
head=head.replace('<script src="app.js?v=1.2.2" defer>', '<script src="../vendor/supabase.min.js" defer></script><script src="../shared-session.js" defer></script><script src="app.js?v=1.2.2" defer>')
(ROOT/'index.html').write_text(head,encoding='utf-8')
# Maintained renderer is canonical; do not overwrite fixes with the old design preview.
render=(ROOT/'render.js.part').read_text(encoding='utf-8')
runtime=(ROOT/'runtime.js.part').read_text(encoding='utf-8')
(ROOT/'app.js').write_text(runtime.replace('// APPROVED_RENDER',render),encoding='utf-8')
print('Built public shell from approved intact HTML; source records excluded.')

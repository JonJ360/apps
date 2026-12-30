"""Build the D-Day shell and canonical runtime. No private records embedded."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
(ROOT/'index.html').write_text((ROOT/'shell.html.part').read_text(encoding='utf-8'),encoding='utf-8')
(ROOT/'app.js').write_text((ROOT/'runtime.js.part').read_text(encoding='utf-8').replace('// APPROVED_RENDER',(ROOT/'render.js.part').read_text(encoding='utf-8')),encoding='utf-8')
print('Built Year End D-Day v1.0.0; private source supplied only by dday_api.')

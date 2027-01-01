"""Private normalized-export adapter. Reads sources; never changes reports/workbooks.
Run with --manifest and --output OUTSIDE the public repository. Output is private.
"""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)

def normalize(source,entry,as_of,source_hash):
    meta=source['meta']
    if meta['fiscal_year']!=2026 or meta['fiscal_period']!=12:raise ValueError('Annual December 2026 source required')
    scope='|'.join([meta['company_code'],meta.get('branch_code') or 'consolidated',source.get('scope_note') or ''])
    accounts={};rows=[];ids=set()
    for row in source['balance']:
        if row['id'] in ids:raise ValueError('Duplicate row identity')
        ids.add(row['id']);backing=[]
        for account in row.get('detail',[]):
            if account.get('synthetic') is True:continue
            if account.get('account_index') is None or not account.get('account_number'):raise ValueError('Missing stable account identity')
            identity=[str(entry['app_id']),2026,scope,str(account['account_index']),account['account_number']]
            key=hashlib.sha256(canonical(identity).encode()).hexdigest()
            record={'key':key,'identity':identity,'number':account['account_number'],'label':account.get('account_description') or row['label'],'balance':format(Decimal(account['ending_balance']).normalize(),'f'),'required_task':'G' if account.get('category_id')==25 else ''}
            if key in accounts:raise ValueError('Account appears more than once')
            accounts[key]=record;backing.append(key)
        rows.append({'id':row['id'],'parent':row.get('parent_id'),'type':row['row_type'],'label':row['label'],'number':row.get('account_number',''),'level':row.get('level',0),'values':row.get('values',{}),'accounts':backing})
    # Ancestor links are explicit source IDs, never names or row positions.
    by_id={r['id']:r for r in rows}
    for row in rows:
        if row['type']!='account':continue
        parent=row['parent'];seen=set()
        while parent and parent in by_id:
            if parent in seen:raise ValueError('Cyclic source hierarchy')
            seen.add(parent);by_id[parent]['accounts'].extend(row['accounts']);parent=by_id[parent]['parent']
    # Unsupported derived/subtotal backing stays unreviewable rather than guessed.
    for row in rows:
        row['accounts']=sorted(set(row['accounts']))
        amount=row['values'].get('current_balance')
        row['reviewable']=bool(row['accounts']) and amount is not None and sum((Decimal(accounts[k]['balance']) for k in row['accounts']),Decimal(0))==Decimal(amount)
        # A credit-normal contra asset is presented debit-signed, while the
        # stable account record retains its credit-normal balance. Require a
        # single explicit full account identity and debit/credit reconciliation;
        # never infer sign from magnitude, labels, aggregates or net totals.
        original=next(r for r in source['balance'] if r['id']==row['id'])
        detail=[a for a in original.get('detail',[]) if not a.get('synthetic')]
        allowance_identity=(row['parent']=='current_assets' and row['number']=='105'
                and len(detail)==1 and detail[0].get('account_number')=='105-00-00')
        if (row['type']=='account' and (row['parent']=='accumulated_depreciation' or allowance_identity)
                and len(detail)==1 and len(row['accounts'])==1 and amount is not None):
            a=detail[0]
            if (a.get('typical_balance')==1 and a.get('account_number','').split('-')[0]==row['number']
                    and a.get('ytd_debit') is not None and a.get('ytd_credit') is not None):
                credit_net=Decimal(a['ytd_credit'])-Decimal(a['ytd_debit'])
                row['reviewable']=(Decimal(a['ending_balance'])==credit_net and Decimal(amount)==-credit_net)
    income=[{k:r.get(k) for k in ('id','parent_id','row_type','level','label','account_number','values')} for r in source.get('income',[])]
    return {'company_id':str(entry['app_id']),'company':entry.get('company',meta.get('company_name','')),'year':2026,'scope':scope,'scope_note':source.get('scope_note') or 'Consolidated company scope','cutoff':meta['period_end'],'source_as_of':as_of,'source_hash':source_hash,'export_version':entry['version'],'preliminary':bool(entry.get('preliminary',False)),'accounts':list(accounts.values()),'balance':rows,'income':income}

def build(manifest_path):
    path=Path(manifest_path);manifest=json.loads(path.read_text(encoding='utf-8'))
    verification=json.loads((path.parent/'source-verification.json').read_text(encoding='utf-8'))
    handoff_path=path.parent/'private-review-source-map.json'
    handoff=json.loads(handoff_path.read_text(encoding='utf-8'))
    if hashlib.sha256(path.read_bytes()).hexdigest()!=handoff['manifest_sha256']:raise ValueError('Source handoff does not match delivered manifest')
    entries={str(r['app_id']):r for r in handoff['rows']}
    if len(entries)!=handoff['roster_count']:raise ValueError('Duplicate source-handoff company')
    documents=[];blocked=[]
    for entry in manifest['rows']:
        if entry['status']!='delivered_initial_snapshot':blocked.append({'company_id':entry['app_id'],'reason':entry.get('blocker') or entry['status']});continue
        selected=entries.get(str(entry['app_id']))
        if not selected or selected['delivery_status']!='delivered_initial_snapshot':raise ValueError('Delivered canonical source mapping required')
        source_path=Path(selected['normalized_source'])
        raw=source_path.read_bytes();source_hash=hashlib.sha256(raw).hexdigest()
        if source_hash!=selected['normalized_source_sha256']:raise ValueError('Canonical source fingerprint changed')
        source=json.loads(raw)
        if source['meta']['company_code']!=selected['company_code'] or (source['meta'].get('branch_code') or None)!=(selected['branch_code'] or None):raise ValueError('Source company/segment identity mismatch: '+str(entry['app_id'])+' '+repr((source['meta']['company_code'],source['meta'].get('branch_code'),selected['company_code'],selected['branch_code'])))
        as_of=verification['snapshot_as_of']
        for control_path in selected.get('source_controls',[]):
            control=json.loads(Path(control_path).read_text(encoding='utf-8'))
            captured=control.get('captured_utc')
            if captured:as_of=max(as_of,captured)
        doc=normalize(source,entry,as_of,source_hash)
        doc['scope_note']=' · '.join(dict.fromkeys(x for x in [source.get('scope_note'),selected.get('scope')] if x))
        doc['source_type']=selected['source_type']
        doc['source_retrieved_at']=handoff['generated_utc']
        doc['document_hash']=hashlib.sha256(canonical(doc).encode()).hexdigest()
        documents.append(doc)
    return {'manifest_version':manifest['version'],'documents':documents,'blocked':blocked}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    out=Path(a.output).resolve();repo=Path(__file__).resolve().parent.parent
    if out.is_relative_to(repo):raise SystemExit('Private output must not be written under the public repository')
    result=build(a.manifest);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(canonical(result),encoding='utf-8')
    print(json.dumps({'documents':len(result['documents']),'blocked':result['blocked']}))

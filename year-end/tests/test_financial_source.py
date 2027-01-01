"""Synthetic source adapter invariants; never production financial fixtures."""
import importlib.util
import unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/'financial_source.py'
class SourceTests(unittest.TestCase):
    def load(self):
        self.assertTrue(P.exists(),'private-source adapter is not implemented')
        spec=importlib.util.spec_from_file_location('financial_source',P)
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
    def fixture(self):
        return {'meta':{'company_code':'SYNTH','fiscal_year':2026,'fiscal_period':12,'period_end':'2026-12-31'},'scope_note':'Synthetic branch scope','balance':[{'id':'cash','row_type':'section','label':'Cash','values':{'current_balance':'10'}},{'id':'cash:account:001','parent_id':'cash','row_type':'account','label':'Synthetic cash','values':{'current_balance':'10'},'detail':[{'account_index':1,'account_number':'001','ending_balance':'10','category_id':1}]}],'income':[]}
    def test_exact_accounts_and_aggregate_backing(self):
        m=self.load();d=m.normalize(self.fixture(),{'app_id':'SYNTH','company':'Synthetic','version':'v1','preliminary':True},'2027-01-01','a'*64)
        self.assertEqual(len(d['accounts']),1)
        a=d['accounts'][0];self.assertEqual(a['balance'],'10');self.assertEqual(a['number'],'001')
        self.assertEqual(d['balance'][0]['accounts'],[a['key']]);self.assertEqual(d['balance'][1]['accounts'],[a['key']])
        self.assertEqual(d['scope'],'SYNTH|consolidated|Synthetic branch scope')
        self.assertTrue(d['preliminary'])
        e=self.fixture();e['meta']['branch_code']='02';d2=m.normalize(e,{'app_id':'SYNTH','company':'Synthetic','version':'v1'},'2027-01-01','a'*64)
        self.assertNotEqual(a['key'],d2['accounts'][0]['key'])
    def test_derived_current_earnings_not_fake_account(self):
        m=self.load();e=self.fixture();e['balance'].append({'id':'earnings','row_type':'account','label':'Derived current earnings','values':{'current_balance':'20'},'detail':[{'synthetic':True,'account_index':0,'account_number':'','ending_balance':'20'}]})
        d=m.normalize(e,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
        self.assertEqual(len(d['accounts']),1);self.assertFalse(d['balance'][-1]['reviewable'])
    def test_missing_identity_rejected(self):
        m=self.load();e=self.fixture();del e['balance'][1]['detail'][0]['account_index']
        with self.assertRaises(ValueError):m.normalize(e,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
    def test_duplicate_backing_and_capital_gate(self):
        m=self.load();e=self.fixture();e['balance'][1]['detail'][0]['category_id']=25
        d=m.normalize(e,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
        self.assertEqual(d['accounts'][0]['required_task'],'G')
        e['balance'].append(e['balance'][1].copy())
        with self.assertRaises(ValueError):m.normalize(e,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
    def test_credit_contra_display_reconciles_by_direct_identity(self):
        for number,index in [('161',16),('171',32),('181',34),('191',347)]:
            with self.subTest(number=number):
                e=self.fixture();r=e['balance'][1];r.update(id='accumulated_depreciation:account:'+number,parent_id='accumulated_depreciation',account_number=number)
                r['values']['current_balance']='-10'
                r['detail']=[{'account_index':index,'account_number':number+'-00-00','ending_balance':'10','typical_balance':1,'ytd_debit':'3','ytd_credit':'13'}]
                d=self.load().normalize(e,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
                self.assertTrue(d['balance'][1]['reviewable'])
                self.assertEqual(d['accounts'][0]['balance'],'10')
                self.assertEqual(d['balance'][1]['values']['current_balance'],'-10')
    def test_contra_mismatch_ambiguity_and_aggregate_are_not_inferred(self):
        import copy
        e=self.fixture();r=e['balance'][1];r.update(id='accumulated_depreciation:account:161',parent_id='accumulated_depreciation',account_number='161');r['values']['current_balance']='-10'
        r['detail']=[{'account_index':16,'account_number':'161-00-00','ending_balance':'10','typical_balance':1,'ytd_debit':'3','ytd_credit':'13'}]
        cases=[]
        for field,value in [('account_number','999'),('parent_id','cash'),('row_type','section')]:
            x=copy.deepcopy(e);x['balance'][1][field]=value;cases.append(x)
        for field,value in [('typical_balance',0),('ytd_credit','14')]:
            x=copy.deepcopy(e);x['balance'][1]['detail'][0][field]=value;cases.append(x)
        x=copy.deepcopy(e);del x['balance'][1]['detail'][0]['ytd_credit'];cases.append(x)
        x=copy.deepcopy(e);x['balance'][1]['detail'].append({'account_index':99,'account_number':'161-00-01','ending_balance':'0','typical_balance':1,'ytd_debit':'0','ytd_credit':'0'});cases.append(x)
        for x in cases:
            self.assertFalse(self.load().normalize(x,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)['balance'][1]['reviewable'])
        x=copy.deepcopy(e);x['balance'][1]['detail'][0].update(ending_balance='-10',ytd_debit='13',ytd_credit='3');x['balance'][1]['values']['current_balance']='10'
        self.assertTrue(self.load().normalize(x,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)['balance'][1]['reviewable'])
    def test_allowance_exact_identity_credit_display(self):
        import copy
        e=self.fixture();r=e['balance'][1]
        r.update(id='current_assets:account:105',parent_id='current_assets',account_number='105')
        r['values']['current_balance']='-10'
        r['detail']=[{'account_index':36,'account_number':'105-00-00','ending_balance':'10','typical_balance':1,'ytd_debit':'3','ytd_credit':'13'}]
        def normalized(x):return self.load().normalize(x,{'app_id':'SYNTH','version':'v1'},'2027-01-01','a'*64)
        self.assertTrue(normalized(e)['balance'][1]['reviewable'])
        for field,value in [('account_number','105-00-01'),('typical_balance',0),('ytd_credit','14')]:
            x=copy.deepcopy(e);x['balance'][1]['detail'][0][field]=value
            self.assertFalse(normalized(x)['balance'][1]['reviewable'])
        for field,value in [('row_type','section'),('parent_id','cash'),('account_number','106')]:
            x=copy.deepcopy(e);x['balance'][1][field]=value
            self.assertFalse(normalized(x)['balance'][1]['reviewable'])
        x=copy.deepcopy(e);x['balance'][1]['values']['current_balance']='10'
        x['balance'][1]['detail'][0]['ending_balance']='-10'
        self.assertFalse(normalized(x)['balance'][1]['reviewable'])
        x=copy.deepcopy(e);x['balance'][1]['detail'].append({'account_index':99,'account_number':'105-00-01','ending_balance':'0'})
        self.assertFalse(normalized(x)['balance'][1]['reviewable'])
        self.assertEqual(normalized(e)['accounts'][0]['number'],'105-00-00')
        self.assertEqual(normalized(e)['accounts'][0]['balance'],'10')
        self.assertEqual(normalized(e)['balance'][1]['values']['current_balance'],'-10')
if __name__=='__main__':unittest.main()

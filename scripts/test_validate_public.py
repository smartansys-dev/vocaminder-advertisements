import copy, json, tempfile, unittest
from pathlib import Path
from validate_public import validate, ad, district_scopes
from datetime import datetime

class PublicValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)/'base'; self.head=Path(self.tmp.name)/'head'
        self.write(self.base/'categories.json',{'categories':[{'id':'shopping','enabled':True}]})
        self.ad=dict(id='TEST-LOCAL-1',enabled=True,adType='native',priority=1,advertiser='Local fixture',advertiserId='ADV-1',category='shopping',startDate='2026-01-01',endDate='2027-01-01',content={l:{'title':'Fixture','description':'Local test'} for l in ('en','ta')},verification={'isVerified':True,'verifiedDate':'2026-01-01T00:00:00+00:00'})
    def write(self,p,d):
        p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(d),encoding='utf-8')
    def feeds(self,rows,scope="general"):
        f=dict(schemaVersion=1,enabled=True,advertisements=rows)
        self.write(self.head/scope/'advertisements.json',f)
        self.write(self.head/scope/'categories/shopping.json',dict(f,categoryId='shopping'))
        self.write(self.head/scope/'index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-01-01T00:00:00+00:00',categories=[dict(id='shopping',file='categories/shopping.json',count=len(rows))]))
    def run_gate(self): validate(self.base,self.head,['general/advertisements.json'],now=datetime.fromisoformat('2026-12-10T12:00:00+05:30'))
    def test_valid(self): self.feeds([self.ad]); self.run_gate()
    def test_missing_and_qa(self):
        a=copy.deepcopy(self.ad); del a['verification']; b=dict(self.ad,id='QA-1'); self.feeds([a,b])
        with self.assertRaises(ValueError) as cm: self.run_gate()
        for s in ('2 validation error','general','TEST-LOCAL-1','Missing mandatory field: verification','QA-1','QA advertisement prohibited'): self.assertIn(s,str(cm.exception))
    def test_unverified(self):
        self.ad['verification']['isVerified']=False; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'Verification required',self.run_gate)
    def test_private(self):
        self.ad['verification']['verifiedBy']='private'; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'verifiedBy',self.run_gate)
    def test_duplicate(self): self.feeds([self.ad,self.ad]); self.assertRaisesRegex(ValueError,'Duplicate advertisement ID',self.run_gate)
    def test_category(self):
        self.ad['category']='unknown'; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'Disabled ad or category',self.run_gate)
    def test_mismatch(self):
        self.feeds([self.ad]); self.write(self.head/'general/categories/shopping.json',dict(schemaVersion=1,enabled=True,categoryId='shopping',advertisements=[])); self.assertRaisesRegex(ValueError,'Category feed content mismatch',self.run_gate)
    def test_unauthorized(self): self.assertRaisesRegex(ValueError,'workflow.yml',validate,self.base,self.head,['workflow.yml'])
    def test_removal(self):
        self.feeds([self.ad]); self.write(self.base/'general/advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,id='OLD')])); self.assertRaisesRegex(ValueError,'Advertisement removal blocked',self.run_gate)
    def test_expired_removal(self):
        old=dict(self.ad,endDate='2026-12-09')
        self.write(self.base/'general/advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[old]))
        self.feeds([]); (self.head/'general/categories/shopping.json').unlink()
        self.write(self.head/'general/index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-12-10T00:00:00+05:30',categories=[]))
        self.run_gate()
    def test_inactive(self):
        self.ad['endDate']='2026-12-09'; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'Inactive campaign',self.run_gate)
    def test_completed_event(self):
        self.ad['event']={'date':'2026-12-09'}; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'Completed event',self.run_gate)
    def test_bad_contact(self):
        self.ad['contact']={'website':'http://example.com'}; self.feeds([self.ad]); self.assertRaisesRegex(ValueError,'HTTPS',self.run_gate)
    def test_orphan(self):
        self.feeds([self.ad]); (self.head/'general/advertisements.json').unlink(); self.assertRaisesRegex(ValueError,'Orphan',self.run_gate)
    def test_category_enabled(self):
        self.feeds([self.ad]); self.write(self.head/'general/categories/shopping.json',dict(schemaVersion=1,enabled=False,categoryId='shopping',advertisements=[self.ad])); self.assertRaisesRegex(ValueError,'Category enabled mismatch',self.run_gate)
    def online_gate(self):
        validate(self.base,self.head,['online/advertisements.json'],now=datetime.fromisoformat('2026-12-10T12:00:00+05:30'))
    def test_online_valid(self):
        self.feeds([self.ad], 'online'); self.online_gate()
    def test_online_cross_scope_duplicate(self):
        self.feeds([self.ad]); self.feeds([self.ad], 'online')
        self.assertRaisesRegex(ValueError,'Duplicate advertisement ID',self.online_gate)
    def test_online_all_scopes(self):
        self.feeds([self.ad]); self.feeds([dict(self.ad,id='ONL-1')], 'online'); self.feeds([dict(self.ad,id='PDK-1')], 'india/tamil-nadu/pudukkottai'); self.online_gate()
    def test_online_qa(self):
        self.feeds([dict(self.ad,id='QA-1')], 'online'); self.assertRaisesRegex(ValueError,'QA advertisement prohibited',self.online_gate)
    def test_online_private(self):
        self.ad['verification']['verifiedBy']='private'; self.feeds([self.ad], 'online'); self.assertRaisesRegex(ValueError,'verifiedBy',self.online_gate)
    def test_online_unverified(self):
        self.ad['verification']['isVerified']=False; self.feeds([self.ad], 'online'); self.assertRaisesRegex(ValueError,'Verification required',self.online_gate)
    def test_online_removal(self):
        self.write(self.base/'online/advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,id='OLD')]))
        self.feeds([self.ad], 'online'); self.assertRaisesRegex(ValueError,'Advertisement removal blocked',self.online_gate)
    def test_online_orphan(self):
        self.feeds([self.ad], 'online'); (self.head/'online/advertisements.json').unlink(); self.assertRaisesRegex(ValueError,'Orphan',self.online_gate)
    def test_online_mismatch(self):
        self.feeds([self.ad], 'online'); self.write(self.head/'online/categories/shopping.json',dict(schemaVersion=1,enabled=True,categoryId='shopping',advertisements=[])); self.assertRaisesRegex(ValueError,'Category feed content mismatch',self.online_gate)
    def test_online_expired_removal(self):
        self.write(self.base/'online/advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,endDate='2026-12-09')]))
        self.feeds([], 'online'); (self.head/'online/categories/shopping.json').unlink()
        self.write(self.head/'online/index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-12-10T00:00:00+05:30',categories=[])); self.online_gate()
    def test_empty_online_bootstrap(self):
        self.feeds([], 'online'); (self.head/'online/categories/shopping.json').unlink()
        self.write(self.head/'online/index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-01-01T00:00:00+00:00',categories=[]))
        paths=['online/advertisements.json','online/index.json']
        validate(self.base,self.head,paths)
        with self.assertRaisesRegex(ValueError,'Empty publication'): validate(self.base,self.head,paths+['general/index.json'])
        self.write(self.base/'online/advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[]))
        with self.assertRaisesRegex(ValueError,'Empty publication'): validate(self.base,self.head,paths)
    def nationwide_gate(self, scope='india/karnataka/mysuru'):
        validate(self.base,self.head,[scope+'/advertisements.json',scope+'/index.json',scope+'/categories/shopping.json'],
                 now=datetime.fromisoformat('2026-12-10T12:00:00+05:30'))

    def test_nationwide_catalog(self):
        scopes=district_scopes()
        self.assertEqual(len(scopes),790)
        self.assertEqual(len({s.split('/')[1] for s in scopes}),36)
        self.assertIn('india/karnataka/mysuru',scopes)
        self.assertIn('india/kerala/ernakulam',scopes)
        self.assertNotIn('india/tamil-nadu/mysuru',scopes)

    def test_nationwide_valid(self):
        self.feeds([self.ad],'india/karnataka/mysuru')
        self.feeds([dict(self.ad,id='TN-1')],'india/tamil-nadu/namakkal')
        self.feeds([dict(self.ad,id='KL-1')],'india/kerala/ernakulam')
        self.nationwide_gate()

    def test_nationwide_wrong_state_or_unknown_district(self):
        for scope in ('india/tamil-nadu/mysuru','india/karnataka/namakkal','india/unknown/mysuru'):
            with self.subTest(scope=scope):
                self.feeds([self.ad],scope)
                with self.assertRaisesRegex(ValueError,'Unauthorized file changes'):
                    self.nationwide_gate(scope)

    def test_nationwide_duplicate_cross_state(self):
        self.feeds([self.ad],'india/karnataka/mysuru')
        self.feeds([self.ad],'india/tamil-nadu/namakkal')
        with self.assertRaisesRegex(ValueError,'Duplicate advertisement ID'):
            self.nationwide_gate()

    def test_nationwide_qa_rejected(self):
        self.feeds([dict(self.ad,id='QA-IN-KA-MYS-900019')],'india/karnataka/mysuru')
        with self.assertRaisesRegex(ValueError,'QA advertisement prohibited'):
            self.nationwide_gate()

    def test_nationwide_private_rejected(self):
        self.ad['verification']['verifiedBy']='private'
        self.feeds([self.ad],'india/karnataka/mysuru')
        with self.assertRaisesRegex(ValueError,'verifiedBy'):
            self.nationwide_gate()

    def test_nationwide_index_mismatch(self):
        scope='india/karnataka/mysuru'
        self.feeds([self.ad],scope)
        p=self.head/scope/'index.json'; doc=json.loads(p.read_text())
        doc['categories'][0]['count']=2; self.write(p,doc)
        with self.assertRaisesRegex(ValueError,'Index mismatch'):
            self.nationwide_gate()

    def test_nationwide_active_removal(self):
        scope='india/karnataka/mysuru'
        self.write(self.base/scope/'advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,id='OLD')]))
        self.feeds([self.ad],scope)
        with self.assertRaisesRegex(ValueError,'Advertisement removal blocked'):
            self.nationwide_gate()

    def test_nationwide_expired_removal(self):
        scope='india/karnataka/mysuru'
        self.write(self.base/scope/'advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,endDate='2026-12-09')]))
        self.feeds([],scope)
        (self.head/scope/'categories/shopping.json').unlink()
        self.write(self.head/scope/'index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-12-10T00:00:00+05:30',categories=[]))
        self.nationwide_gate()

    def test_nationwide_scope_move_expired_rejected(self):
        old='india/tamil-nadu/namakkal'; target='india/karnataka/mysuru'
        self.write(self.base/old/'advertisements.json',dict(schemaVersion=1,enabled=True,advertisements=[dict(self.ad,endDate='2026-12-09')]))
        self.feeds([],old); (self.head/old/'categories/shopping.json').unlink()
        self.write(self.head/old/'index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-12-10T00:00:00+05:30',categories=[]))
        self.feeds([self.ad],target)
        with self.assertRaisesRegex(ValueError,'Scope move blocked'):
            self.nationwide_gate()

    def test_candidate_catalog_not_trusted(self):
        scope='india/karnataka/namakkal'
        self.feeds([self.ad],scope)
        self.write(self.head/'scripts/reference/districts.json',{'schemaVersion':1,'countryId':'india','districtsByState':{'karnataka':['namakkal']}})
        with self.assertRaisesRegex(ValueError,'Unauthorized file changes'):
            self.nationwide_gate(scope)

if __name__=='__main__': unittest.main()

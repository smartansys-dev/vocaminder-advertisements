import copy, json, tempfile, unittest
from pathlib import Path
from validate_public import validate

class PublicValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)/'base'; self.head=Path(self.tmp.name)/'head'
        self.write(self.base/'categories.json',{'categories':[{'id':'shopping','enabled':True}]})
        self.ad=dict(id='TEST-LOCAL-1',enabled=True,adType='native',priority=1,advertiser='Local fixture',advertiserId='ADV-1',category='shopping',startDate='2026-01-01',endDate='2027-01-01',content={l:{'title':'Fixture','description':'Local test'} for l in ('en','ta')},verification={'isVerified':True,'verifiedDate':'2026-01-01T00:00:00+00:00'})
    def write(self,p,d):
        p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(d),encoding='utf-8')
    def feeds(self,rows):
        f=dict(schemaVersion=1,enabled=True,advertisements=rows)
        self.write(self.head/'general/advertisements.json',f)
        self.write(self.head/'general/categories/shopping.json',dict(f,categoryId='shopping'))
        self.write(self.head/'general/index.json',dict(schemaVersion=1,enabled=True,updatedAt='2026-01-01T00:00:00+00:00',categories=[dict(id='shopping',file='categories/shopping.json',count=len(rows))]))
    def run_gate(self): validate(self.base,self.head,['general/advertisements.json'])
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
if __name__=='__main__': unittest.main()

import copy
from datetime import date
import unittest
from compose import build
from freshness import validate
from supplement import targets,merge

class SupplementTests(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-31'
        schools=[{'code':v,'site':f'https://{v}.example.edu/','name':v+'大学'} for v in ['a','b']]
        def sample(code,ok):
            item={'title':'大学生数学竞赛报名通知','summary':'全日制本科生可报名。报名截止2027年1月5日。','source':'教务处','url':f'https://{code}.example.edu/notice/1','published_at':'2026-12-20','verified_at':self.day if ok else '2026-12-30','stale':not ok}
            return dict(status='ok' if ok else 'stale',checkedAt=self.day,items=[item])
        legacy=dict(date=self.day,schools=[],notices={},jobs=[],projects=[])
        def snapshot(ok):
            return build(legacy,schools,dict(schools={'a':sample('a',ok),'b':sample('b',not ok)}),{},date.fromisoformat(self.day))
        self.old=snapshot(False)
        self.new=snapshot(True)
        self.new['generated_at']='2026-12-31T17:45:00+08:00'
        validate(self.old)
        validate(self.new)
    def test_scope(self):
        self.assertEqual(targets(self.old,self.day),['a'])
        self.assertEqual(targets(self.old,'2027-01-01'),['a','b'])
        with self.assertRaises(ValueError):targets(self.old,'2026-12-30')
        with self.assertRaises(ValueError):merge(self.old,self.new,['b'])
    def test_mobile_inputs_and_verified_rows_untouched(self):
        original=copy.deepcopy(self.old)
        out,updated=merge(self.old,self.new,['a'])
        self.assertEqual(self.old,original)
        self.assertEqual(updated,['a'])
        self.assertEqual(out['notices']['b'],self.old['notices']['b'])
        self.assertEqual(out['schools'][1],self.old['schools'][1])
        self.assertEqual(out['coverage']['verified_schools'],2)
        self.assertEqual(out['coverage']['cached_only_schools'],0)
        self.assertEqual({p['id'] for p in out['projects']},{p['id'] for p in self.old['projects']})
        self.assertTrue(all(not p.get('stale') for p in out['projects']))
        self.assertEqual(out['jobs'],self.old['jobs'])
        self.assertEqual(targets(out,self.day),[])
    def test_no_success_no_change(self):
        self.assertEqual(merge(self.old,self.old,['a']),(self.old,[]))
    def test_fail_before_downgrade(self):
        self.new['notices']['a'][0]['verified_at']='2026-12-30'
        with self.assertRaises(ValueError):merge(self.old,self.new,['a'])
if __name__=='__main__':unittest.main()

import copy
import unittest
from datetime import date

from compose import build, verified_deadline
from refresh import prior_state

class SnapshotTests(unittest.TestCase):
    def test_only_explicit_application_dates(self):
        for body,expected in [
            ('报名截止日期为2026年12月31日。','2026-12-31'),
            ('报名时间：即日起至2027年3月5日。','2027-03-05'),
            ('报名时间：2026年12月18日--2027年3月13日','2027-03-13'),
            ('报名时间:2026年12月16日-12月22日。','2026-12-22'),
            ('报名时间：2026年12月31日前。','2026-12-31'),
            ('发布日期为2026年12月8日。3月5日前完成。',None),
            ('报名时间2026年12月31日至1月3日',None),
            ('申请截止2027年2月30日',None),
            ('报名截止2027年2月3日。申请截止2027年2月4日。',None)]:
            with self.subTest(body=body):
                self.assertEqual(verified_deadline(body),expected)

    def test_school_status_and_carryover(self):
        base={'date':'2026-12-29','schools':[],'notices':{},'projects':[],'jobs':[],'exam':[],'contest':[],'grad':[],'sources':[]}
        school=[{'code':'a','name':'甲大学','site':'https://a.example.edu/'}]
        item={'title':'大学生数学竞赛报名通知','summary':'全日制本科生可报名。报名截止2027年1月5日。','source':'教务处','source_url':'https://a.example.edu/notice/','url':'https://a.example.edu/notice/1','published_at':'2026-12-22'}
        raw={'schools':{'a':{'status':'ok','checkedAt':'2026-12-30','items':[item],'sources':[]}}}
        first=build(base,school,raw,{},date(2026,12,30))
        self.assertEqual(first['schools'][0]['source_status'],'ready')
        self.assertEqual(first['notices']['a'][0]['id'],first['projects'][0]['id'])
        cached=prior_state(first)
        cached['schools']['a'].update(status='stale',checkedAt='2026-12-31')
        next_day=build(base,school,cached,{},date(2026,12,31))
        self.assertEqual(next_day['schools'][0]['source_status'],'stale')
        self.assertEqual(next_day['notices']['a'][0]['id'],first['notices']['a'][0]['id'])
        self.assertEqual(next_day['projects'][0]['deadline'],'2027-01-05')
        expired=build(base,school,cached,{},date(2027,1,6))
        self.assertEqual(expired['projects'],[])
        self.assertTrue(expired['notices']['a'])

if __name__=='__main__':
    unittest.main()


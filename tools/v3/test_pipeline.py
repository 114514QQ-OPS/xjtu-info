import unittest
from datetime import date, datetime

from compose import RULE_REVISION, TZ, build, verified_deadline
from refresh import prior_state, retain_details, up_to_date
from schedules import VERIFIED, annotate, expired, infer_application, review
from student_rules import classify_notice
from freshness import evidence, legacy_evidence, validate
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import refresh

class SnapshotTests(unittest.TestCase):
    def test_failed_run_leaves_the_last_file_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            dest=folder/'data/workspace-v3.json'
            legacy={'date':'2026-12-31','schools':[{'name':'甲','code':'a'}],'notices':{'a':[]},'projects':[],'jobs':[]}
            refresh.save(folder/'data/workspace-v2.json',legacy)
            refresh.save(dest,dict(legacy,schema=3))
            expected=dest.read_bytes()
            source=folder/'raw.json'
            refresh.save(folder/'schools.json',legacy['schools'])
            refresh.save(folder/'reviewed.json',{})
            for records in [{},{'a':{'status':'stale','items':[]}},{'a':{'status':'ok','items':[]}},
                            {'a':{'status':'ok','items':[{'url':'https://u.example.edu/x','title':'校报'}]}}]:
                refresh.save(source,{'schools':records})
                with patch.object(refresh,'HERE',folder),self.assertRaises(ValueError):
                    refresh.refresh(folder,source)
                self.assertEqual(dest.read_bytes(),expected)

    def test_column_success_cannot_refresh_yesterday(self):
        base={'date':'2026-12-31','schools':[],'notices':{},'projects':[],'jobs':[]}
        school=[{'code':'u','name':'测试大学','site':'https://test.example.edu/'}]
        item={'title':'大学生数学竞赛报名通知','source':'教务处','url':'https://test.example.edu/1','published_at':'2026-12-22','summary':'在校学生报名，报名截止2027年2月1日。','verified_at':'2026-12-30',
              'reviewed':{'keep':True,'category':'科技竞赛','opportunity':'竞赛','scope':'school','reason':'报名'}}
        raw={'schools':{'u':{'checkedAt':'2026-12-31','status':'ok','items':[]}}}
        indexed={'u':{'items':[item]}}
        feed=build(base,school,raw,indexed,date(2026,12,31))
        validate(feed)
        self.assertEqual(feed['coverage']['readable'],1)
        self.assertEqual(feed['coverage']['verified_schools'],0)
        self.assertEqual(feed['schools'][0]['source_status'],'stale')
        self.assertEqual(feed['schools'][0]['fetched'],'2026-12-30')
        self.assertTrue(feed['projects'][0]['stale'])
        self.assertFalse(feed['notices']['u'][0]['is_new'])
        raw['schools']['u']['items']=[dict(item,verified_at='2026-12-31',url='https://test.example.edu/2',title='大学生物理竞赛报名通知')]
        mixed=build(base,school,raw,indexed,date(2026,12,31))
        validate(mixed)
        self.assertEqual(mixed['coverage']['mixed_schools'],1)
        self.assertEqual(mixed['coverage']['cached_notices'],1)
        self.assertEqual(mixed['coverage']['verified_notices'],1)
        self.assertTrue(mixed['schools'][0]['partial'])
        cached=prior_state(mixed)
        campus=cached['schools']['u']
        campus.update(status='ok',checkedAt='2027-01-01',lastSuccessAt='2027-01-01')
        tomorrow=build(base,school,cached,indexed,date(2027,1,1))
        validate(tomorrow)
        self.assertEqual(tomorrow['coverage']['cached_notices'],2)
        self.assertEqual(tomorrow['schools'][0]['fetched'],'2026-12-31')
        self.assertFalse(any(n.get('is_new') for n in tomorrow['notices']['u']))

    def test_newer_input_and_same_url(self):
        day='2026-12-31'
        item={'url':'https://u.example.edu/news/1','title':'大学生数学竞赛报名通知','published_at':'2026-12-25',
              'source':'教务处','summary':'在校学生可报名。报名截止2027年1月15日。','is_new':True}
        school={'code':'u','name':'测试大学','ok':True,'fetched':day}
        base={'date':day,'schools':[school],'notices':{'u':[dict(item,id='notice1',events=[])]},'projects':[],'jobs':[]}
        with tempfile.TemporaryDirectory() as td:
            raw=Path(td)/'data/u/raw.json'
            raw.parent.mkdir(parents=True)
            raw.write_text(json.dumps({'items':[item],'fetched_at':'2026-12-30'}),encoding='utf8')
            legacy_evidence(Path(td),base)
        old=base['notices']['u'][0]
        self.assertEqual(evidence(old,'legacy',school,{},day),('2026-12-30',False))
        current={'schools':{'u':{'checkedAt':day,'status':'ok','items':[dict(item,id='notice1')]}}}
        f=build(base,[{'code':'u','name':'测试大学'}],current,{},date.fromisoformat(day))
        validate(f)
        self.assertEqual(len(f['notices']['u']),1)
        self.assertEqual(f['notices']['u'][0]['verified_at'],day)
        self.assertFalse(f['notices']['u'][0].get('stale'))
        self.assertFalse(evidence({'stale':True},'campus',school,current['schools']['u'],day)[1])
        self.assertFalse(evidence({'verified_at':'2027-01-01'},'reviewed',school,{},day)[1])
        self.assertFalse(evidence({'stale':True,'verified_at':day},'campus',school,current['schools']['u'],day)[1])
        self.assertFalse(evidence({},'campus',school,{'status':'ok','checkedAt':'2026-12-30'},day)[1])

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

    def test_clock_and_full_article(self):
        body='赛事介绍。'*210+'报名截止时间为2027年1月15日中午12:00，比赛时间为2027年3月2日。'
        row=infer_application(body)
        self.assertEqual(row['deadline_time'],'12:00')
        self.assertFalse(expired(row,datetime(2027,1,15,11,59,tzinfo=TZ)))
        self.assertTrue(expired(row,datetime(2027,1,15,12,0,tzinfo=TZ)))
        self.assertTrue(expired(infer_application('报名时间：2027年1月8日前。'),datetime(2027,1,8,tzinfo=TZ)))
        self.assertFalse(expired(infer_application('报名截止2027年1月8日。'),datetime(2027,1,8,23,59,tzinfo=TZ)))
        self.assertEqual(infer_application('报名时间：2026年12月3日—2027年1月10日下午5时前。')['deadline_time'],'17:00')

    def test_ambiguous_and_non_student_deadlines(self):
        for body in ['教师报名截止2027年1月10日','企业报名截止2027年1月7日。学生免报名。','报名截止2027年3月7日24:00',
                     '申请截止2027年2月2日，美国时间。','学生报名截止2027年2月1日。现延期至2027年2月3日。',
                     '校赛时间2027年4月4日，报名时间另行通知。','报名时间：2026年12月30日-1月2日。']:
            with self.subTest(body=body):
                self.assertEqual(infer_application(body),{})

    def test_application_gate_and_archived_notices(self):
        row={'deadline':'2026-12-01','events':[['2026-12-01','','校内报名'],['2027-02-28','','系统提交']]}
        self.assertTrue(expired(row,datetime(2026,12,31,tzinfo=TZ)))
        self.assertFalse(expired({'events':[['2026-12-12','','已举行的讲座']]},datetime(2026,12,31,tzinfo=TZ)))
        annotate(row,{'state':'conflict'})
        self.assertNotIn('deadline',row)
        self.assertFalse(row['events'])

    def test_review_scoped_to_article(self):
        for url,rule in VERIFIED.items():
            with self.subTest(url=url):
                source={'url':url,'published_at':rule['published_at']}
                self.assertEqual(review(source,rule['school']),rule)
                self.assertFalse(review({**source,'published_at':'2099-01-01'},rule['school']))
                self.assertFalse(review(source,'unrelated'))
                events=rule.get('events',[])
                self.assertEqual([e[0] for e in events],sorted(e[0] for e in events))
                for event in events:
                    date.fromisoformat(event[0])
                    for t in event[3:5]:
                        if t:datetime.strptime(t,'%H:%M')
                if rule.get('deadline'):
                    self.assertIn(rule['deadline'],[e[0] for e in events])
                    if rule.get('deadline_time'):
                        self.assertTrue(any(e[0]==rule['deadline'] and len(e)>3 and e[3]==rule['deadline_time'] for e in events))

    def test_update_order_and_retry(self):
        day='2027-01-01'
        legacy={'date':day}
        previous={'date':day,'legacy_date':day,'coverage':{'notices':1},'rules_revision':RULE_REVISION}
        self.assertTrue(up_to_date(previous,legacy,day))
        self.assertFalse(up_to_date(dict(previous,input_revision='v1'),dict(legacy,_revision='v2'),day))
        self.assertTrue(up_to_date(dict(previous,input_revision='v2'),dict(legacy,_revision='v2'),day))
        for delta in [{'date':'2026-12-31'},{'legacy_date':'2026-12-31'},{'coverage':{}},{'rules_revision':'stale'}]:
            self.assertFalse(up_to_date({**previous,**delta},legacy,day))

    def test_admin_and_recap(self):
        for title in ['关于做好2027年本科生学科竞赛申报工作的通知','我校组织2027届毕业生赴某大学参加联盟招聘会',
                      '关于开展毕业生离校宿舍专项检查及封存工作的通知','学校推普团队获社会实践优秀团队并收到来信表扬']:
            self.assertFalse(classify_notice(title,'请学生报名')['keep'])
        self.assertTrue(classify_notice('关于开展大学生数学竞赛报名的通知','全日制本科生可报名。')['keep'])

    def test_same_article_fallback(self):
        common={'school_code':'a','url':'https://a.example.edu/notice/1','published_at':'2026-12-20','title':'答疑安排'}
        before={'notices':{'a':[dict(common,excerpt='摘录',summary='摘要',atts=[{'url':'https://a.example.edu/a.pdf'}],deadline='2026-12-20')]}}
        cached=dict(common,stale=True)
        current=dict(common,summary='新摘要')
        different=dict(common,stale=True,published_at='2026-12-22')
        retain_details({'notices':{'a':[cached,current]},'projects':[different]},before)
        self.assertEqual(cached['excerpt'],'摘录')
        self.assertTrue(cached['atts'])
        self.assertNotIn('deadline',cached)
        self.assertEqual(current['summary'],'新摘要')
        self.assertNotIn('excerpt',current)
        self.assertNotIn('excerpt',different)
        event={'deadline':'2027-01-09','before_date':True}
        annotate(event,{'events':[['2027-01-08','','答疑']]})
        self.assertNotIn('deadline',event)
        self.assertNotIn('before_date',event)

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
        cached['schools']['a']['retired']=[item['url']]
        removed=build(base,school,cached,{'a':{'items':[item]}},date(2026,12,31))
        self.assertFalse(removed['projects'])
        self.assertFalse(removed['notices']['a'])

class EditorialRegressionTests(unittest.TestCase):
    def test_current_student_actions_with_administrative_titles(self):
        for subject,body in [
                ('关于预订第二学期春季教材的通知','各班教材负责人统一预订，不接受单独个人预订。'),
                ('本科生形势与政策线上课开课通知','请同学们完成视频后的作业。'),
                ('关于启动本科生劳动教育的通知','本科生需完成32学时方可毕业。')]:
            self.assertTrue(classify_notice(subject,body)['keep'])
        self.assertFalse(classify_notice('关于预订春季教材的通知','各院系请统一报送教材目录。')['keep'])

    def test_employer_only_and_student_instructions_differ(self):
        name='2027届毕业生综合类双选会邀请函'
        office='尊敬的用人单位，请提前报名，每家参会单位限两人。'
        self.assertFalse(classify_notice(name,office)['keep'])
        for text in ['学生参会方式：请扫码登录。','求职者参会方式：请选择岗位。']:
            self.assertTrue(classify_notice(name,office+text)['keep'])

    def test_accounting_and_recaps_are_not_calls_for_entries(self):
        from student_rules import non_student_topic
        for title in ['关于划拨省级大学生创新训练计划项目经费的通知','创业学院一行参加骨干培训班','以心迎新 共启新程 | 2026级新生报到现场']:
            self.assertTrue(non_student_topic(title))
        self.assertFalse(non_student_topic('新生报到现场办理流程及注意事项'))
        self.assertFalse(non_student_topic('大学生创新训练计划项目申报通知'))

    def test_reviewed_schedule_mirrors_and_conflicts(self):
        mirror=VERIFIED['https://jiaowu.nwpu.edu.cn/info/1158/31298.htm']
        self.assertEqual(len(mirror['events']),9)
        self.assertEqual(mirror['events'],VERIFIED['https://jiaowu.nwpu.edu.cn/info/1164/31288.htm']['events'])
        for code in ('6647','6657'):
            link='https://iceo.xisu.edu.cn/info/1061/'+code+'.htm'
            row=dict(url=link,published_at='2026-12-31',events=[],deadline='2027-03-11')
            self.assertFalse(review(row,'other'))
            annotate(row,review(row,VERIFIED[link]['school']))
            self.assertNotIn('deadline',row)
            self.assertEqual(row['date_status'],'conflict')
        events=VERIFIED['https://jwc.xjtu.edu.cn/info/1093/10751.htm']['events']
        self.assertEqual(len(events),10)
        self.assertFalse(any(e[1]=='创新港' and e[3]=='19:00' for e in events))

    def test_only_confirmed_reposts_merge(self):
        from compose import merge_reposts
        base=dict(related_project_id='opp_tt',school_code='xjtu')
        a=dict(base,url='https://jwc.xjtu.edu.cn/info/1091/10697.htm',source='教务处')
        b=dict(base,url='https://tuanwei.xjtu.edu.cn/passage?id=4820',source='校团委')
        extra=dict(base,url='https://example.edu.cn/addendum')
        self.assertEqual(merge_reposts([b,extra,a]),[extra,a])
        self.assertEqual(a['res'][0]['url'],b['url'])
        self.assertEqual(merge_reposts([dict(a,stale=True),b]),[b])

if __name__=='__main__':
    unittest.main()


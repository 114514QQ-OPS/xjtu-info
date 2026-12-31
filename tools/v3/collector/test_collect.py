"""Network-independent checks for publication dates, article identity and link boundaries."""
import unittest
import ssl
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from lxml import html
import collect as crawler
from collect import DATE, article, candidates, safe_link

BASE='https://jwc.example.edu.cn/tzgg/'
ALLOWED={'example.edu.cn'}

class CollectorTests(unittest.TestCase):
    def test_cache_must_not_cross_midnight(self):
        midday=crawler.dt.datetime.fromisoformat('2026-12-31T23:59:00+08:00').timestamp()
        with patch.object(crawler.time,'time',return_value=midday+120),patch.object(crawler,'NOW',return_value='2027-01-01T00:01:00+08:00'):
            self.assertFalse(crawler.current_cache({'time':midday},8*3600))
            self.assertTrue(crawler.current_cache({'time':midday+100},8*3600))
            self.assertFalse(crawler.current_cache({'time':midday+125},8*3600))

    def test_bounded_retry(self):
        reader=crawler.Reader({},ALLOWED,Path('.'),0)
        with patch.object(reader,'_fetch',side_effect=[TimeoutError(),('text',BASE)]),patch.object(crawler.time,'sleep'):
            self.assertEqual(reader.fetch(BASE),('text',BASE))
            self.assertEqual(reader.retries,1)
        for code in [401,403,404,410,429,503]:
            exc=urllib.error.HTTPError(BASE,code,'response',{'Retry-After':'60'} if code==503 else {},None)
            with patch.object(reader,'_fetch',side_effect=exc) as fetch:
                with self.assertRaises(urllib.error.HTTPError):reader.fetch(BASE)
                self.assertEqual(fetch.call_count,1)
        with patch.object(reader,'_fetch',side_effect=TimeoutError()) as fetch,patch.object(crawler.time,'sleep'):
            with self.assertRaises(TimeoutError):reader.fetch(BASE)
            with self.assertRaises(TimeoutError):reader.fetch(BASE)
            self.assertEqual(fetch.call_count,3)

    def test_rules_unreachable_vs_denied(self):
        for issue,expected in [(TimeoutError(),'规则页响应超时'),(ssl.SSLCertVerificationError(),'规则页证书校验失败')]:
            reader=crawler.Reader({},ALLOWED,Path('.'),0)
            with patch.object(reader,'fetch',side_effect=issue) as call:
                with self.assertRaisesRegex(ValueError,expected):reader.page(BASE)
                self.assertEqual(call.call_count,1)
        reader=crawler.Reader({},ALLOWED,Path('.'),0)
        with patch.object(reader,'fetch',return_value=('User-agent: *\nDisallow: /',BASE)) as call:
            with self.assertRaisesRegex(ValueError,'站点限制采集'):reader.page(BASE)
            self.assertEqual(call.call_count,1)

    def test_known_official_section_used_when_home_fails(self):
        page_url=BASE+'list.htm'
        old={'url':BASE+'previous.htm','source_url':page_url,'title':'关于选课安排的通知','source':'教务处','published_at':DATE.isoformat()}
        tried=[]
        def page(url):
            tried.append(url)
            raise ValueError('响应超时')
        cfg=SimpleNamespace(cache=Path('.'),fresh_hours=0,pages=2,articles=2)
        with patch.object(crawler.Reader,'page',side_effect=page):
            record=crawler.collect({'code':'a','name':'测试大学','site':BASE},{'items':[old]},cfg,{})
        self.assertEqual(tried,[BASE,page_url])
        self.assertEqual(record['diagnostics']['failures'],{'响应超时':2})
        self.assertEqual(record['status'],'stale')

    def test_school_links(self):
        self.assertEqual(safe_link('../info/1/21.htm',BASE,ALLOWED),'https://jwc.example.edu.cn/info/1/21.htm')
        for url in ['https://example.edu.cn.external.org/a','https://example.edu.cn@outside.org/', 'file:///a','javascript:alert(1)','/login/index','/attachment.pdf']:
            self.assertEqual(safe_link(url,BASE,ALLOWED),'')

    def test_date_does_not_come_from_event_in_title(self):
        year=DATE.year
        title=f'关于{year}年1月2日竞赛报名的通知'
        tree=html.fromstring(f'<ul><li><a href="/info/10/12345.htm">{title}</a><span>{year}-01-01</span></li></ul>')
        rows=candidates(tree,BASE,ALLOWED)
        self.assertEqual(rows[0][1],str(year)+'-01-01')

    def test_article_metadata(self):
        tree=html.fromstring('<html><head><title>关于选课安排的通知-某某大学</title><meta name="PubDate" content="2026-11-02"></head><body><h1>关于选课安排的通知</h1><div id="vsb_content"><p>同学可以在官网查询具体选课安排。</p><table><tr><td>归档名单</td></tr></table></div></body></html>')
        self.assertEqual(article(tree,'关于选课安排的通知'),('关于选课安排的通知','同学可以在官网查询具体选课安排。','2026-11-02'))

    def test_wrong_detail_rejected(self):
        self.assertIsNone(article(html.fromstring('<html><title>学校首页</title><body>页面不存在</body></html>'),'关于校内考试报名的通知'))

    def test_timeout_preserves_prior_date(self):
        original={'url':BASE+'one.htm','title':'关于校内竞赛报名的通知','published_at':DATE.isoformat(),'source':'教务处','source_url':BASE}
        prev={'items':[original],'lastSuccessAt':'2026-06-01','sources':[]}
        config=SimpleNamespace(cache=Path('.'),fresh_hours=0,pages=3,articles=2)
        with patch.object(crawler.Reader,'page',side_effect=ValueError('响应超时')):
            result=crawler.collect({'code':'test','name':'某某大学','site':BASE},prev,config,{})
        self.assertEqual(result['status'],'stale')
        self.assertEqual(result['lastSuccessAt'],prev['lastSuccessAt'])
        self.assertEqual(result['items'][0]['url'],original['url'])
        self.assertTrue(result['items'][0]['stale'])

if __name__=='__main__':
    unittest.main()

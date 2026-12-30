"""Network-independent checks for publication dates, article identity and link boundaries."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from lxml import html
import collect as crawler
from collect import DATE, article, candidates, safe_link

BASE='https://jwc.example.edu.cn/tzgg/'
ALLOWED={'example.edu.cn'}

class CollectorTests(unittest.TestCase):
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

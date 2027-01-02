"""Discover and fetch public links within each university's verified web domain."""
import argparse
import concurrent.futures
from collections import Counter
from contextlib import contextmanager
import datetime as dt
import hashlib
import json
import os
import re
import ssl
import socket
import sys
import tempfile
import time
import unicodedata
import zlib
import urllib.error
import urllib.parse as up
import urllib.request as uri
import urllib.robotparser as ur
from pathlib import Path
from lxml import html

HERE = Path(__file__).resolve().parent
DATE = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
NOW = lambda:dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec='seconds')
sys.path.insert(0,str(HERE.parent/'rules'))
try:
    from student_rules import classify_notice
except ImportError:
    classify_notice=None

UA = 'CampusNoticeIndex/3.0 (+https://114514qq-ops.github.io/xjtu-info/)'
BLOCKED = {'zhongzhao.org.cn','qq.com','weixin.qq.com','github.com','baidu.com','163.com','edu.cn','com.cn','org.cn','net.cn','sn.cn'}
ORG_SUFFIX = {'edu.cn','com.cn','net.cn','org.cn','sn.cn','ac.cn','gov.cn'}
FNAME = re.compile(r'\.(?:pdf|pptx?|docx?|jpe?g|png|zip|rar|xlsx?|woff2?|js|css|mp4|gif|svg|rtf|ico|mp3|7z|exe|aspnet)$',re.I)
SKIPPATH = re.compile(r'/(?:admin|login(?:_[^/]*)?|authserver|sso|oauth|logout|vpn|cas|wengine-auth|human-verify|captcha|wp-login|system/_content|system/go.jsp)(?:/|\b)',re.I)
NOTICE = re.compile(r'通知公告|公告通知|教务通知|教学通知|通知通告|学生公告|学生通知|综合通知|通知栏|下载中心|公示公告|通知公示|公告公示|学校公告|校园公告|通知|通告|考试安排')
DEPT = re.compile(r'教务处|教务部|本科生院|本科生教育|本科教学|学生工作部|学生工作处|学生处|学工部|学工处|团委|国际交流|创新创业学院|校团委|国际合作与交流处|招生就业处|就业指导中心')
ORG = re.compile(r'^机构设置$|^组织机构$|^管理机构$|^党政机构$|^职能部门$|^机构导航$|^二级部门$|^机构一览$|^管理部门$|^部门网站$')
CAND = re.compile(r'预订.{0,22}教材|线上课开课|报名|申报|选拔|补选|选课|补考|缓考|考试|准考证|参赛|竞赛|大赛|招募|研究生|大学生|本科生|专科生|毕业生|学位|高职|学生证|毕业|资助|奖学金|助学|公派|交换生|留学|创业|实习|夏令营|征集|创新训练|招新|实践活动|报到|缴费|学分认定|普通话|体测|四六级|四、六级|转专业|讲座|各位同学')
NOISE = re.compile(r'采购|中标|招标|邀请招标|成交公告|合同公告|开标|比选公告|征集供应商|施工|调研座谈|中心组|党委理论|院长论坛|考察交流|慰问|教师招聘|师资招聘|教师教学竞赛|教师教学创新|教师培训|教职工|师德师风|教改项目|教学成果奖|教学改革研究|教师资格认定|采购意向|人才招聘|引进人才|职称评审')
STORY = re.compile(r'圆满|隆重|成功举行|成功举办|顺利召开|顺利举行|举办了|新闻动态|获佳绩|荣获|巡察|召开.*会议|座谈会在|推进会在|调研|签约仪式|活动纪实|赛场风采|喜讯|微视频|喜报')
DATE_PAT = re.compile(r'(?<!\d)(20[12]\d)\s*[年./-]\s*(0?[1-9]|1[0-2])\s*[月./-]\s*(0?[1-9]|[12]\d|3[01])(?:日)?(?!\d)')
ATTR = re.compile(r'(?:info|content|show|article|detail|view|page|news|disparticle|t20\d\d)[-/_.]?\d|/(?:info|20\d\d|content|article|news)/|/(?:\d{3,}|\w{24,})\.(?:s?html?|aspx?)|[?&](?:id|articleid|wbnewsid|newsid|contentid)=\d+',re.I)
DEPT_HOST = re.compile(r'^(jwc|jxb|bkjy|jwch|jw|xgc|xgb|xsc|xsb|tw|tuanwei|xuegong|cxcy|jwb|xsgzc|sxtw|xszz|gjc|bk|jwk|bksy|bks|jwcgl)(?:\.|\d)',re.I)

def short(text): return re.sub(r'\s+',' ',text or '').strip()
def read_json(path, default):
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default

def atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.'+path.stem+'-',suffix='.tmp',mode='w',encoding='utf8',delete=False) as fp:
            temp=Path(fp.name)
            json.dump(data,fp,ensure_ascii=False,separators=(',',':'))
        os.replace(temp,path)
    finally:
        if temp and temp.exists():temp.unlink()

@contextmanager
def run_lock(out):
    """Release on process exit, including interruption, on both Windows and Linux."""
    path=out.with_suffix(out.suffix+'.lock')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as fp:
        try:
            if os.name=='nt':
                import msvcrt
                if fp.tell()==0:fp.write(b'0');fp.flush()
                fp.seek(0)
                msvcrt.locking(fp.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise SystemExit('此输出已有采集任务运行，请等待其完成。') from None
        yield

def domain(url):
    host=up.urlsplit(url).hostname or ''
    allparts=host.lower().strip('.').split('.')
    n=3 if '.'.join(allparts[-2:]) in ORG_SUFFIX else 2
    return '.'.join(allparts[-n:])

def safe_link(url,base,allowed):
    try:
        a=up.urlsplit(up.urljoin(base,url.strip()))
        host=a.hostname or ''
        if a.scheme not in ('http','https') or a.username or a.password or a.port not in (None,80,443):return ''
        if not re.fullmatch(r'[a-z\d.-]+',host,re.I) or '/' not in (a.path or '/') or SKIPPATH.search(a.path) or FNAME.search(a.path):return ''
        if re.search(r'(?:^|&)(?:access_token|token|sessionid|jsessionid|ticket|captcha|password)=',a.query,re.I):return ''
        if not any(host==v or host.endswith('.'+v) for v in allowed):return ''
        return up.urlunsplit((a.scheme,a.netloc,a.path or '/',a.query,''))
    except ValueError:return ''

class SchoolRedirect(uri.HTTPRedirectHandler):
    def __init__(self, allowed): self.allowed=allowed
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not safe_link(newurl,req.full_url,self.allowed):raise ValueError('跳转到站外或登录页')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def pubdate(s):
    m=DATE_PAT.search(s or '')
    if m:
        try:return dt.date(*map(int,m.groups())).isoformat()
        except ValueError:return ''
    return ''

def current_cache(saved,fresh):
    if not saved or not isinstance(saved.get('time'),(int,float)):return False
    if not 0<=time.time()-saved['time']<fresh:return False
    recorded=dt.datetime.fromtimestamp(saved['time'],dt.timezone(dt.timedelta(hours=8)))
    return recorded.date().isoformat()==NOW()[:10]

def links(tree,base,allowed):
    output={}
    for a in tree.xpath('//a[@href]'):
        url=safe_link(a.get('href') or '',base,allowed)
        label=short(a.get('title') or a.text_content())
        if not a.get('title') and (len(label)>58 or pubdate(label)):
            for node in a.xpath('.//h2|.//h3|.//h4|.//*[contains(concat(" ",normalize-space(@class)," ")," title ")]'):
                heading=short(node.text_content())
                if 6<=len(heading)<=130:
                    label=heading
                    break
        if not url or not label or url==base: continue
        label=re.sub(r'^(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2})\s*','',label)
        item=(label[:205],url,a)
        if url not in output or len(item[0])>len(output[url][0]):output[url]=item
    return list(output.values())

def failure_kind(exc):
    """Use bounded reason codes. Never log server text, query strings or identifiers from a page."""
    if isinstance(exc,urllib.error.HTTPError):
        return 'HTTP '+str(exc.code)
    reason=getattr(exc,'reason',exc)
    if isinstance(reason,TimeoutError):return '响应超时'
    if isinstance(reason,socket.gaierror):return '域名解析失败'
    if isinstance(reason,ssl.SSLCertVerificationError):return '证书校验失败'
    if isinstance(reason,ssl.SSLError):return 'TLS 连接失败'
    if isinstance(reason,ConnectionResetError):return '连接重置'
    if isinstance(reason,ConnectionRefusedError):return '连接被拒绝'
    if isinstance(reason,OSError):return '网络连接失败'
    return '请求异常'

def public_reason(error):
    s=str(error)
    if re.fullmatch(r'[\u4e00-\u9fff A-Z，]{1,32}(?:\d{3})?',s):return s
    return '页面解析异常'

class Reader:
    def __init__(self,school,allowed,cache,fresh):
        self.allowed=allowed
        self.open=uri.build_opener(SchoolRedirect(allowed))
        self.policies={}
        self.policy_errors={}
        self.retries=0
        self.last={}
        self.delays={}
        self.cache=cache
        self.fresh=fresh
        self.school=school
        self.memory={}
    def fetch(self,url,maxbytes=1800000):
        try:return self._fetch(url,maxbytes)
        except OSError as e:
            transient=failure_kind(e) in {'响应超时','连接重置','网络连接失败','域名解析失败','HTTP 502','HTTP 503','HTTP 504'}
            if not transient or self.retries>=2 or (getattr(e,'headers',None) and e.headers.get('Retry-After')):raise
            self.retries+=1
            time.sleep(1.5)
            return self._fetch(url,maxbytes)
    def _fetch(self,url,maxbytes):
        host=up.urlsplit(url).netloc
        since=time.monotonic()-self.last.get(host,0)
        delay=self.delays.get(host,0.3)
        if since<delay:time.sleep(delay-since)
        self.last[host]=time.monotonic()
        req=uri.Request(url,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,text/plain;q=0.8','Accept-Encoding':'identity'})
        with self.open.open(req,timeout=8) as resp:
            ctype=resp.headers.get_content_type()
            if ctype not in ('text/html','text/plain','application/xhtml+xml','application/octet-stream'):raise ValueError('非网页')
            data=resp.read(maxbytes+1)
            if len(data)>maxbytes:raise ValueError('页面过大')
            encoding=resp.headers.get('Content-Encoding','').lower()
            zlib_header=len(data)>2 and data[0]==120 and int.from_bytes(data[:2],'big')%31==0
            if data.startswith(b'\x1f\x8b') or zlib_header or encoding in ('gzip','deflate'):
                try:
                    stream=zlib.decompressobj(47 if data.startswith(b'\x1f\x8b') or encoding=='gzip' else zlib.MAX_WBITS)
                    data=stream.decompress(data,maxbytes+1)
                    if len(data)>maxbytes or stream.unconsumed_tail:raise ValueError('页面过大')
                except zlib.error:raise ValueError('无法解码响应')
            enc=resp.headers.get_content_charset()
            if not enc or enc.lower() in ('iso-8859-1','us-ascii'):
                match=re.search(rb'charset=["\x27 ]*([\w-]+)',data[:10000],re.I)
                enc=match.group(1).decode() if match else 'utf-8'
            try:text=data.decode(enc)
            except (LookupError,UnicodeError):
                try:text=data.decode('utf-8')
                except UnicodeError:text=data.decode('gb18030','replace')
            return text,resp.geturl()
    def allowed_path(self,url):
        p=up.urlsplit(url);origin=f'{p.scheme}://{p.netloc}'
        if origin not in self.policies:
            try:
                text,_=self.fetch(origin+'/robots.txt',100000)
                policy=ur.RobotFileParser()
                policy.parse(text.splitlines() if 'User-agent' in text or 'user-agent' in text.lower() else [])
                self.policies[origin]=policy
                rate=policy.request_rate(UA)
                delay=max(policy.crawl_delay(UA) or 0,rate.seconds/rate.requests if rate and rate.requests>0 else 0,0.3)
                if delay<=12:self.delays[p.netloc]=delay
                else:self.policies[origin]=False
            except urllib.error.HTTPError as e:
                self.policies[origin]=400<=e.code<500 and e.code not in (401,403,429)
                if not self.policies[origin]:self.policy_errors[origin]='规则页'+failure_kind(e)
            except (OSError,ValueError) as e:
                self.policies[origin]=False
                self.policy_errors[origin]='规则页'+(failure_kind(e) if isinstance(e,OSError) else public_reason(e))
        v=self.policies[origin]
        return v if isinstance(v,bool) else v.can_fetch(UA,url)
    def page(self,url):
        if url in self.memory:return self.memory[url]
        cache=self.cache/(hashlib.sha256(url.encode()).hexdigest()+'.json')
        try:
            saved=read_json(cache,{})
            if current_cache(saved,self.fresh) and re.search(r'<(?:!doctype|html|head|meta|title|div|body|script|a\s)',saved.get('text','')[:10000],re.I):
                tree=html.fromstring(saved['text'],base_url=saved['url']);pair=(tree,saved['url'])
            else:
                if not self.allowed_path(url):
                    p=up.urlsplit(url)
                    raise ValueError(self.policy_errors.get(p.scheme+'://'+p.netloc,'站点限制采集'))
                text,final=self.fetch(url)
                if re.search(r'请输入验证码|完成安全验证|教务管理系统登录|正在进行浏览器环境检查',text[:8000]) and len(text)<18000:raise ValueError('登录或验证页面')
                tree=html.fromstring(text,base_url=final)
                if tree is None:raise ValueError('空页面')
                atomic(cache,{'time':time.time(),'url':final,'text':text})
                pair=(tree,final)
            self.memory[url]=pair
            return pair
        except Exception as e:
            if isinstance(e,ValueError):msg=public_reason(e)
            else:msg=failure_kind(e)
            raise ValueError(msg) from None

def seed_score(label,url):
    host=up.urlsplit(url).hostname or ''
    if len(label)>24 or NOISE.search(label) or any(v in label for v in ('招聘','校友','招生简章','招标','媒体','预决算','廉政','采购','财务','VPN','登录','网办','招生网','就业网')):return 0
    if any(name in label for name in ('机构简介','教师服务','部门简介','后台','办公自动化','办公系统','管理系统','教学管理平台','OA系统')):return 0
    if label in ('通知公告','公告通知','教务通知','通知通告','教学通知','学生通知','学工信息','学工动态','信息公告','学校公告','学生相关','竞赛专区','学科竞赛','学生事务'):return 104
    if ATTR.search(up.urlsplit(url).path+'?'+up.urlsplit(url).query):return 0
    if NOTICE.search(label) and len(label)<=10:return 102 if '通知' in label else 79
    if DEPT.search(label):return 89 if '教务' in label or '本科生院' in label else 75
    if DEPT_HOST.search(host) and up.urlsplit(url).path in ('','/','/index.htm','/index.html') and re.search(r'首页|本科|学生|教务|团委',label):return 71
    if ORG.search(label):return 50
    if label in ('学生工作','团学工作','教务管理','教学管理','教学工作','国际交流与合作','教学动态','学生服务','学工动态','学生事务'):return 61
    return 0

def candidates(tree,base,allowed):
    results=[]
    for label,url,a in links(tree,base,allowed):
        if len(label)<7 or len(label)>180 or not CAND.search(label) or NOISE.search(label) or STORY.search(label):continue
        address=up.urlsplit(url)
        if not ATTR.search(address.path+'?'+address.query) and not (
            len(label)>=12 and (CAND.search(label) and (address.query or re.search(r'/[^/]+\.(?:s?html?|php|aspx?)$',address.path,re.I)))
        ):continue
        date=''
        for anc in [a,a.getparent(),a.getparent().getparent() if a.getparent() is not None else None]:
            if anc is None or len(anc.xpath('.//a'))>3:continue
            around=short(anc.text_content())
            for inner in (label,short(a.get('title',''))):
                if inner:around=around.replace(inner,'')
            date=pubdate(around)
            if date:break
        if date and (date>DATE.isoformat() or date<(DATE-dt.timedelta(days=400)).isoformat()):continue
        score=2 if re.search(r'报名|选拔|选课|考试安排|竞赛|实习|交换生|学生证|征集|招募',label) else 0
        if classify_notice and classify_notice(label)['keep']:score+=6
        if date:
            age=(DATE-dt.date.fromisoformat(date)).days
            score+=4 if age<=45 else 2 if age<=185 else -3
        results.append((score,date,label,url))
    return results

def article(tree, preliminary):
    for bad in tree.xpath('//script|//style|//noscript|//nav|//footer|//header'):bad.drop_tree()
    heads=[short(el.text_content()) for el in tree.xpath('//h1|//h2|//h3|//*[@class="arti_title"]') if 7<=len(short(el.text_content()))<170]
    page_title=short(''.join(tree.xpath('//title/text()')))
    a=next((h for h in heads if preliminary[:7] in h or h[:7] in preliminary),None)
    for meta in tree.xpath('//meta[@content]'):
        if meta.get('name','').lower() in ('articletitle','article_title','title','og:title') or meta.get('property')=='og:title':
            candidate=short(meta.get('content',''))
            if candidate.startswith(preliminary[:7]):a=candidate;break
    if not a and preliminary[:7] not in page_title and not any(preliminary[:7] in short(el.text_content()) for el in tree.xpath('//main|//article|//div[@class="title"]')[:15]):
        return None
    title=a or preliminary
    if not a and page_title:
        clean=re.split(r'\s*[-_|—]\s*(?=[^-_|—]*(?:大学|学院|学校|教务|通知公告|新闻网|学生处|招生|教育))',page_title,maxsplit=1)[0].strip()
        if len(clean)>=8 and len(clean)<len(preliminary) and preliminary.startswith(clean[:12]):title=clean
    title=re.sub(r'(?:\s{1,3}|(?<=的通知))(?=根据[《「]|各系[、，]|各学院[：:]|为认真贯彻).*','',title)
    if len(title)>110:return None
    if ('…' in title or title.endswith('...')) and page_title.startswith(title[:7]):title=re.split(r'[-_—|](?=[^ ]*(?:大学|学院|处|部|网|办|中心))',page_title,maxsplit=1)[0].strip()
    chosen=tree.xpath('//*[@id="vsb_content" or @id="vsb_content_2" or @id="zoom" or @class="wp_articlecontent" or @class="v_news_content"] | //article')
    if chosen:
        for el in chosen[0].xpath('.//table'):el.drop_tree()
    if not chosen:
        paragraphs=[short(p.text_content()) for p in tree.xpath('//p') if 15<=len(short(p.text_content()))]
        note=' '.join(paragraphs[:9])
    else: note=short(chosen[0].text_content())
    body=short(tree.text_content())
    date=''
    for el in tree.xpath('//meta[@content]'):
        if el.get('name','').lower() in ('pubdate','pubdate2','publishdate','date','articledate','publication_date') or el.get('property','')=='article:published_time':
            date=pubdate(el.get('content'))
            if date:break
    if not date:
        m=re.search(r'(?:发布时间|发布日期|发表时间|发布时间|时间[：:])\s*[：:]?\s*('+DATE_PAT.pattern+r')',body)
        if m:date=pubdate(m[1])
    if not date:
        for el in tree.xpath('//time|//*[contains(@class,"pubtime") or contains(@class,"pubdate") or @class="date" or @class="arti_update"]|//*[contains(@class,"text_title") or contains(@class,"article-info") or contains(@class,"article_info")]//*[not(*)]'):
            date=pubdate(el.get('datetime','')+' '+short(el.text_content()))
            if date:break
    if not date and title in body:
        after=body.split(title,1)[-1][:185]
        if re.match(r'^[\s|字号作者单位教务处发布者时间日期来源：:【】·-]{0,50}\s*20[12]\d[-/.年]',after):
            date=pubdate(after)
    note = re.sub(r'(?<!\d)(?:1[3-9]\d{9}|\d{17}[Xx0-9]|\d{8,15})(?!\d)|[a-zA-Z\d._%+-]+@[a-zA-Z\d.-]+\.[a-zA-Z]{2,}', '〔见原文〕',note)
    return short(title),note[:16000],date

def collect(school,prev,args,hints):
    code=school['code'];site=school.get('site') or ''
    allowed={domain(site)} if site else set()
    allowed-=BLOCKED
    sources=[];items={};checked=NOW()
    old={n['url']:n for n in prev.get('items',[]) if n.get('url')}
    diagnostics={'pages':0,'candidate_count':0,'articles':0,'retries':0,'failures':Counter()}
    record={'name':school['name'],'status':'unavailable','checkedAt':checked,'sources':sources,'items':[],'diagnostics':diagnostics}
    if not allowed or not safe_link(site,site,allowed):
        record['error']='待核实官网'
        diagnostics['failures']['待核实官网']+=1
        return record
    reader=Reader(school,allowed,args.cache,args.fresh_hours*3600)
    hint=hints.get(code,{})
    for dom in hint.get('aliases',[]):allowed.add(dom)
    seeds=[(140,a['name'],a['url'],0) for a in hint.get('sources',[]) if safe_link(a['url'],site,allowed)]
    # Retain discovered sections that actually produced verified article links on the previous run.
    previous_sections={article.get('source_url') for article in old.values() if article.get('url')!=article.get('source_url')}
    prior_sources=list(prev.get('sources',[]))
    prior_sources.extend({'url':r.get('source_url',''),'name':r.get('source','校方通知公告'),'status':'ok'} for r in old.values())
    for prior in prior_sources:
        url=prior.get('url','')
        if not url or prior.get('status')!='ok' or url not in previous_sections or url==site or not safe_link(url,site,allowed):continue
        if '/info/' in up.urlsplit(url).path or url in old:continue
        if any(seed[2]==url and seed[0]>=150 for seed in seeds):continue
        seeds.append((150,prior.get('name') or '校方通知公告',url,0))
    seeds.append((155,'学校官网',site,0));visited=set();pages=0;cands={}
    while seeds and pages<args.pages:
        seeds.sort(key=lambda s:(-s[0],s[3]));weight,lab,url,depth=seeds.pop(0)
        if url in visited:continue
        visited.add(url);pages+=1
        source={'name':lab,'url':url,'status':'unavailable','count':0,'type':'index'}
        sources.append(source)
        try:
            tree,actual=reader.page(url)
            if not safe_link(actual,site,allowed):raise ValueError('自动跳转到站外')
            if up.urlsplit(actual).hostname and re.match(r'^(?:vpn|authserver|cas|sso|oa|login|jwgl)\.',up.urlsplit(actual).hostname,re.I):raise ValueError('认证系统，跳过')
            if depth==0 and lab=='学校官网':
                body=short(tree.text_content())
                if school['name'] not in body and not any(n in body for n in hint.get('old_names',[])):
                    raise ValueError('网页未能核对校名')
            title=short(''.join(tree.xpath('//title/text()')))
            if re.search(r'采购|招标管理|招标办公室|网上竞价|统一身份认证|教务管理系统登录',title):raise ValueError('采购或认证栏目')
            if len(short(tree.text_content()))<50:raise ValueError('网页缺少可核验内容')
            if not tree.xpath('//a[@href]'):raise ValueError('网页未提供公开链接')
            source['url']=actual
            source['status']='ok'
            diagnostics['pages']+=1
            cand=candidates(tree,actual,allowed);source['count']=len(cand)
            for score,date,titlec,link in cand:
                entry=(score,date,titlec,link,lab,actual)
                if link not in cands or lab!='学校官网':cands[link]=entry
            if depth<2:
                subs=[(seed_score(label,l),label,l,depth+1) for label,l,_ in links(tree,actual,allowed)]
                for priority,label,l,d in subs:
                    if priority and l not in visited and all(q[2]!=l for q in seeds):
                        seeds.append((priority-min(12,depth*3),label,l,d))
        except ValueError as e:
            source['error']=public_reason(e)
            diagnostics['failures'][source['error']]+=1
    diagnostics['listed']=len(cands)
    for direct in hint.get('direct',[]):
        url=safe_link(direct.get('url',''),site,allowed)
        if not url:continue
        # A reviewed link is still checked against the live title, date and site rules.
        # Give this small set a slot only while the stated action is relevant.
        active=direct.get('recheck_until','')>=DATE.isoformat()
        if url in cands and not active:continue
        t=direct.get('title','')
        if 7<=len(t)<=130 and CAND.search(t) and not NOISE.search(t):
            cands[url]=(13 if active else 6,'',t,url,direct.get('source','校方公告原文'),url)
    diagnostics['candidate_count']=len(cands)
    read=0
    failed_articles=set()
    retired=set()
    for _,date,t,url,label,source_url in sorted(cands.values(),reverse=True)[:args.articles*3]:
        if read>=args.articles:break
        try:
            content,final=reader.page(url);parsed=article(content,t)
            read+=1
            if not parsed:
                diagnostics['failures']['正文与标题不符']+=1
                continue
            title,summary,detaildate=parsed
            published=detaildate or date
            if not published or published>DATE.isoformat() or published<(DATE-dt.timedelta(days=365)).isoformat():
                diagnostics['failures']['缺少发布日期或超出范围']+=1
                continue
            if NOISE.search(title) or STORY.search(title):continue
            items[final]={'title':title,'url':final,'published_at':published,'source':label,'source_url':source_url,'summary':summary[:780],'schedule_text':summary,'school_code':code}
            items[final]['verified_at']=checked[:10]
            if url==source_url:sources.append({'name':label+'原文','url':final,'status':'ok','count':1,'type':'article'})
        except ValueError as exc:
            diagnostics['failures'][public_reason(exc)]+=1
            if str(exc) in ('HTTP 404','HTTP 410'):retired.add(url)
            else:failed_articles.add(url)
    diagnostics['articles']=len(items)
    diagnostics['retries']=reader.retries
    if retired:record['retired']=sorted(retired)
    success=any(s['status']=='ok' for s in sources)
    failed_urls={s['url'] for s in sources if s['status']!='ok'}
    retained={u:x for u,x in old.items() if (x.get('source_url') in failed_urls or u in failed_articles) and x.get('published_at','')>=(DATE-dt.timedelta(days=365)).isoformat() and u not in items}
    if items and retained:
        for u,x in retained.items():items[u]={**x,'stale':True}
        record['partial']=True
    if not items:
        prior=[{**i,'stale':True} for u,i in old.items() if u not in retired and i.get('published_at','')>=(DATE-dt.timedelta(days=365)).isoformat()]
        if prior:
            record['items']=prior;record['status']='stale';record['error']='本次刷新未取到明细，保留最近条目';record['lastSuccessAt']=prev.get('lastSuccessAt',prev.get('checkedAt'))
            return record
    dedup={}
    def order(i):
        general=i['source'] in ('学校官网','学校通知','校园公告')
        return i.get('stale',False),general,-len(i.get('summary',''))
    for item in sorted(items.values(),key=order):
        key=re.sub(r'\s+','',unicodedata.normalize('NFKC',item['title']))
        if key not in dedup:dedup[key]=item
    record['items']=sorted(dedup.values(),key=lambda i:i['published_at'],reverse=True)
    record['status']='ok' if success or items else 'unavailable'
    if items:record['lastSuccessAt']=checked
    if not success and not items:record['error']='官方渠道暂不可读'
    return record

def main():
    parser=argparse.ArgumentParser()
    for key,default in [('schools',HERE.parent/'schools.json'),('out',HERE.parent/'collector-output.json'),('cache',HERE/'.cache'),('hints',HERE/'hints.json')]:parser.add_argument('--'+key,type=Path,default=default)
    parser.add_argument('--codes',nargs='*');parser.add_argument('--workers',type=int,default=9)
    parser.add_argument('--pages',type=int,default=12);parser.add_argument('--articles',type=int,default=18);parser.add_argument('--fresh-hours',type=float,default=8)
    args=parser.parse_args()
    if not 1<=args.workers<=24 or not 1<=args.pages<=50 or not 1<=args.articles<=100 or args.fresh_hours<0:
        parser.error('workers=1..24, pages=1..50, articles=1..100, fresh-hours>=0')
    with run_lock(args.out):run(args)

def run(args):
    schools=read_json(args.schools,[]);hints=read_json(args.hints,{})
    old=read_json(args.out,{'schools':{}})['schools']
    output={'schema':1,'checkedAt':NOW(),'schools':dict(old)}
    def work(s):return collect(s,old.get(s['code'],{}),args,hints)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        fut={pool.submit(work,s):s for s in schools if not args.codes or s['code'] in args.codes}
        for task in concurrent.futures.as_completed(fut):
            s=fut[task];code=s['code']
            try: row=task.result()
            except Exception as e:
                row=dict(old.get(code,{'name':s['name'],'items':[],'sources':[]}));row.update(status='stale' if row['items'] else 'unavailable',checkedAt=NOW(),error='采集异常 '+type(e).__name__,diagnostics={'failures':{'采集异常':1}})
            output['schools'][code]=row
            atomic(args.out,output)
            print(code,s['name'],row['status'],len(row['items']),flush=True)
            print('CAMPUS_CHECK '+json.dumps({'code':code,'status':row['status'],**row['diagnostics']},ensure_ascii=False),flush=True)
if __name__=='__main__':main()


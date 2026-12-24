"""Build a verified public view of the feeds. Only writes data/workspace-v2.json. Requires Python 3.10+ and pypinyin."""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
def read(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8-sig'))

def write(path, obj):
    (ROOT/path).write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf-8')

def iso(d):
    try:
        return date.fromisoformat(str(d)).isoformat()
    except (ValueError, TypeError):
        return ''

def norm_city(s):
    s=str(s).strip()
    if not s or re.match(r'^(IT|用户运营|内容运营|销售|运营|职能|研发|技术|市场|人力|行政|管理|中国|岗位职责|商务|客服|职能类|国内)$',s,re.I):
        return ''
    if len(s)>12 or re.search(r'[，。；：\d]|[岗族类]$',s):
        return ''
    return {'深圳总部':'深圳','浦东新区':'上海','闵行区':'上海','蕉城区':'宁德'}.get(s,s.removesuffix('市') if len(s)>=3 else s)

DIRECTIONS=[
 ('安全与风控',r'安全攻防|风控|业务安全'),('硬件','强弱电'),('软件','后台开发|增长开发|编译器|Compiler|基础架构|高性能计算'),
 ('算法',r'AI应用|Agent开发|大模型|AI for Science'),('生产与制造','生产技术|工业化|产能|模具'),
 ('商业分析','商业分析|综合分析'),('运营与交付','配送主管|交付管理|交付顾问'),('产品','游戏策划|需求管理'),
 ('项目管理','项目工程师|项目改善|计划工程师|计划管理|计划专员'),('职能','企业文化'),
 ('研发','前瞻研究|技术规划|生理分析|适应性工程|舒适性开发')
]
def fix_job(x, body=''):
    title=x['title']
    kind=x.get('kind') or x.get('job_type') or '未注明'
    if re.search(r'实习|\bintern(?:ship)?\b',title,re.I) and kind!='实习':
        x['source_kind']=kind
        x['kind']='实习'
    else:
        x['kind']=kind
    if x.get('jobcat') in (None,'其他','') or 'AI for Science' in title:
        for group,pat in DIRECTIONS:
            if re.search(pat,title,re.I):
                x['jobcat']=group
                break
    for group,pat in [('运营与交付','行业运营|策略运营|商家运营|电商运营|GTM运营|发行/运营'),('产品','推荐策略产品'),('机械','硅胶设计|NVH设计'),('设计','视觉设计师|2D角色设计'),('嵌入式','嵌入式软件工程师')]:
        if re.search(pat,title,re.I) and x.get('jobcat')!=group:
            x['jobcat']=group
            x.pop('subcat',None)
    old=x.get('cities') or []
    if x.get('firm')=='比亚迪' and body:
        listed=body.split(' · ')[0].split('·')
        if all(re.fullmatch(r'[\u4e00-\u9fff]{2,7}市',c) for c in listed):
            old=listed+old
    desc=x.get('summary') or ''
    if not old and re.match(r'^[\u4e00-\u9fff]{2,5}[市区]。',desc):
        old=[desc.split('。',1)[0]]
    x['cities']=list(dict.fromkeys(filter(None,map(norm_city,old))))
    if old and '。' not in desc and len(desc)<180 and all(t.strip() in old or not norm_city(t) or norm_city(t) in x['cities'] for t in desc.split('·')):
        x['summary']=' · '.join(x['cities'])
    return x

def excerpt(txt):
    v=re.split(r'(?:浏览次数|点击量)\s*[:：]\s*\d*|\(已浏览\s*\)',txt or '')[-1]
    v=re.sub(r'^(?:\s*附件【[^】]+】已下载\s*次)+','',v)
    if any(k in v[:200] for k in ('网站导航','处长信箱','系统提示','机构简介','-->')):
        return ''
    return re.split('下一篇[:：]|上一篇[:：]|版权所有',v)[0].strip()[:650]

def build(base=None):
    global ROOT
    ROOT=Path(base or ROOT).resolve()
    main=read('feed.json')
    day=iso(main['stats']['today'])
    if not day:raise ValueError('missing snapshot date')
    schools=read('data/index.json')['schools']
    reviewed=read('tools/curated.json')
    history={}
    destpath=ROOT/'data/workspace-v2.json'
    if destpath.is_file():
        prev=read('data/workspace-v2.json')
        if prev['date']>day:raise ValueError('snapshot older than previous release')
        for scope,rows in dict(prev['notices'],jobs=prev['jobs']).items():
            for item in rows:
                history[scope+':'+item['id']]={'first':item.get('first_seen',day),'last':prev['date']}
    elif (ROOT/'data/seen.json').exists():
        history=read('data/seen.json')
    result=dict(date=day,schools=schools,notices={},sources=main['stats'].get('sources',[]))
    def prepare(x,scope,recorded):
        k=scope+':'+x['id']
        prior=history.setdefault(k,{'first':recorded,'last':recorded})
        x['first_seen']=prior['first']
        prior['last']=max(prior['last'],recorded)
        if 'events' not in x:
            d=iso(x.get('deadline'))
            x['events']=[[d,'','投递截止' if scope=='jobs' else '相关日期']] if d else []
        for ev in x['events']:
            if not iso(ev[0]):raise ValueError('Invalid event date for '+x['id'])
        return x
    jobs=read('feed-jobs.json')
    job_body=read('feed-body.json')
    for x in jobs['items']:
        fix_job(x,job_body.get(x['id'],''))
        x.pop('days_left',None)
        if iso(x.get('deadline')):x['days_left']=(date.fromisoformat(x['deadline'])-date.fromisoformat(day)).days
    result['jobs']=[prepare(x,'jobs',day) for x in jobs['items']]
    for x in result['jobs']:
        body=job_body.get(x['id'],'').strip()
        if len(body)>90 and x.get('firm')!='比亚迪':
            x['excerpt']=body[:1100]
    for s in schools:
        code=s['code']
        dest=result['notices'][code]=[]
        if not s.get('ok'):continue
        prefix='' if code=='xjtu' else f'data/{code}/'
        feed=read(prefix+'feed.json')
        body=read(prefix+'feed-body.json') if (ROOT/(prefix+'feed-body.json')).exists() else {}
        rec=iso(feed.get('stats',{}).get('today')) or iso(s.get('fetched')) or day
        s['fetched']=rec
        for x in feed['items']:
            if x.get('group','学校通知')!='学校通知':continue
            review=reviewed.get(x['id'])
            if review and review['match'] in x['title']:
                x.update({k:v for k,v in review.items() if k!='match'})
            if 'events' in x:
                # 官网原始提取保留在输入 feed，界面只使用核对过的节点。
                x.pop('deadline',None)
                x.pop('days_left',None)
            snippet=excerpt(body.get(x['id'],''))
            if snippet:x['excerpt']=snippet
            dest.append(prepare(x,code,rec))
        if not any(x['id']=='600dd0c744c4724f' for x in dest):
            for x in dest:
                if x['id']=='8d9924467801bebc':x['events']=[['2026-12-28','选课','开始','10:00']]
        s['notice_count']=len(dest)
    for key,path,group in [('exam','exams.json','考试'),('contest','tools/v2_competitions.json','竞赛'),('grad','tools/v2_shengyue.json','升学')]:
        items=read(path)['items']
        for x in items:
            x['group']=group
            x['url']=x.get('register_url') or x.get('site_url') or x.get('url','')
            x['events']=[]
        result[key]=items
    # 新采集的项目在过滤阶段已带拼音，旧快照和目录从本地词表补齐。
    initials=read('tools/initials.json')
    for x in sum(result['notices'].values(),result['exam']+result['grad']+result['contest']):
        if not x.get('py') and x['id'] in initials:x['py']=initials[x['id']]
    result['schema']=2
    result['projects']=read('tools/projects.json')
    opportunities(result)
    if not result['notices'].get('xjtu') or not result['jobs']:raise ValueError('Incomplete XJTU data')
    pending=destpath.with_suffix('.tmp')
    write(pending,result)
    pending.replace(destpath)
    return result

def opportunities(data):
    from pypinyin import lazy_pinyin, Style
    for x in data['projects']:
        x['py']=''.join(lazy_pinyin(x['title'],style=Style.FIRST_LETTER)).lower()
        x['opptype']=x['category']
        if not x['url'].startswith('https://'):raise ValueError('Invalid project URL')
        for e in x['events']: date.fromisoformat(e[0])
    interns=[]
    # The December feed contains two master's-only requirements and one additional postgraduate-only job description.
    exclude={'ca865829ddd9480f','5f65ea24920f9d8b','f158f666fbd5b098'}
    for j in data['jobs']:
        if j['kind']!='实习' or j['id'] in exclude:continue
        j['mini']=j['firm']
        j['tags']=['企业实习']
        text=j['title']+' '+j.get('jobcat','')
        req=j.get('require','')+' '+j.get('excerpt','')
        if re.search(r'(?:仅限|要求|须为|必须是|需为)?(?:硕士|研究生|博士)(?:及以上|研究生及以上|在读|学历及以上)',req) and '本科' not in req:continue
        j['opptype']='实习'
        for field,regex in [('人工智能',r'AI|算法|Agent|大模型|感知'),('软件开发',r'软件|后端|C\+\+|全栈|研发|工程师|开发|业务安全|服务器'),('机械材料',r'材料|化学|分子|聚合物|电池'),('经济管理',r'运营|品牌|商业|产品|招聘|财务|配置|策略|交付顾问')]:
            if re.search(regex,text,re.I): j['tags'].append(field)
        if j['id']=='4040042509cddc3d':j['grades']=['大二','大三','大四']
        grad=re.search(r'20\d\d届',text+' '+req)
        if grad:
            j['cohort']=grad.group()
        j['explicit']=bool(re.search(r'本科|在校大学生|大二至大四',req))
        city='、'.join(j['cities'][:3])
        tag=j.get('cohort') or ('大二至大四' if j.get('grades') else '本科可申请' if j['explicit'] else '学历待确认')
        j['line']=' · '.join(filter(None,[city,tag]))
        if j['id']=='2711f5ee5eeed51c':j['line']='深圳 · 职能方向'
        if j['id']=='b66c20c86237f0a8':
            j['opp_title']='AI 业务安全实习生'
            j['line']='北京、杭州 · 本科在读'
        interns.append(j)
    order=['opp_nd','opp_tt','opp_hk1','2711f5ee5eeed51c','opp_s1','opp_s3','opp_rp3','b66c20c86237f0a8','opp_s2','opp_hk2','opp_rp1','172f38fac6afd74f','opp_rp6','opp_rp2']
    pool=data['projects']+interns
    for i,x in enumerate(pool): x['offerOrder']=order.index(x['id']) if x['id'] in order else len(order)+i

if __name__=='__main__':
    build()

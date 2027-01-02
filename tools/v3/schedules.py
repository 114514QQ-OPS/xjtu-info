"""Application cutoffs and later milestones have distinct meanings for students."""
from datetime import date
import json
from pathlib import Path
import re
import unicodedata

VERIFIED = json.loads(Path(__file__).with_name('verified_dates.json').read_bytes())
REVIEW_ONLY = {'closed', 'conflict', 'attachment'}
CLOCK = re.compile(r'^\s*(?:[（(]\s*)?(?P<period>中午|上午|下午|晚上)?\s*(?P<h>\d{1,2})\s*[:时]\s*(?P<m>\d{2})?(?!\d)')
STAMP = r'(?P<year>20\d{2})\s*[年./-]\s*(?P<month>\d{1,2})\s*[月./-]\s*(?P<day>\d{1,2})(?!\d)\s*日?'
END = re.compile(
    r'(?:报名注册|报名缴费|网上报名|校内报名|参赛报名|报名|校内申请|学生申请|提交申请|申请|投递)'
    r'(?:的)?(?:截止(?:时间|日期)?|时间截止|时间截至|时间截止至|时间为?即日起至|时间为?截至|截至)'
    r'(?:为|至|是)?[\s:]*'+STAMP)
TO = re.compile(
    r'(?:校赛报名|报名安排|报名时间|报名日期|申请日期|申请时间|报名阶段|报名及准备阶段|报名注册时间)'
    r'[\s:]*为?\s*(?:从)?(?:即日起|即日|现在)\s*(?:至|到|截至|截止至)\s*'+STAMP)
PERIOD = re.compile(
    r'(?:校赛报名|报名时间|报名日期|申请时间|申请日期|报名阶段|报名及准备阶段|报名注册时间)'
    r'[\s:]*为?\s*(?:从)?'+STAMP+r'\s*(?:至|到|—+|–+|~|-+)\s*'
    r'(?:(?P<ey>20\d{2})\s*[年./-]\s*)?(?P<em>\d{1,2})\s*[月./-]\s*(?P<ed>\d{1,2})(?!\d)\s*日?')
REVERSE = re.compile(STAMP+r'(?=\s*(?:报名|申请|投递)(?:截止|结束))')
LABEL = re.compile(r'(?:报名|申请|投递)(?:缴费)?时间[\s:]*'+STAMP)
SUBMIT = re.compile(r'(?:请)?(?:有意参赛的|参赛|报名的)?(?:同学|学生|队长|参赛队员|参赛队|各参赛队|各团队)(?:应|须|请)?于\s*'+STAMP)
STAFF = re.compile(r'教师报名|教师申请|专家报名|用人单位报名|企业报名|工作人员报名|评委报名|单位统一报名|学院统一报送|辅导员报名|指导老师报名|教师赛道|学生报名.{0,90}教师|教师.{0,40}学生报名')
ZONE = re.compile(r'当地时间|美国时间|欧洲时间|美东时间|太平洋时间|匈牙利时间|UTC[+-]|GMT[+-]', re.I)

def infer_application(body):
    """Accept only unambiguous, fully dated student actions. Ignore publication and event dates."""
    body = unicodedata.normalize('NFKC', body or '')[:16000]
    if STAFF.search(body) or ZONE.search(body):
        return {}
    body = re.sub(r'(?<=时间)\s*[:]\s*(?=即日|从|至|截至)', '', body)
    found = {}
    for pattern in (END, TO, PERIOD, REVERSE, LABEL, SUBMIT):
        for m in pattern.finditer(body):
            d = m.groupdict()
            try:
                start = date(int(d['year']), int(d['month']), int(d['day']))
                last = start
                if pattern is PERIOD:
                    last = date(int(d['ey'] or d['year']), int(d['em']), int(d['ed']))
                    if last < start:
                        continue
            except ValueError:
                continue
            tail = body[m.end():m.end()+50].lstrip()
            clock = CLOCK.match(tail)
            at = ''
            if clock:
                h, minute = int(clock['h']), int(clock['m'] or 0)
                if not clock['m'] and ':' in clock[0]:
                    continue
                if clock['period'] in ('下午','晚上') and h < 12:
                    h += 12
                if h > 23 or minute > 59:
                    continue
                at = f'{h:02d}:{minute:02d}'
                tail = tail[clock.end():].lstrip(' )')
            if pattern is LABEL and not tail.startswith(('前','为止','截止','以前')):
                continue
            if pattern is SUBMIT and not re.match(r'^(?:之前|前|以前).{0,25}(?:报名表|报名材料|在.{0,10}报名|完成报名|填写报名|申报材料)',tail):
                continue
            if tail.startswith(('起','开始','至','—','-','~','到')):
                continue
            if re.search(r'(?:延长|延迟|延期|变更|调整|推迟|提前)(?:至|到)|另行通知为准|时间有变',body[max(0,m.start()-4):m.end()+40]):
                continue
            before = not at and tail.startswith(('之前','前','以前'))
            day = last.isoformat()
            found[day,at,before] = '投递' if '投递' in m[0] else '申请' if '申请' in m[0] else '报名'
    if len(found)!=1:
        return {}
    (day,at,before),action = next(iter(found.items()))
    label = '此前'+action if before else action+'截止'
    result = {'deadline':day,'events':[[day,'',label]+([at] if at else [])]}
    if at:
        result['deadline_time']=at
    if before:
        result['before_date']=True
    return result

def review(row, school):
    rule=VERIFIED.get(row['url'])
    if not rule or rule['school']!=school or rule['published_at']!=row.get('published_at',''):
        return {}
    return rule

def annotate(row, rule):
    """Use reviewed dates for both views, including overrides that withdraw a wrong date."""
    if not rule:
        return
    if rule.get('state') in REVIEW_ONLY or 'events' in rule:
        for key in ('deadline','deadline_time','before_date','days_left'):
            row.pop(key,None)
        row['events']=[]
    for key in ('deadline','deadline_time','before_date','events','opens','who','where','note','summary'):
        if key in rule:
            row[key]=rule[key]
    if rule.get('state'):
        row['date_status']=rule['state']
    if rule.get('checked'):
        row['dates_checked_at']=rule['checked']

def expired(row, moment):
    if row.get('date_status')=='closed':
        return True
    deadline=row.get('deadline')
    if deadline:
        if deadline!=moment.date().isoformat():
            return deadline<moment.date().isoformat()
        if row.get('before_date'):
            return True
        clock=row.get('deadline_time')
        return bool(clock and moment.strftime('%H:%M')>=clock)
    return bool((row.get('opptype') or row.get('date_status')=='event_only') and row.get('events') and row['events'][-1][0]<moment.date().isoformat())

def describe(row, moment):
    if expired(row,moment):
        return '已截止'
    if row.get('opens','')>moment.strftime('%Y-%m-%dT%H:%M'):
        return '尚未开放'
    state=row.get('date_status')
    if state=='contact':
        return '联系确认'
    if state=='event_only':
        return '分场报名，截止日见赛事官网'
    if state=='pending':
        return '等待后续通知'
    if row.get('deadline'):
        return '截止时间见日程' if row.get('deadline_time') else '截止日期见日程'
    return '未注明截止日'

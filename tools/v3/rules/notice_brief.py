"""Short factual paraphrases from the content of an official student notice."""
from __future__ import annotations

from datetime import date
from html import unescape
import re
import unicodedata


ELIGIBILITY = re.compile(r"(?:参赛对象|参加对象|申请对象|报名对象|招募对象|面向|招聘对象|选拔对象|申报对象|培训对象)")
AUDIENCES = {
    "本科生": r"本科生|本科学生|本科在校学生|本、专科生|本专科生",
    "高职专科生": r"高职学生|高职生|专科生|高职在校生|本、专科生|本专科生",
    "硕士生": "硕士研究生|硕士生", "博士生": "博士研究生|博士生",
    "研究生": "研究生", "毕业生": "毕业生", "师范生": "师范生", "在校生": "在校生|在校学生|在校大学生",
}
ACTION = re.compile(r"登录|登陆|登入|填写|填报|提交|上传|报名|申请|预约|选课|投递|查询|缴费|核验|办理")
PLATFORMS = {
    "教务系统": r"教务(?:信息|综合|教学)?管理系统|教务系统",
    "学习通": r"学习通", "研招网": r"中国研究生招生信息网|研招网",
    "学信网": r"中国高等教育学生信息网|学信网",
    "学科竞赛系统": r"学科竞赛管理系统", "智慧树": r"智慧树",
    "国家大学生就业服务平台": r"国家大学生就业服务平台",
    "网上办事大厅": r"网上办事大厅|一网通办", "我在校园": r"我在校园",
    "全国征兵网": r"全国征兵网", "全国大学生创业服务网": r"全国大学生创业服务网",
    "报名系统": r"在线报名系统|网上报名系统|报名系统",
}
MATERIALS = {
    "准考证": "准考证", "身份证": "身份证", "学生证": "学生证", "成绩单": "成绩单",
    "个人简历": "个人简历|求职简历", "体检报告": "体检报告", "在读证明": "在读证明",
    "报名表": "报名表", "申请表": "申请表|申请审批表", "作品文件": "作品文件|作品电子版",
}
MATERIAL_ACTION = re.compile(r"携带|持有效|凭本人|凭有效|出示|上传|提交|递交|持本人|带好|打印|提供")
STAFF_TASK = re.compile(r"各学院|二级学院|各部门|用人单位|人事处|各教学单位|各院系|任课教师|辅导员|教务员|各单位|参展企业|组委会")
NEGATIVE = re.compile(r"无需|无须|不用|不得|切勿|请勿|不必|不需要|暂停|已停止|免于|无法|不再|不能|系统维护|原定|原计划|已取消|变更为|延期|改为")
CONTACT = re.compile(r"联系电话|联系人|电子邮箱|电话传真|版权所有|备案号|技术支持|上一篇|下一篇|相关文章|相关阅读|浏览次数|打印本页|加入收藏")
PREAMBLE = re.compile(r"贯彻|落实.{0,12}精神|领导讲话|为进一步|隆重举行|圆满结束|曾获|成功举办|往届曾")
FORMAT = re.compile(r"<[^>]{1,250}>")
TIME = re.compile(r"(考试|笔试|面试|答辩|报到|签到|开考|补考|宣讲|讲座)(?:时间|日期|定于|将于)[为定是：:\s]*(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
TEAM_SIZE = re.compile(r"每(?:支|个|组)(?:参赛)?(?:团队|队伍|参赛队|队|小组)(?:成员|人数|员人数)?(?:不多于|不超过|最多|至多|上限为)\s*([1-9]\d?)\s*人")
RESPONSE = re.compile(r"(?:(?:如有|若有|对.{0,12}有|如对.{0,12}有)异议|有异议(?:者|的))[^。；]{0,65}(?:反映|反馈|联系|提出|提交)")
ATTACHED = re.compile(r"(?:公示名单|获奖名单|拟推荐名单|录取名单|入围名单|考试安排表|考试日程表|考场安排表|转专业计划表|拟认定名单)(?:[（(][^()（）]{0,12}[）)])?\s*(?:详见|见|列于)\s*附件")
DELIVERY = re.compile(r"(?:请|须|需|应|可以|可)(?:.{0,16}?)(?:将|把)(?:报名表|申请表|报名材料|参赛作品|个人简历|报名信息)[^。；]{0,30}?(?:发送|发至|寄送|投递|提交至|报送至)[^。；]{0,12}?(?:邮箱|@)")
TEAM_MIX = re.compile(r"(?:鼓励|允许|可)(?:参赛队员|学生|同学)?(?:跨学院|跨院系|跨专业)(?:、?跨(?:学院|院系|专业))*组队")
COLLEGE_REG = re.compile(r"(?:学生|申请人|参赛人|同学)(?:在|到|向)(?:本人|各自|其)?所在(?:学院|院系|系部)(?:提交申请|报名|递交材料|申请)")
FAIR = re.compile(r"(?:求职者|毕业生|学生)(?:的)?参会方式[^。；]{0,90}(?:视频面试|投递简历|在线沟通|搜索岗位|扫码|扫描)")


def student_brief(title: str, body: str = "") -> str:
    """Return up to two source-supported facts, or an empty string."""
    if not isinstance(body, str) or not body.strip():
        return ""
    raw = unicodedata.normalize("NFKC", unescape(FORMAT.sub(" ", body[:10000])))
    raw = re.split(r"上一篇[：:]|下一篇[：:]|版权所有|相关阅读[：:]", raw)[0]
    if isinstance(title, str) and title:
        raw = raw.replace(unicodedata.normalize("NFKC", title), " ")
    facts = {}
    for sentence in re.split(r"[。！？；;\n]", raw):
        sentence = re.sub(r"\s+", " ", sentence).strip()
        if not sentence or CONTACT.search(sentence) or NEGATIVE.search(sentence) or PREAMBLE.search(sentence):
            continue
        if STAFF_TASK.search(sentence) and not re.search(r"(?:学生|同学|毕业生|考生|选手)(?:应|请|须|需|可|本人|登录)", sentence):
            continue
        if "entry" not in facts:
            group = TEAM_SIZE.search(sentence)
            if group:
                facts["entry"] = f"每队人数上限为 {group[1]} 人"
            elif mixed := TEAM_MIX.search(sentence):
                matching = mixed[0]
                conditions = [label for label in ("跨学院", "跨院系", "跨专业") if label in matching]
                facts["entry"] = "组队时可以" + "、".join(conditions)
            elif DELIVERY.search(sentence):
                facts["entry"] = "可按原文提供的邮箱递交材料"
            elif COLLEGE_REG.search(sentence):
                facts["entry"] = "可向本人所在院系申报"
            elif FAIR.search(sentence):
                facts["entry"] = "招聘通知列有求职者的参会入口"
            elif ATTACHED.search(sentence):
                facts["entry"] = "具体名单或安排列在通知附件中"
            elif RESPONSE.search(sentence):
                if "书面" in sentence and "实名" in sentence:
                    facts["entry"] = "异议反馈可采用实名书面形式"
                elif "书面" in sentence:
                    facts["entry"] = "通知列出了书面异议的提交方式"
                elif "实名" in sentence:
                    facts["entry"] = "通知列出了实名反馈异议的方式"
                else:
                    facts["entry"] = "公示中列出了异议反馈方式"
        match = ELIGIBILITY.search(sentence)
        if match and "audience" not in facts:
            terms = sentence[match.end():match.end() + 43]
            terms = re.split(r"[。；]|(?:报名|材料|登录|方式|申报|时间|流程|需要|研究方向|及其)", terms)[0]
            audience = [label for label, pattern in AUDIENCES.items() if re.search(pattern, terms)]
            if "硕士生" in audience or "博士生" in audience:
                audience = [label for label in audience if label != "研究生"]
            if len(audience) > 1:
                audience = [label for label in audience if label != "在校生"]
            if audience:
                facts["audience"] = "参与对象包括" + "、".join(audience[:3])
        match = TIME.search(sentence)
        if match and "date" not in facts:
            label, y, m, d = match.groups()
            try:
                day = date(int(y), int(m), int(d))
            except ValueError:
                pass
            else:
                if not re.match(r"\s*(?:起|至|到|[-—~～])", sentence[match.end():]):
                    facts["date"] = f"{label}日期为 {day.year}/{day.month:02}/{day.day:02}"
        if "channel" not in facts:
            for label, pattern in PLATFORMS.items():
                match = re.search(pattern, sentence)
                if match and ACTION.search(sentence[max(0, match.start()-22):match.end()+26]):
                    facts["channel"] = "可通过" + label + "办理"
                    break
        if "materials" not in facts:
            for match in MATERIAL_ACTION.finditer(sentence):
                part = sentence[match.end():match.end()+35]
                part = re.split(r"[,，]|(?:不得|无需|如未|不含|前往|后再|办理地点|负责)", part)[0]
                docs = [label for label, pattern in MATERIALS.items() if re.search(pattern, part)]
                if docs:
                    facts["materials"] = "所列材料包括" + "、".join(docs[:3])
                    break
    chosen = [facts[k] for k in ("date", "entry", "channel", "materials", "audience") if k in facts][:2]
    return "。".join(chosen) + "。" if chosen else ""

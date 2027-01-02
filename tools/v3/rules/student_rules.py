"""Student-facing editorial decisions for official university notices.

Use the title and main article text. The publishing school does not establish
eligibility at other schools. Publication dates and deadlines belong to the
caller. Unknown articles stay out of the student feed.
"""
from __future__ import annotations

from html import unescape
import re
import unicodedata


def rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


STUDENT = r"(?:在校生|在读生|大学生|本科生|专科生|高职生|研究生|硕士生|博士生|毕业生|师范生|新生|学生|同学|考生|参赛选手|参赛队员)"
ACTION = r"(?:申请|报名|填报|提交|登录|登陆|领取|缴费|办理|选课|打印|查询|核对|复核|补办|退费|参加|入场|签到|报到|下载|确认|上传|预约|反馈|参赛|组队|申报|联系|注册|参评|修读|完成|检查)"
STAFF = r"(?:任课教师|专任教师|教职工|授课教师|指导教师|教学秘书|教务秘书|辅导员|教师|教研室|教学单位|课程负责人|各学院|各院系)"

# Staff and supply notices often describe a student-facing project in detail.
ADMIN = rx(
    r"招标|投标|采购|中标|比选|询价|竞争性磋商|竞争性谈判|单一来源|遴选供应商|招租|招商|资产处置|成交结果|成交公告|"
    r"年度预算|预决算|校级巡察|巡视整改|巡察整改|督导检查|迎评|评建工作|评估材料|"
    r"本科教育教学审核评估|人才培养方案.{0,8}(?:审议|修订|论证)|教学成果奖|"
    r"课题指南征集|课程培育|课程思政示范|一流(?:本科)?课程.{0,12}(?:建设|申报|认定)|"
    r"(?:本科|教育|课堂)?教学(?:改革|研究|建设).{0,18}(?:项目|课题|立项|申报)|"
    r"教材选用审查|教材建设项目|教材编写|教材选用备案|优秀教材遴选|"
    r"教师.{0,9}(?:教学竞赛|教学创新大赛|教学能力比赛|教学能力大赛|教学技能竞赛|教学基本功|培训班|职称评审|评优)|"
    r"辅导员.{0,8}(?:培训|素质能力|职级|选聘|职称)|高校思想政治工作优秀文章|"
    r"(?:专任教师|学科带头人|博士后|高层次人才|专职教师|银龄教师).{0,8}(?:招聘|招募|遴选|选聘)|"
    r"(?:招聘|选聘).{0,6}(?:专任教师|学科带头人|博士后|高层次人才|专职辅导员)|"
    r"干部任免|岗位聘任|职称评聘|专业技术职务评审|岗位竞聘|监考人员|监考教师|考务(?:人员|工作人员)?培训|"
    r"成人高考招生简章|普通高考招生章程|高职分类(?:考试)?招生章程|面向社会公开招聘|"
    r"普通高校招生考试报名|初中起点五年|(?:普通高考|高职分类考试|分类考试招生).{0,16}(?:预录取|报考指南|成绩发布)|"
    r"(?:命题征集与报送|产业命题征集|实践基地建设及大学生竞赛工作|竞赛目录.{0,8}(?:调整|增补|申报)|试卷检查工作)|"
    r"就业质量(?:年度)?报告|毕业生就业工作(?:总结|考核)|学生资助工作(?:绩效考核|经费审计|年度报表)|"
    r"毕业生就业(?:创业)?工作(?:推进会|协调会|调度会|部署会|例会)|"
    r"(?:招聘会|双选会).{0,16}(?:参展单位征集|用人单位邀请函|用人单位报名|企业邀请函)|"
    r"(?:评审专家|竞赛裁判|赛事裁判|优秀指导教师|竞赛指导教师).{0,12}(?:遴选|推荐|评选|招募|征集|培训)|"
    r"(?:遴选|推荐|评选|招募|征集|培训).{0,12}(?:评审专家|竞赛裁判|赛事裁判|优秀指导教师|竞赛指导教师)"
)
NEWS = rx(
    r"圆满(?:结束|落幕|举行|收官|闭幕|举办|完成)|成功(?:举办|举行|召开|承办|入选|获批|获奖)|"
    r"顺利(?:举办|举行|召开|开班|落幕|结束|收官|闭幕)|隆重(?:举行|召开|开幕)|"
    r"(?:我校|我院|学院|学校|代表团|代表队|学子|学生).{0,28}(?:斩获|喜获|荣获|获佳绩|再创佳绩|喜报|勇夺|摘得)|"
    r"喜报|捷报|纪实|风采展示|人物专访|活动回顾|会议纪要|工作简报|学术动态|访企拓岗|"
    r"实现历史性突破|首次入选|取得(?:佳绩|优异成绩)|(?:勇创|再创|刷新).{0,4}佳绩|获(?:评|多项.{0,6}荣誉|[一二三]等奖|特等奖|\d+[金银铜])|"
    r"(?:学子|代表队|师生)获第.{0,45}(?:等奖|冠军|亚军|季军)|"
    r"校领导.{0,8}检查|(?:决赛|招聘会|大赛|仪式)(?:圆满)?(?:举办|举行|结束|闭幕)$|"
    r"赛前(?:集中)?打磨|(?:我校|学院)开展.{0,40}赛前集|"
    r"赴.{0,22}(?:调研|考察|走访)|签署.{0,10}合作协议|"
    r"(?:座谈会|推进会|研讨会|工作会|表彰大会)(?:召开|举行)|(?:开幕式|闭幕式).{0,5}(?:举行|召开)|"
    r"(?:我校|我院|学院|学校)(?:于.{0,10})?(?:举办了|召开了|举行了)|(?:我校|我院|学院|学校)召开.{0,26}(?:会议|研讨会|工作会|评审会)"
)
RECAP = rx(r"(?:学校|我校|我院|学院|职院|大学|铁院|美院|就业指导中心|招生就业处)(?:组织)?(?:举办|举行|召开)(?:了)?[^，。]*"
           r"|(?:学校|学院|职院|大学)开展.{0,18}(?:会议|调度会|推进会|研讨会)"
           r"|(?:实践队|实践团|服务队).{0,8}(?:开展|走进|走访|奔赴|深入).{0,36}(?:实践|服务|活动)"
           r"|团委开展.{0,32}(?:实践活动总结答辩|成果汇报)")
ANNOUNCED = rx(r"通知|预告|报名|将于|即将|拟于|温馨提示|议程|邀请函")
COMPLETED_EVENT = rx(r"(?:近日|日前|本月|上周|[0-9]+月[0-9]+日)[^。]{0,95}?"
                     r"(?:开展了|举行了|举办了|落下帷幕|拉开帷幕|圆满结束|取得圆满成功)"
                     r"|(?:师生|学生|学子)[^。]{0,28}(?:开展了|参加了|取得佳绩)"
                     r"|(?:实践活动|总结大会|成果展示|启动仪式|答辩现场)[^。]{0,70}(?:圆满落幕|依次上台|活动现场|圆满结束|拉开帷幕)")
EMPLOYER_INVITE = rx(r"(?:尊敬的|亲爱的|诚邀|邀请)(?:各|广大|各位)?(?:用人单位|参展企业|参会企业)|"
                     r"(?:用人单位|参展企业)(?:参会|参展|参展报名)方式")
INVITATION = rx(r"报名|申请|招募|征集|招新|选拔|招收|夏令营.{0,4}招生|开始选课")
OP_ANNOUNCEMENT = rx(r"通知|公告|邀请函|招生简章|招募|招聘|招新|选拔|报名|组织参加|征集|参赛指南|"
                     r"申报|选派|申请|遴选|公示|名单|结果公布|结项|中期检查|获奖证书领取|开放|招收|火热开启")
OP_SIGNUP = rx(r"报名(?:时间|方式|入口|条件)|申请(?:时间|方式|条件)|请.{0,18}报名|"
               r"欢迎.{0,18}(?:申请|报名|参加)|即日起.{0,16}(?:申请|报名)|报名现已启动")
LATER_STAGE = rx(r"决赛|复赛|半决赛|现场赛|专题培训|专题辅导|培训交流会|赛前培训")
NEW_REGISTRATION = rx(r"(?:接受新队伍|招募新选手|公开招募新参赛队伍|开放新团队).{0,8}报名|面向.{0,16}(?:全体|全校|所有)(?:在校)?(?:同学|学生|本科生).{0,18}报名|"
                      r"欢迎.{0,8}(?:全体|全校|所有)(?:在校)?(?:同学|学生|本科生).{0,16}报名|未参加.{0,8}(?:初赛|预赛).{0,20}(?:报名|参加)")
STAFF_ONLY = rx(
    r"(?:申请人|申报人|申报对象|申报主体|招募对象|申请对象|参赛对象|参赛人员|参加对象|培训对象|面向对象|参与对象|报名对象|仅面向|面向)"
    r"(?:为|是|限|仅限|须为|必须为|须是|应为|本校|我校|各高校|全校|学校|各单位|各学院|在编|在岗|在职|全体|的|[:：]){0,10}"
    r"(?:在职教师|教职工|专任教师|任课教师|教师团队|在编教师|辅导员|高校教师|青年教师|教师)"
)
STUDENT_ELIGIBLE = rx(
    r"(?:仅限|面向|对象(?:为|是|包括)?|欢迎|招募|招收|邀请|选拔|申请人(?:必须|须|应)为|申报人(?:必须|须|应)为)"
    r"[^。；，,;！？]{0,22}?(?:在校生|在读生|在校.{0,5}学生|本科生|专科生|高职生|同学|大学生|本专科学生|本专科生|研究生|毕业生|全体学生|在读学生|师生|教师和学生)"
    r"|全日制在校(?:本科生|专科生|硕士研究生|高职学生)|全体师生[:：]|各位同学[:：]"
)
DIRECT_ACTION = rx(
    STUDENT + r"[^。！？；;，,]{0,12}(?:须|需|可|请|应|务必|自行|本人|自愿|统一|及时|届时|于|在)[^。！？；;]{0,26}" + ACTION
    + r"|(?:请|提醒|组织|通知)(?:各位|各年级|所有|有关|相关|全体|符合条件的|有意向的|有意报名的|有意参加的)?"
    + STUDENT + r"[^。！？；;]{0,30}" + ACTION
)
OFFICE_TASK = rx(STAFF + r"[^。！？；;]{0,25}(?:报送|录入|汇总|选用|编制|上报|报备|审核|填报|打印成绩单|提交成绩)")
EXAM_ADMIN = rx(r"成绩(?:录入|报送|登记)|成绩密码|考务人员|监考安排|印制试卷|试卷命制|命题工作")
SCHEDULE = rx(r"(?:考试|补考|报到|答疑|闭卷考试|笔试|面试)(?:时间|地点|安排|将于|定于)[^。；]{0,58}(?:\d+月|\d{1,2}[:：时点]|\d{4}[-./]\d)|考试周|考生须知|凭.{0,10}学生证入场|具体座位|查看.{0,9}考试安排|考试(?:科目及考试)?时间见考试日程表")
OUTCOME = rx(r"获(?:批|奖)|结果|公示|名单|拟推荐|拟推报|拟入选|拟录用|成绩|拟资助|结项|结题|中期检查|获奖证书|参赛证书")
CLOSED = rx(r"报名(?:工作)?已(?:经)?(?:结束|截止)|停止报名|报名通道已关闭|征集已结束|申请已截止|现已截止")
GENERAL = rx(r"(?:面向|欢迎|招收|招募|开放给|报名对象(?:为|包括|[:：])?|参赛对象(?:为|包括|[:：])?)"
             r"(?:陕西省(?:内)?|全省|全国|各省市|全市|国内)(?:范围内)?(?:各|所有|普通|全日制|普通全日制|高等)?"
             r"(?:高校|院校|高等学校|大学生|职业学校)"
             r"|(?:外校学生|校外学生|兄弟院校学生|其他高校学生)(?:也可|均可|可以|可)(?:报名|参加|申请)")
LOCAL = rx(r"仅限(?:我校|本校|本院)|(?:申报|报名|参赛|申请|招募)对象(?:为|是|[:：])?(?:我校|本校|本院)|"
           r"(?:我校|本校)(?:校内)?(?:选拔|遴选)|校内(?:选拔|遴选)|校级(?:选拔赛|预选赛)|"
           r"限本校|本校(?:赛区|选拔赛)|(?:我校|本校|本院)(?:在读|在籍|全日制)?(?:本科生|大学生|学生)")

OPPORTUNITIES = [
    ("竞赛", "赛事竞赛", rx(r"大赛|竞赛|挑战赛|创新创业比赛|校赛|选拔赛|邀请赛|技能赛|锦标赛|篮球联赛|足球联赛|数学建模比赛|赛事征集|挑战杯|腾飞杯")),
    ("科研", "科研训练", rx(r"(?:大学生|本科生).{0,14}(?:科研|创新创业训练|创新训练|研究训练)|(?:暑期|寒假|寒暑期|本科)科研|"
                          r"科研(?:实践|训练|助理|见习|实习)|科研项目招募|实验室.{0,8}(?:招新|招募|招收)|课题组.{0,12}(?:招收|招募)|"
                          r"大创(?:申报|报名|项目)|创新创业训练计划|科研夏令营|暑期研究项目|学术夏令营")),
    ("交流", "交流访学", rx(r"交换生|交换(?:项目|学习|交流)|交流(?:访学|生项目|项目|学习项目)|访学|游学|公派留学|海外研修|"
                          r"国际(?:暑期|夏季|冬季|寒假)学校|境外交流|赴.{1,14}(?:交流学习|研学|交换|交流项目)|"
                          r"(?:冬令营|夏令营).{0,8}(?:招募|招生|报名|申请)")),
    ("实习", "实习就业", rx(r"实习(?:生|岗位|招聘|机会|招募|见习|合作奖学金)|(?:企业|暑期|寒假|岗位|顶岗|带薪)实习|"
                          r"就业见习(?:岗位|招聘|招募)|实习双选会|实习生计划")),
]
ELIGIBLE_OP_WORDS = rx(r"大学生|本科生|专科生|高职生|师范生|毕业生|高校学生|学生组|学生赛道|挑战杯|腾飞杯|研究生|交换生|实习生|大创项目|暑期科研|国际暑期学校")
OP_PARTICIPATION = rx(r"(?:我院|我校|本校|在校|我校在籍|全日制在校)(?:学生|大学生|本科生)|学生赛道|"
                      r"(?:全国|普通)高校大学生竞赛|(?:新老融合|丰富校园文化生活).{0,50}报名")
MIXED_EVENT = rx(r"(?:暨|以及|及第).{0,45}教师.{0,15}(?:大赛|竞赛)")
TOPICS = [
    ("选课考试", rx(r"选课|退课|补选|重修|补考|缓考|免考|免修|复核成绩|成绩复核|准考证|考生须知|"
                 r"查询课表|课表查询|考试周.{0,6}停课|成绩查询|"
                 r"考场(?:安排|查询|变更)|考试(?:报名|安排|时间|地点|座位|须知|成绩)|英语[四六]级|英语四、六级|"
                 r"普通话(?:水平)?测试报名|计算机等级考试|课程.{0,12}答疑|期末答疑|考试合格名单|"
                 r"四六级(?:口语)?(?:考试)?报名|考试.{0,4}成绩查询|考试(?:纪律|考风考纪)|体质.{0,7}(?:测试|补测)|体测补测")),
    ("学籍办事", rx(r"转专业|专业分流|学籍(?:注册|异动|核对|确认)|报到注册|新生(?:线上|网上)?(?:报到|入学须知|入学指南|入学报到)|在校生注册|"
                 r"应征入伍.{0,6}保留入学资格|"
                 r"延长学(?:制|习年限)|复学|辅修.{0,14}(?:报名|申请|录取|合格)|"
                 r"学生证.{0,12}(?:补办|办理|领取|注册)|(?:补办|办理|领取).{0,6}(?:学生证|毕业证|学位证)|"
                 r"毕业(?:信息|资格|图像).{0,10}(?:核对|确认|采集)|毕业离校手续|毕业生.{0,10}(?:离校|档案转递)|学位证书领取|毕业证书领取|"
                 r"推免生|推免资格|免试攻读|学位授予名单|学位授予.{0,6}公示|毕业答辩安排|"
                 r"毕业.{0,4}结业资格认定|学分认定|优秀毕业生.{0,12}公示|本科生证明材料办理")),
    ("奖助生活", rx(r"奖学金|助学金|助学贷款|勤工助学|困难补助|困难救助通道|学费减免|国家励志奖|"
                 r"家庭经济困难学生认定|学费(?:缴纳|缴费|退费)|住宿费(?:缴纳|退费)|学平险|大学生医保|学生医保|医保参保缴费|"
                 r"(?:宿舍|公寓).{0,10}(?:调宿|停水|停电|入住|退宿|搬迁)|(?:图书馆|食堂).{0,8}(?:开放时间|闭馆|停餐)|"
                 r"教材费退费|校园卡.{0,6}(?:补办|充值|办理)|大学生征兵|生源地信用助学|宿舍分配|校园网缴费|"
                 r"图书馆.{0,6}(?:数字资源使用指南|借阅须知|读者服务指南|入馆指南)|暂停图书借还业务")),
    ("实习就业", rx(r"校园招聘|校园双选会|毕业生.{0,8}(?:招聘|双选会|就业|求职|档案)|"
                 r"校招(?:宣讲|专场|招聘)|求职补贴|双选会|招聘会|实习(?:动员|安排)|顶岗实习|职业资格证书领取")),
    ("学生发展", rx(r"社团招新|志愿者(?:招募|报名)|暑期.{0,6}社会实践|学生干部招募|学生代表征集|"
                 r"学生骨干.{0,8}(?:遴选|招募)|学生会.{0,4}(?:招新|纳新)|第二课堂报名|创新创业训练营|通识课程推介|"
                 r"学生干部.{0,12}(?:遴选|选拔|公示)|志愿服务西部计划.{0,12}公示|最美大学生.{0,12}公示|大学生艺术展演.{0,20}(?:名单|报名|公示)")),
]
SESSION = rx(r"讲座|学术报告|论坛|工作坊|训练营|体验课|公益活动|校园开放日|网络文化节|征文|作品征集|招募|读书会|培训班")
PROC = rx(r"教材征订|教材选用|期末考试工作|课程考核|考试工作安排|成绩登记|课程考试工作|考务安排|考试组织|实习基地|人才培养方案")
SCHOOL_JOB_SOURCE = rx(r"学生就业|毕业生就业|就业指导|职业发展|招生就业|就业创业|就业信息|就业服务")
JOB_AD = rx(r"校园招聘|春招|秋招|双选会|实习生|管培生|毕业生招聘|应届生招聘|招聘公告|招聘简章|招聘启事")
STUDENT_SERVICE = rx(r"补助|补贴|奖学金|助学金|选课|退课|答疑|考场|考试|教材|学生证|学分|体检|学籍|医保|"
                     r"证书|住宿|补考|缓考|评奖|评优|新生|报名|招募|招新|申请|申报|公示|报名通道|开放时间|职业技能")


def _clean(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", unescape(value[:limit * 3]))
    text = re.sub(r"<[^>]{1,250}>", " ", text)
    return re.sub(r"\s+", "", text)[:limit]


def _main_body(title: str, raw_body: str) -> str:
    body = _clean(raw_body, 9000)
    # Older snapshots can contain a complete navigation menu before the repeated heading.
    stem = re.split(r"[-—](?:[^-—]{2,24}大学|教务处|学生工作)[^-—]*$", title)[0]
    if len(stem) >= 8 and body.count(stem) >= 2:
        body = body.split(stem, 2)[-1]
    return re.split(r"上一篇[:：]|下一篇[:：]|相关文章[:：]|相关推荐[:：]|相关阅读[:：]", body)[0][:4500]


def non_student_topic(title):
    """Exclude department project calls and retrospective stories, including cached ones."""
    return bool(re.search(
        r"(?:关于)?划拨.{0,36}(?:创新训练|大创).{0,14}项目经费的通知$|"
        r"(?:学院|部门|学校)一行(?:赴.{0,12})?参加.{0,45}培训班$|"
        r"(?:迎新|迎新纪实).{0,45}新生报到现场$|"
        r"本科生学科竞赛申报工作|宿舍专项检查及封存工作|团队获.{0,80}优秀团队|收到来信表扬|"
        r"两位.{0,14}奖学金获得者的|^(?:我校|我院)组织.{1,40}赴.{1,20}参加.{0,8}招聘会$",
        _clean(title, 350)))

def classify_notice(title, body="", *, source="", school="") -> dict:
    """Return editorial fields only. scope is not proof of admission."""
    title = _clean(title, 350)
    body = _main_body(title, body)
    result = dict(keep=False, reason="未找到明确的学生事项", audience="unknown",
                  category="其他", opportunity=None, scope="school", school=school)
    if not title:
        result["reason"] = "缺少标题"
        return result
    if non_student_topic(title):
        result["reason"] = "学院工作或活动回顾"
        return result
    student_event = MIXED_EVENT.split(title)[0]
    if ADMIN.search(title) and not (student_event != title and "大学生" in student_event
                                    and not ADMIN.search(student_event) and ANNOUNCED.search(title)):
        result.update(audience="staff", reason="采购、人事或教学建设事务")
        return result
    if NEWS.search(title) or (not ANNOUNCED.search(title) and
                              (RECAP.search(title) or COMPLETED_EVENT.search(body[:1400]))):
        result["reason"] = "活动报道或工作动态"
        return result
    if STAFF_ONLY.search(body[:1800]) and not STUDENT_ELIGIBLE.search(body[:1800]):
        result.update(audience="staff", reason="正文明确限定教职工")
        return result

    actor = DIRECT_ACTION.search(body)
    schedule = SCHEDULE.search(body)
    student_job_steps = re.search(r"学生参会方式|毕业生参会方式|求职者参会指引|(?:求职学生|毕业生)[^。；]{0,20}(?:投递简历|申请岗位|浏览岗位)", body)
    if re.search(r'招聘会|双选会|就业服务.{0,25}邀请函',title) and not (student_job_steps or re.search(
            r'(?:求职者|应聘者|学生|毕业生)(?:报名|入场|参会)(?:流程|方式|指南|须知)|(?:求职者|同学|毕业生)(?:请|可|需|须).{0,25}(?:扫码|入场|投递|报名)',body)
    ) and re.search(r'单位入校招聘须知|用人单位.{0,14}(?:预[约订]|报名|注册)|企业订展|每家参会单位|招聘代表.{0,18}(?:报到|签到)',body):
        result.update(audience="staff",reason="仅提供用人单位报名和展位安排")
        return result
    if ("招聘会" in title or "双选会" in title) and EMPLOYER_INVITE.search(body[:700]) and not (actor or student_job_steps or "求职者参会方式" in body):
        result.update(audience="staff", reason="招聘会正文邀请用人单位参展")
        return result
    if PROC.search(title) and not actor:
        if not schedule or ("教材" in title or "成绩登记" in title):
            result.update(audience="staff" if (OFFICE_TASK.search(body) or EXAM_ADMIN.search(body)) else "unknown",
                          reason="须见学生本人办理步骤或考生安排")
            return result

    opportunity = next(((kind, cat) for kind, cat, pattern in OPPORTUNITIES if pattern.search(title)), None)
    category = next((cat for cat, pattern in TOPICS if pattern.search(title)), None)
    if not opportunity and "创业创新项目" in title and re.search(r"学生参加本次大赛", body):
        opportunity = ("竞赛", "赛事竞赛")
    intern_ad = JOB_AD.search(title) and re.search(r"招聘对象.{0,22}(?:届实习生|在校实习生)", body)
    if not opportunity and intern_ad:
        opportunity = ("实习", "实习就业")
    reason = None
    if ("线上课开课" in title and re.search(r'同学|本科生',body) and re.search(r'课后作业|视频后的作业|专题.{0,10}学习',body)):
        category,reason="选课考试","面向学生开放的线上课程和作业要求"
    elif ('本科生劳动教育' in title and '学时' in body and '本科生' in body and '毕业' in body):
        category,reason="选课考试","本科生劳动教育修读与毕业要求"
    elif (re.search(r'预订.{0,22}教材',title) and re.search(r'以班为单位|各班教材',body) and '不接受单独个人预订' in body):
        category,reason="选课考试","学生需向本班教材负责人登记"
    elif (opportunity and (OP_ANNOUNCEMENT.search(title) or OP_SIGNUP.search(body))
            and (ELIGIBLE_OP_WORDS.search(title) or STUDENT_ELIGIBLE.search(body) or actor or intern_ad
                 or OP_PARTICIPATION.search(body) or (INVITATION.search(title) and re.search(STUDENT, title)))):
        category = opportunity[1]
        reason = "标题或正文明确学生可参与的项目"
        later = LATER_STAGE.search(title) and not NEW_REGISTRATION.search(title + body[:1800])
        if not OUTCOME.search(title) and not CLOSED.search(title + body[:700]) and not later:
            result["opportunity"] = opportunity[0]
    elif re.search(r"(?:学生|毕业生).{0,8}岗位实习单位.{0,5}公示", title):
        category, reason = "实习就业", "学生可核对学校公示的实习单位"
    elif re.search(r"(?:假期|春季开学|寒暑假).{0,8}学生.{0,8}(?:教育|管理|安排)", title) and re.search(
        r"(?:学生|同学|在校生)[^。；]{0,45}(?:登记|填报|填报去向|登记去向|登记返校|报备)[^。；]{0,18}(?:留校|离校|返校|去向|行程)", body
    ):
        category, reason = "奖助生活", "正文要求学生本人登记假期或返校行程"
    elif category:
        reason = "学生日程、办理或结果查询"
    elif PROC.search(title) and schedule and "考试" in title:
        category, reason = "选课考试", "正文含学生考试时间或考场安排"
    elif "假期作业" in title and actor and re.search(r"完成|提交|上交", body):
        category, reason = "选课考试", "正文列明学生假期作业要求"
    elif "教学进程" in title and re.search(r"(?:20\d{2}级|[一二三四]年级).{0,22}(?:学生|本科生|专科生)", body) and re.search(
        r"\d{1,2}月\d{1,2}日.{0,16}(?:放寒假|放暑假|开课|上课|正式开学)|(?:放寒假|放暑假|开课|开学日期).{0,16}\d{1,2}月\d{1,2}日", body
    ):
        category, reason = "选课考试", "正文列明相关年级的开课或放假日期"
    elif "招生考试初试" in title and re.search(r"准考证|考生入场|考生须知", body):
        category, reason = "选课考试", "正文列有初试考生须知"
    elif re.search(r"学生辅修(?:专业)?(?:管理)?办法", title) and re.search(r"修读|申请|学分|选课", body):
        category, reason = "学籍办事", "正文说明学生辅修办理规则"
    elif "学籍声明" in title and re.search(r"(?:学生|在校生)[^。；]{0,45}(?:返校报到|办理.{0,8}休学|办理.{0,8}请假)", body):
        category, reason = "学籍办事", "声明列有在籍学生返校或请假要求"
    elif "困难学生资助" in title and actor and re.search(r"困难补助|学费减免|绿色通道", body):
        category, reason = "奖助生活", "申请人可按办法办理学生资助"
    elif re.search(r"宣传教育活动|校园文化节", title) and re.search(r"(?:师生|学生|同学).{0,15}(?:参加|提交|创作|交作品)", body) and re.search(r"作品征集|征集.{0,12}作品", body):
        category, reason = "学生发展", "学校征集学生可提交的作品"
    elif re.search("毕业.{0,6}论文|学位论文", title) and re.search(r"(?:硕士|博士)研究生提交学位论文", body):
        category, reason = "学籍办事", "正文列出毕业生提交论文的步骤"
    elif "毕业生" in title and re.search(r"调查|培养质量评价", title) and re.search(r"(?:毕业生|学生)[^。；]{0,35}(?:问卷|答卷|填写|作答|参与调查|填答)", body):
        category, reason = "实习就业", "正文说明毕业生参与调查的方式"
    elif actor and (SESSION.search(title) or PROC.search(title) or STUDENT_SERVICE.search(title)):
        category = "选课考试" if re.search("考核|考试|教材", title) else "学生发展"
        reason = "正文列有学生本人参与或办理要求"
    elif STUDENT_ELIGIBLE.search(body) and (SESSION.search(title) or INVITATION.search(title)) and (
        INVITATION.search(title + body) or re.search(r"活动时间|讲座时间|报告时间|举办时间|\d+月\d+日", body)
    ):
        category, reason = "学生发展", "正文说明学生可参加该活动"
    elif SCHOOL_JOB_SOURCE.search(_clean(source, 140)) and JOB_AD.search(title):
        category, reason = "实习就业", "学生就业栏目招聘或宣讲信息"
    if reason:
        result.update(keep=True, category=category, reason=reason, audience="student")
        if GENERAL.search(title + body[:2600]) and not LOCAL.search(title + body[:2600]):
            result["scope"] = "cross_school"
    return result


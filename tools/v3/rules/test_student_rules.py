"""Editorial regressions. Run with python -B -m unittest discover -s <rules directory>."""
import json
from pathlib import Path
import unittest

from student_rules import classify_notice


class StudentRuleTests(unittest.TestCase):
    def test_exclusions(self):
        examples = [
            ("关于学生宿舍热水改造项目竞争性磋商公告", "学校全体学生均受益。"),
            ("关于全国大学生竞赛指导教师培训的通知", ""),
            ("关于评选大学生创新创业大赛优秀指导教师的通知", ""),
            ("关于采购大学生创新创业大赛软件服务的公告", "面向全国高校。"),
            ("学校召开大学生创新创业训练计划评审会", ""),
            ("我校学生在大学生程序设计竞赛中荣获一等奖", ""),
            ("我院成功举办大学生数学建模竞赛", ""),
            ("春季校园双选会用人单位邀请函", "各企业可以报名。"),
            ("毕业生就业质量年度报告", ""),
            ("关于微专业课程考核和成绩登记的通知", "任课教师应将学生成绩逐一登记，请教学秘书于本周五前报送。"),
            ("关于本科生教材征订工作的通知", "各学院需汇总任课教师选用的教材并报送。"),
            ("数学建模竞赛报名通知", "参赛对象为青年教师，交流大学生培养经验。"),
            ("春季本科教学改革研究课题申报", "各学院请通知学生填写满意度问卷。"),
            ("学院管理办法修订工作安排", "请各学院负责。"),
            ("教学工作简报", "学生可报名参加扩展阅读。"),
            ("第十二届海洋设计竞赛", ""),
            ("重点领域交流研讨会", "特邀专家交流工作经验。"),
            ("关于全国教学技能提升活动的通知", ""),
            ("", "欢迎本科生报名。"),
        ]
        for title, body in examples:
            with self.subTest(title=title):
                self.assertFalse(classify_notice(title, body)["keep"])

    def test_student_services(self):
        examples = [
            ("关于本科生教材征订工作的通知", "各学院：请通知学生登录选书平台，自愿提交教材订单。", "选课考试"),
            ("有关期末考试工作的通知", "各学院：期末考试将于2027年1月4日至17日进行，请各单位组织。", "选课考试"),
            ("关于学籍注册的通知", "", "学籍办事"),
            ("关于2026年大学英语四、六级考试报名的通知", "", "选课考试"),
            ("家庭经济困难学生认定名单公示", "", "奖助生活"),
            ("关于学生宿舍停电的通知", "", "奖助生活"),
            ("高校毕业生求职补贴申领安排", "", "实习就业"),
            ("关于大学生英语竞赛获奖证书领取的通知", "", "赛事竞赛"),
            ("关于征集参赛作品的通知", "欢迎在校本科生报名，提交时间为5月29日。", "学生发展"),
        ]
        for title, body, category in examples:
            with self.subTest(title=title):
                d = classify_notice(title, body)
                self.assertTrue(d["keep"])
                self.assertIsNone(d["opportunity"])
                self.assertEqual(category, d["category"])

    def test_opportunities_and_scope(self):
        examples = [
            ("关于全国大学生数学竞赛报名的通知", "校内选拔赛，请各学院组织学生参加。", "竞赛", "school"),
            ("全国大学生数学建模竞赛通知", "", "竞赛", "school"),
            ("大学生数学建模竞赛通知", "参赛对象：全国普通高校在校学生均可报名。", "竞赛", "cross_school"),
            ("程序设计竞赛报名", "参赛对象为全省各高校大学生，仅限我校参加本次校内选拔。", "竞赛", "school"),
            ("关于申报大学生创新创业训练计划的通知", "各学院：学生可组队申报。", "科研", "school"),
            ("暑期科研助理招募", "欢迎在校本科生申请。", "科研", "school"),
            ("秋季交换生项目申请通知", "", "交流", "school"),
            ("暑期赴日交流学习项目通知", "外校学生也可报名。欢迎本科生申请。", "交流", "cross_school"),
            ("暑期实习生招聘简章", "", "实习", "school"),
            ("招募寒假实习岗位", "报名对象为高职生。", "实习", "school"),
        ]
        for title, body, kind, scope in examples:
            with self.subTest(title=title):
                d = classify_notice(title, body, school="示例学校")
                self.assertTrue(d["keep"])
                self.assertEqual((kind, scope, "示例学校"), (d["opportunity"], d["scope"], d["school"]))
                self.assertNotIn("deadline", d)
                self.assertNotIn("url", d)

    def test_no_closed_or_result_in_opportunity_list(self):
        for title, body in [
            ("大学生物理竞赛获奖名单公示", ""),
            ("大学生创新创业训练计划结项名单", ""),
            ("大学生物理竞赛报名通知", "本次报名已结束，感谢关注。"),
            ("交换生项目拟录取名单公示", ""),
        ]:
            with self.subTest(title=title):
                self.assertIsNone(classify_notice(title, body)["opportunity"])

    def test_source(self):
        self.assertTrue(classify_notice("某企业2027招聘简章", source="学生就业指导中心")["keep"])
        self.assertFalse(classify_notice("某企业2027招聘简章", source="学院办公室")["keep"])
        self.assertFalse(classify_notice("学院办公软件采购公告", source="就业服务中心")["keep"])

    def test_provincial_crawl_titles(self):
        # Concrete errors found in school feeds, including cases whose body changes the result.
        articles = [
            ("【机电学院】第四届全国大学生职业规划大赛校级决赛举办", "", False, None),
            ("以赛促教、以赛促创 —— 我院师生在首届 “薪火之星” 大赛全国总决赛获三等奖", "", False, None),
            ("我校举办第四届大学生职业规划大赛", "", False, None),
            ("我校民族学子科创竞赛实现历史性突破", "", False, None),
            ("我校在2026年大学生新文科实践创新大赛现场决赛中获2银2铜", "", False, None),
            ("学校召开毕业生就业工作推进会", "", False, None),
            ("西安美院召开2027届毕业生就业工作推进会", "校领导听取各学院就业负责人汇报工作。", False, None),
            ("关于举办2027届毕业生就业宣讲会的通知", "毕业生可报名参加本周招聘宣讲。", True, None),
            ("2026年商洛学院大学生创新训练计划项目名单", "", True, None),
            ("学校两名毕业生获评西安市2026年高校毕业生就业创业典型事迹代表人物", "", False, None),
            ("陕铁院第四届大学生职业规划大赛服务项目成交结果公告", "", False, None),
            ("我校开展“田家炳杯”全国师范院校师范生教学技能竞赛赛前集中打磨活动", "", False, None),
            ("关于2026年大学生创新训练计划项目命题征集与报送工作的通知", "大创项目命题征集分为导师命题和企业命题两类。", False, None),
            ("2027届毕业生冬季综合网络招聘会邀请函", "尊敬的用人单位：诚邀各企业报名参展。", False, None),
            ("铜川职业技术学院2026年初中起点五年一贯制高职（专科）志愿征集公告", "", False, None),
            ("陕西省教育考试院关于做好2027年陕西省普通高校招生考试报名工作的通知", "", False, None),
            ("关于我校学生跨校参加2026年“挑战杯”中国大学生创业计划竞赛信息公示", "", True, None),
            ("关于推荐中国国际大学生创新大赛（2026）总决赛参赛项目的公示", "", True, None),
            ("西安职业技术学院关于2027届毕业生岗位实习单位名单的公示", "", True, None),
            ("关于第十七周考试周期间停课的通知", "", True, None),
            ("关于提醒本科生通过官方渠道查询课表的通知", "", True, None),
            ("本科生证明材料办理方式", "", True, None),
            ("关于报送2026年下半年毕业博硕士论文的通知", "硕士研究生提交学位论文电子版和纸质版各一份。", True, None),
            ("关于申请国家留学基金委2027年加拿大阿尔伯塔大学本科生实习合作奖学金项目的通知", "", True, "实习"),
            ("关于2027年春季学期台湾世新大学交流交换项目报名的通知", "报名条件：全日制在校本科生、硕士研究生。", True, "交流"),
            ("关于举办第六届陕西高等学校师范生教育教学能力大赛人工智能赛道校级选拔活动的通知", "", True, "竞赛"),
            ("关于组织参加2027年中国大学生工程实践与创新能力大赛陕西赛区竞赛暨第六届陕西省本科高校教师工程创客教学能力大赛的通知", "", True, "竞赛"),
            ("关于征集“创赢未来”2026西安大学生创业创新项目的通知", "现组织我院学生参加本次大赛。", True, "竞赛"),
            ("【西邮求是大讲堂第175讲】关于举办杜巍副教授学术讲座的通知", "欢迎广大教师和学生参加！报告时间：2027年1月1日。", True, None),
            ("关于开展2027年学科竞赛目录调整申报工作的通知", "请各学院汇总目录，核对现有大学生竞赛项目。", False, None),
            ("关于全国大学生物理竞赛复赛的通知", "各入围选手请按时到场签到。", True, None),
            ("关于开展大学生职业规划大赛决赛专题培训的通知", "请参赛选手按时参加。", True, None),
            ("关于大学生数学竞赛培训交流会的通知", "请各参赛队伍提前加入交流会。", True, None),
            ("关于全国大学生数学竞赛校级决赛的通知", "未参加初赛的同学也可以报名，请登录报名系统。", True, "竞赛"),
            ("关于2026-2027学年第一学期假期作业的通知", "2026级专升本学生需按专业、年级要求完成公共题和专业题。", True, None),
            ("关于假期作业命题工作的通知", "请各任课教师提交命题方案，院系汇总后上报。", False, None),
            ("关于2027年全国硕士研究生招生考试初试有关事项的通知", "入场查验各位考生的准考证与身份证。", True, None),
            ("关于全国硕士研究生招生考试初试监考人员培训的通知", "拟任监考人员需熟悉考生准考证查验流程。", False, None),
            ("西安工业大学暑期实践队开展中外文化互鉴暑期社会实践活动", "暑期实践队首站来到滦镇，九位大学生志愿者与二十五名小学生共同参与活动。", False, None),
            ("2026年大学生暑期社会实践成果展示暨总结大会", "大学生暑期社会实践活动圆满落幕。", False, None),
            ("校团委开展2026年大学生暑期三下乡社会实践活动总结答辩", "答辩现场，各团队依次上台汇报。", False, None),
            ("关于招募暑期社会实践团队的通知", "全校学生可报名，学校将举办暑期社会实践。", True, None),
            ("关于开展2026年下半年全国大学英语四、六级考试考务人员培训工作的通知", "培训材料包括考生守则；请各考务人员按时参加。", False, None),
            ("关于开展2025届毕业生培养质量评价的通知", "2025届毕业生可扫描二维码填写问卷。", True, None),
            ("关于开展毕业生培养质量评价的通知", "请各学院报送指标，汇总毕业生满意度。", False, None),
            ("2027届毕业生冬季网络招聘会邀请函", "尊敬的用人单位，欢迎参会。学生参会方式：进入个人中心投递简历。", True, None),
            ("西安工商学院学生辅修专业管理办法的公示", "有意修读辅修专业的学生可查阅教务处公示的管理办法全文。", True, None),
            ("关于开展辅修专业教学单位考核的通知", "各教学单位报送师资情况，有关材料由负责人签字。", False, None),
            ("西安戏剧学院特殊困难学生资助工作实施办法（试行）", "本校在校生可查阅学费减免规定，符合条件的学生可向辅导员申请并提交证明材料。", True, None),
            ("特殊困难学生资助工作年度报表的通知", "为做好资助工作，请各学院统计学生情况。", False, None),
            ("关于2024级学生第二批岗位实习单位的公示", "学校公示本年级集中与自主实习单位。", True, None),
            ("关于申报实习基地及实习单位考察工作的通知", "各学院填写实习单位考察报告。", False, None),
            ("关于做好2027年元旦假期学生教育管理工作的通知", "所有年级学生应在我在校园的问卷填写中登记元旦留校或离校去向。", True, None),
            ("关于做好元旦假期学生教育管理工作的通知", "辅导员须上报假期值班表，各学院做好学生安全隐患摸排。", False, None),
            ("关于安排2026至2027学年第一学期教学进程的通知", "2024、2025、2026级学生均在2027年1月22日放寒假。", True, None),
            ("关于安排第一学期教学进程的通知", "各教学单位在1月22日前上报教学进程表，做好春季开课准备。", False, None),
        ]
        for title, excerpt, keep, opportunity in articles:
            with self.subTest(title=title):
                d = classify_notice(title, excerpt)
                self.assertEqual((keep, opportunity), (d["keep"], d["opportunity"]))

    def test_manually_verified_articles(self):
        fixture = Path(__file__).resolve().with_name("manual-verified.json")
        if not fixture.exists():
            self.skipTest("manual official articles are not installed with the rules")
        schools = json.loads(fixture.read_text(encoding="utf-8-sig"))
        seen = set()
        for school, row in schools.items():
            sources = {s["url"] for s in row["sources"]}
            for article in row["items"]:
                with self.subTest(school=school, title=article["title"]):
                    self.assertNotIn(article["url"], seen)
                    seen.add(article["url"])
                    self.assertIn(article["source_url"], sources)
                    self.assertRegex(article["published_at"], r"^\d{4}-\d{2}-\d{2}$")
                    self.assertTrue(classify_notice(article["title"], article["summary"],
                                                    source=article["source"], school=school)["keep"])

    def test_official_snapshot(self):
        snapshot = Path(__file__).resolve().parents[1] / "online-v2/data/workspace-v2.json"
        if not snapshot.exists():
            self.skipTest("official snapshot not installed with the rules")
        schools = json.loads(snapshot.read_text(encoding="utf-8-sig"))["notices"]
        decisions = {
            "思源学堂的AI课程培育": False, "基础课程期末答疑": True, "本科教学改革研究项目": False,
            "本科教材选用审查": False, "全国大学生集成电路创新创业大赛": True,
            "高校思想政治工作优秀文章": False, "创意电子设计训练营": True, "设计特征表达课程答疑": True,
            "大类专业分流": True, "2026~2027学年第一学期期末考试工作": True, "体质测试补测": True,
            "本科生教材征订": False, "考风考纪": True, "微专业课程考核和成绩登记": True,
            "通识教育选修课程期末考试工作": True, "学期期末考试工作安排": True, "本科生选课工作安排": True,
            "辅修学士学位课程考试合格名单": True, "教师教学创新大赛参赛课程": False,
        }
        found = set()
        for notices in schools.values():
            for n in notices:
                for part, expected in decisions.items():
                    if part not in n["title"]:
                        continue
                    with self.subTest(title=n["title"]):
                        d = classify_notice(n["title"], n.get("excerpt") or n.get("summary"), source=n.get("source"))
                        self.assertEqual(expected, d["keep"])
                    found.add(part)
        self.assertEqual(set(decisions), found)


if __name__ == "__main__":
    unittest.main()

import unittest

from notice_brief import student_brief


class StudentBriefTest(unittest.TestCase):
    def test_explicit_evidence(self):
        fixtures = [
            ("英语考试", "考生须先打印准考证，凭本人身份证入场。", "所列材料包括准考证。"),
            ("校内赛事", "每支参赛队人数不超过3人，其中研究生不多于1人。", "每队人数上限为 3 人。"),
            ("校内赛事", "参赛对象为我校在籍本科生、研究生，专业不限。", "参与对象包括本科生、研究生。"),
            ("选课通知", "请同学登录学校教务管理系统，在相应模块选课。", "可通过教务系统办理。"),
            ("考生须知", "笔试时间：2027年1月18日09:00。", "笔试日期为 2027/01/18。"),
            ("学生公示", "如有异议，请在公示期内以书面形式反馈。", "通知列出了书面异议的提交方式。"),
            ("科研训练", "学生需将报名材料发送至项目邮箱。", "可按原文提供的邮箱递交材料。"),
        ]
        for heading, body, expected in fixtures:
            with self.subTest(body=body):
                self.assertEqual(expected, student_brief(heading, body))

    def test_no_inference_or_private_data(self):
        cases = [
            "", "关于2027年1月8日前完成工作", "考试时间为12月30日。",
            "考试时间为2027年2月30日。", "考试时间：2027年1月18日至2月1日。",
            "原定考试时间：2027年1月18日，现已延期。",
            "二级学院需将报名表上传到教务系统。", "工作人员无需提交报名表。",
            "联系人：张老师，电话12345678900，邮箱123@example.com。",
            "为了贯彻教育大会精神，学校隆重举行业务培训。",
            "首页 学校概况 招生就业 上一篇：可通过报名系统报名。",
            "本次项目招募已经结束。上一篇：学生登录教务系统提交申请。",
            "请不要回复。版权所有 学生需要上传报名表。",
        ]
        for b in cases:
            with self.subTest(body=b):
                self.assertEqual("", student_brief("通知", b))

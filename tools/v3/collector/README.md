# 陕西高校通知采集

部署使用 Python 3.10 或更高版本和 `lxml>=5,<7`。运行文件为 `collect.py`、`hints.json`、上一级的 `schools.json` 与 `rules/student_rules.py`。可把上次的 `collector-output.json` 放回原路径继续刷新。

```sh
python -m pip install "lxml>=5,<7"
python collector/test_collect.py
python collector/collect.py --schools schools.json --hints collector/hints.json --out collector-output.json --workers 9 --pages 12 --articles 18
```

- `--codes nwu xjtu` 仅更新指定学校，留存其他学校上次的记录。
- `--fresh-hours 8` 控制本地 HTML 缓存时长。设为 `0` 会重新读取原站。部署时可只持久化输出快照。
- `--pages` 限制每校栏目读取数。`--articles` 限制每校读取成功的明细数，同时设置失败尝试上限。网络异常、验证页或校方禁止访问会显示在对应栏目的状态中。
- 同一校内顺序访问，各校并行。仅沿校方域名和已核对的别名发现链接。首页、部门栏目与具体文章均须能读取。脚本检查 robots.txt，跳过登录和验证码，不使用账号。
- 文章仅使用学校原文链接与可查发布日期。候选明细包含供学生规则判定的原文摘录，跨校不合并，同校按规范化标题优先采用有内容的部门原文。
- 单栏目失败保留其原有明细并标为 `stale`。整校刷新失败保留上次非过期记录。明确返回 404 或 410 的原文从失败回退项中排除。完成一家学校后原子写入快照，中途退出可重跑。

输出对象的 `schools` 用学校代码索引。每校包括 `name`、`checkedAt`、`status`、`sources` 和 `items`。`status` 为 `ok` 表示至少一个官方栏目或指定原文可读，`stale` 表示本轮保留旧数据，`unavailable` 表示暂缺可读取的官方渠道。每条候选均提供 `title`、`url`、`published_at`、`source`、`source_url`、`school_code` 和 `summary`。最终发布由上一级的 `compose.py` 依学生规则、日期窗口和来源去重生成。

`collector/.cache/`、运行日志及本地检索核验材料仅供内部复核。公开网站使用合成后的学生信息包。

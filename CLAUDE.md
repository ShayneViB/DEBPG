# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目是什么

网站名称是 **GAO**（Guidelines for Atmospheric Operations 的缩写，中文定位“空气质量业务指南”），由 `src/meta.py` 的 `SITE_NAME` / `SITE_FULL` / `SITE_CN` 决定（原名“预报会商指令卡”“空气质量业务指令卡”）。平台覆盖监测、预报、评估、溯源四类业务，指南一期只写了预报卡。首页与通用设计面向全国乃至国外城市，不出现任何具体地域示例（地名、真实行政区轮廓）。
面向地市级、省级环境空气质量业务人员的指南。每张卡对应一条领导指令，分五步：指令与意图 → 必用数据 → 标准图表 → AI 研判 → 交付话术。样板城市（地市级）、样板省（省级），一期先完成地市版。

## 常用命令

```bash
python build.py                     # 由 src/ 生成 dist/，改完 src/ 任何文件都要重跑
python pipeline/compute.py --forecast <逐小时预报目录> --obs <实况.xlsx|.csv> --obs-date 20541021
                                     # 重写 src/data/*.json，之后再跑 build.py
```

只依赖 Python 3 标准库（读 .xlsx 实况时需要 openpyxl，否则另存为 .csv）。验证方式是先跑 `python -m unittest discover -s tests`，再跑 `build.py`，确认它打印的字符数和技能文件数，再打开 `dist/index.html` 看页面。

## 架构

一份源 → 三件交付物，全部由 `build.py` 生成，**不要手改 `dist/`**：

- `dist/index.html`：单页网站。CSS/JS 从 `src/assets/` 内联进来。视觉是“晨野”（参照 Zipline 风格参考，全站统一）：奶油纸面 `#f7f4e8`、黑色 1px 线框、无阴影、20px 圆角、Anton/Impact 压印式标题、中文 900 粗标题；紫色 `#643aed` 全站只用在首页“一期开放”块；AQI 色块仍按 `common.py` 的国标色。首页首屏是 `build.py` 里 `_meadow()` 程序生成的 SVG 满版风景（不对应真实地区），其下依次是一句话、四类业务、六个图层风景带、预报指令卡。`src/assets/atlas.js`（原三维场景）保留在仓库但不再加载，`?scene=` 参数已无效。`app.js` 用地址片段路由（`#w4` 卡片、`#w4/3` 第 3 步、`#city/w4` / `#prov/w4` 指定身份、`#daily` / `#weekly` 材料流水线），首屏身份按钮 `.mrole` 选定后滚到预报指令卡，身份和阅读进度存在读者浏览器里。
- `dist/skills/{city,prov}/<卡号>.md`：AI 技能包，每张卡每个级别一份；`status == "待写"` 的卡不生成。`build.py` 每次会整体删除并重建 `dist/skills/`。
- `dist/llms.txt`：给 AI 读的站点索引。

### 卡片

- 每张卡一个模块 `src/cards/<卡号小写>.py`，导出 `CARD`（dict，五步内容 + 技能字段）和 `figs()`（返回第 3 步图表 HTML 列表）。
- 新增卡：写好模块后把卡号加进 `src/cards/__init__.py` 的 `ORDER`，否则不会被加载。
- 编号按回答频次：D 每天、W 每周会商、P 污染过程中、M 每月；A3 为省级专用。W4 是唯一“可试用”的样板卡，写新卡时以它为参照。
- **级别覆盖规则**（`for_role`）：任何字段加 `_city` / `_prov` 后缀只给该级别看，并覆盖同名共用字段。网站上两级内容都输出，用 `only-city` / `only-prov` 类由 JS 按身份显示；两级渲染结果相同时只输出一份（`variants()`）。`levels` 字段限定卡属于哪些级别。
- 字段清单（`group` `q` `status` `levels` `says` `wants` `data` `prompt` `checks` `say` `qa` `skill_in` `skill_out` 等）以及“待写”卡的最少字段，见 README “卡片字段”一节。

### 共用模块

- `src/common.py`：HJ 633—2026 的 AQI 级别与配色 `LV`、`lvtd()` 上色单元格、`fig()` 图表外框、`gtable()`、`load()` 读 `src/data/*.json`。图表配色必须用这里的国标颜色。
- `src/meta.py`：身份、分组、问题清单、材料流水线 `PIPELINES`、数据说明、依据文件。

### 数据流水线

`pipeline/compute.py` 把标准数据包（各模式逐小时预报文本 + 城市日均实况）算成 `src/data/models_daily.json`、`models_hourly.json`、`obs_cities.json`，供 W4、P1、P2 等卡的 `figs()` 和自动起草文字使用。`src/data/*.json` 是生成物，不要手改。`p4_source.json`（源解析、轨迹）尚未接入，是手放的示意数据。

`compute.py` 同时是验收 AI 研判的标准答案：AQI、滑动平均、持续小时数的算法须与卡片提示词一致。修约用四舍六入五成双（`rnd()`，GB/T 8170），不要换成 Python 的 `round`。原始数据不要放进本目录。

## 内容原则（写卡、改提示词时遵守）

- **宁防漏报**：模式分歧大时结论按中位数写，同时给出“最重可能达到”的上限情景。
- **结论后加管理含义**：持续时间长 → 预警提前量；传输明显 → 联动范围；峰值偏高 → 核查排放。
- 图表数据来源三种标记，不要混用：“示意数据”（`fig(demo=True)`，只演示版式）、“真实样例数据”（标准数据集计算，来自独立的标准样例包）、“真实业务数据（已脱敏）”（`fig(sample=True)`，用 DEBPG_DATA 指定本地只读业务包，由 pipeline 读取仓库外的脱敏对照表，note 写明样例时段）。
- 预警建议按“有模式达到就提示”：只要有一个模式达到某级条件，就建议研判启动该级，并列出达到和未达到的模式；不要用“半数以上模式达到”作门槛（用户已确认；依据：样板城市 2054 年 1 月过程 7 个模式只有 2 个达到橙色，实际发布了橙色预警）。
- 预警类卡（P2、P3）地市级依据《样板城市重污染天气应急预案（2024 年修订）》，省级依据样板省重污染天气应急预案（征求意见稿）。
- 技能文件的输出是初稿，模板里的“必须人工复核”不能删。
- README 的“一期范围”表格括号里的“原 A1/C1…”是旧编号对照，有意保留；卡片顺序以 `src/cards/__init__.py` 的 `ORDER` 为准。

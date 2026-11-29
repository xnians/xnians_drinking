# 咕咚校园 · 桌面助手（功能整合版）

四条开发线（喝水提醒 / 日程表 / 打卡陪伴 / AIGC 素材）合成的一个 Windows 桌面程序。
单进程、单文件数据、单套提醒，只用 Python 标准库 + tkinter。
v2.1 在四页基础上加了「课表」和「专注」两栏。课表支持「截图 → 多模态模型认课 →
逐门确认」，所有课程默认提前 30 分钟提醒（不占用日程表）。

```
双击 启动.vbs  →  咕咚校园.py  →  gd/ 下的模块
```

> 这里是 `xnians/xnians_drinking` 的 `整合版-全部汇总` 分支。桌面端原来分散的
> 「喝水提醒 / 日程表 / 本地离线版」三条线已合并成这一个程序，因此那三个目录不再单独保留；
> 答辩材料（md / pptx / docx）仍在仓库根目录，见文末。

## 界面预览

| | |
|---|---|
| `预览图/01-今日.png` 今日总览 | `预览图/02-课表.png` 课表与周表 |
| `预览图/03-喝水.png` 喝水打卡 | `预览图/04-专注.png` 番茄钟 |
| `预览图/05-日程.png` 日程分区 | `预览图/06-设置.png` 设置 |
| `预览图/07-深色模式.png` 深色 | `预览图/08-统一提醒弹窗.png` 提醒弹窗 |
| `预览图/09-最大化铺满.png` 最大化 | `预览图/10-目标估算与快捷键.png` 目标估算 |
| `预览图/11-识图确认.png` 识图确认框 | |

## 目录结构

```
咕咚校园.py          窗口装配：侧栏、页面切换、提醒计时循环
gd/
  paths.py           程序目录 / 素材目录 / 数据文件路径（源码与打包都适用）
  theme.py           浅色深色两套配色、字体、DPI
  widgets.py         自绘控件：圆角按钮、可打字步进器、进度环、柱状图、热力图、开关、提醒弹窗
  page_base.py       页面骨架 + 卡片 / 标题 / 空状态等通用件
  page_today.py      今日总览
  page_course.py     课表：今日课程、周表网格、识图导入与确认框、上课提醒开关
  page_water.py      喝水打卡、统计、人设陪伴
  page_focus.py      专注：番茄钟、今日统计、近七天
  page_tasks.py      日程分区、新增/编辑、截图识别确认
  page_settings.py   提醒、目标（身体情况估算 + AI 复核）、启动与快捷键、AI、外观、数据
  store.py           唯一数据层：data.json 读写 + 旧数据迁移
  water.py           饮水记录与统计（杯数、糖分、连续天数、周趋势、热力图）
  course.py          课表算法：节次/周次、今日课程、下节课、WakeUp 导入导出、识图结果归一化
  focus.py           番茄钟状态机与统计（纯函数，tick 只吃"过了几秒"）
  remind.py          统一提醒引擎（喝水 + 日程 + 上课）
  rules.py           日程分区与时间解析（沿用「日程表」那条线，纯函数）
  parser.py          截图 → 日程草稿 / 课表 JSON（OpenAI 兼容接口）+ 纯文本问答
  datepicker.py      日历式时间选择控件
  quotes.py          120 条提醒话术（来自 AIGC 文案库）
  content.py         按时段/日程挑场景，再按人设取话术
  ai.py              唯一的大模型入口（AI 写一句 / AI 复核饮水目标）
  hotkey.py          全局热键：隐藏窗口 + 消息循环线程，动作回主线程执行
  autostart.py       开机自启动：往「启动」文件夹写一个 .vbs（不写注册表）
assets/
  brand/ hero/ role/ mood/    IP 素材（圆角与圆形已在打包前处理好）
```

## 数据模型（data.json）

```json
{
  "version": 3,
  "water": {
    "goal": 8, "sugar_limit": 25.0,
    "log": { "2026-11-28": [ {"t": "09:12", "kind": "water", "ml": 300, "sugar": 0, "name": ""} ] }
  },
  "tasks": { "items": [ { "id", "title", "due", "due_hint", "notes", "status", "created_at", ... } ] },
  "course": {
    "table_name": "我的课表", "semester_start": "2026-09-07", "total_weeks": 18,
    "slots": [ { "node": 1, "start": "08:00", "end": "08:45" }, ... ],
    "items": [ { "id", "name", "teacher", "room", "day": 1, "start": 1, "end": 2,
                 "weeks": [1, 2, 3, "..."] } ],
    "remind": { "enabled": true, "advance_min": 30 }
  },
  "focus": { "work": 25, "short": 5, "long": 15, "rounds": 4,
             "log": { "2026-11-28": [ { "t": "09:25", "min": 25, "task": "", "mode": "work" } ] } },
  "companion": { "role": "shuijing", "last_line": "", "celebrated": "" },
  "ai": { "base_url": "", "model": "", "api_key": "" },
  "remind": { "enabled": true, "water_interval": 45, "quiet_from": "23:00", "quiet_to": "07:00",
              "advance_min": 15, "snooze_min": 10, "sound": true,
              "last_water_at": "", "snooze_until": "", "fired": {} },
  "shell": { "autostart": false, "hotkey": true },
  "ui": { "theme": "light", "page": "today",
          "profile": { "sex": "female", "weight": 55, "activity": "light",
                       "climate": "mild", "body": "normal", "applied": false } }
}
```

课表存「节次区间 + 周次列表」而不是时间：作息改了只动 `slots` 就全体生效，
单双周也不用再加一个 type 字段。`semester_start` 为空时按本周一算第 1 周，
第一次打开课表页会自动落库一个值（不然周次永远停在第 1 周）。

`shell.autostart` 只是界面用的镜像，真实状态以「启动」文件夹里有没有那个 .vbs 为准
（`autostart.is_enabled()`），这样用户在别处删掉文件也不会两边打架。
`ui.profile` 的字段必须都写在 `store.DEFAULT` 里：`_merge()` 只认默认结构里有的键，
不在里面的字段读盘时会被丢掉。

两个刻意的设计：

1. **一条记录 = 一杯。** 白水和饮料都算一杯，饮料额外记糖分。旧版把"杯数""饮料数""打卡杯数"
   分成三处存，同一个事实存三遍，对不上账就是这么来的。
2. **任务只存三种状态**（pending / someday / done）。"已过期""进行中""待设时间"都是打开程序时
   按当前时间算出来的，不落库——所以不需要后台任务去刷字段。

### 「不急」只有一条通路

条目上只落一个 `status`。早期版本的编辑对话框返回的是布尔 `someday`，而保存走的是
`merged.update(dlg.result)`——整包合并只给条目添了个没人读的键，`status` 一点没动，
所以**编辑已有条目时勾「标记为不急」完全没有效果**（新增那条路径倒是走对了，所以问题只在
"改"上，很容易漏测）。

现在对话框返回换算好的 `status`，换算交给纯函数 `rules.apply_someday()`：

- 勾上 → 无条件 `someday`（用户明确点了，比 pending / done 都优先）；
- 取消 → 只有原本是 `someday` 才回到 `pending`，其余原样返回。
  这一条是为了编辑一条**已完成**的日程时、没动复选框，保存后不会把它变回未完成。

新增与编辑共用同一个入口；`_apply_edit()` 只认 `title / due / due_hint / notes / status`
五个字段，不再整包 update。老数据里那些 `"someday": true` 的野键，在 `Store._fix_tasks()`
读盘时兑现成状态再删掉，用户之前点过的不会白点。

标记成功后「不急」分区会自动展开——它默认是折叠的，条目一进去就像凭空消失，同样会被
当成"没效果"。

## 统一提醒是怎么合的

```
每 20 秒 tick
  ├─ 静默时段？ → 整轮跳过（喝水与日程一视同仁）
  ├─ 喝水：max(上次喝水, 上次提醒, 稍后再说) + 间隔 ≤ 现在，且今天未达标 → water 事件
  ├─ 日程：每条 pending，fire_at = due - advance，未提醒过、未过期超 3 小时 → task 事件
  └─ 有事件 → mark_fired（按 id|due 去重）→ 一个弹窗，内容合并
```

改提醒参数不会立刻弹窗，靠三条约束：

1. **锚点只认今天的**（`_today()`）。昨晚 22:00 的 `last_water_at` 不是今天的记录，
   否则早上一开程序 due 早就是过去时，立刻弹一次——看起来就像"自己冒出来的"。
   今天一条记录都没有时由 `prime()` 把锚点设成此刻，从这一刻开始计时。
2. **「稍后 10 分钟」就是 10 分钟后的那个时刻**（`snooze_until` 直接当 due），
   不再在它上面叠加一次间隔。
3. **改完设置不追债**：`Engine.rearm_if_due()`——间隔调小后按旧锚点算出来已经是过去时的，
   就地把锚点挪到现在，下次从新间隔开始算，而不是立刻补一个弹窗。

## 数字输入：能打字就不该点十下

`widgets.Stepper` 中间是 `Entry` 而不是 `Label`——喝水间隔从 45 改到 15，
点加减号要六下，打字只要一次。几条约定：

- 回车、小键盘回车、失焦（点到别处）都提交；回车提交完顺手把焦点还给窗口；
- Esc 放弃这次修改，值退回上一个；
- 只收数字（`validatecommand` 拦字母和符号），空着不改动；
- 超范围当场夹到边界并回显（写 999 → 240），不报错弹窗；
- ↑/↓ 按 `step` 微调，加减号同一步长；值不在刻度上时先对齐（间隔手打成 1、步长 5，
  点 + 落到 5 而不是 6）；
- 回调有两种：老的 `command(delta)` 和新的 `on_set(value)`（收到夹好的绝对值），
  课表对话框、专注时长走前者，设置页走后者。

### 焦点：tkinter 不会自己把焦点收回来

点到 `Frame` / `Canvas` / `Label` 上时，tkinter **不转移键盘焦点**——它只转移给"本身
接受焦点"的控件。于是输入框一旦聚焦就再也退不出去：光标一直闪、边框一直亮，
表现出来就是"卡在输入状态"。`App._blur_editing()` 在 `bind_all("<Button-1>")` 上补一手：
点在非文本控件上就把焦点还给窗口（顺带触发 `FocusOut` 提交值）；点在另一个输入框、
或者点在提醒弹窗 / 日期弹层里则不插手。

同一个坑还有一个视觉版本：`Card` 是 `highlightthickness=1` 的 `Frame`，只设了
`highlightbackground` 没设 `highlightcolor`，而 Tk 的规矩是"焦点落在容器内部时，
容器的描边改用 `highlightcolor` 画"——默认值 `SystemWindowFrame` 是 #646464 的深灰。
点一下卡片里的输入框，整张卡片就被框上一圈洗不掉的深色边。现在 `Card` 把两个颜色
设成同一条 `line`，边框恒定。

配套的是**不做整页重建**。原来点一下会 `App._rebuild_all()`——侧栏、当前页全部拆掉重搭，
观感就是"刷新了一下"。现在这些回调只改受影响的控件：

| 改的东西 | 谁在动 |
|---|---|
| 喝水间隔 / 稍后再说 / 日程提前 | 只写 store + 更新提示行 + 侧栏「下次提醒」（间隔 1–240 分钟） |
| 目标杯数 | 步进器自己 + 设置页提示；喝水页另有一套 `_sync_goal()` 同步环、柱状图、统计 |
| 身体情况 | 只换那两颗粒子的 `kind`，重算建议文案与「设为 N 杯」按钮 |
| 专注时长 | 模式按钮文字、当前环、近 7 天目标线 |
| 上课提醒开关 | 只换那颗按钮的文字与样式 |
| 喝水页整体 | `WaterPage.refresh()` 只改数字、环、柱状、热力图、话术与角色卡配色，只有「今天的记录」那排 chip 重建 |

只有换主题、导入数据、清空数据还走整窗重建——那几种本来就该全部重画。

## 身体情况 → 饮水目标

`water.suggest_goal(profile)` 是纯函数，口径写死在文件开头：

- 体重 × 30 ml/kg（国家卫健委科普口径的「体重 × 0.03 L」）；
- 兜底下限取《中国居民膳食指南(2022)》：温和气候、低活动量成年男 1700 ml、女 1500 ml；
- 再按活动量（0/300/600/900）、气温（-200/0/+400）、状态（0/+200/+300）逐项加；
- 结果夹在 1200–4000 ml，再折成杯数（每杯 300 ml，4–16 杯）。

`ai.advise_goal(cfg, advice)` 只做判断和解释：要求模型回一行 `杯数|建议`，
数字被夹回估算值 ±3 杯，越界就收到边界并标注原因。**数字永远由程序算**，
和「AI 写一句」是同一套原则——模型再飘也改不出荒唐目标。

## 课表：识图为主，WakeUp JSON 为辅

三条入口：截图让多模态模型认（`SCHEDULE_PROMPT` + `course.from_model()`）、
WakeUp JSON（`parse_wakeup()`）、在周表上点格子手加。

### 识图导入

链路和日程页的截图识别共用 `parser.py` 的编码与 HTTP，只有两处参数不同：

- `max_tokens` 给到 4000。一张课表二三十门课，1500 只够写一半，被截断的 JSON
  看起来像"模型不会"，其实只是写不下；
- 图片长边放宽到 2000。课表格子里的字本来就小，压到 1600 糊成一团。

`course.from_model()` 是这条线的业务边界，做三件事：

1. **中文星期翻译**。模型很爱写"周一""星期三"，`normalize_item()` 只认 1–7，
   不翻译的话 `_int("周三")` 会静默落成周一；
2. **只给时间不给节次的反查**。`startTime` 按作息表查到起始节，`endTime` 查到
   收尾节（"15:25–17:00" → 第 7–8 节），这样教务系统那种只标时间的表也能用；
3. **单双周合并**。模型常把同一门课的单周格、双周格输出成两条，键取
   （课程名 + 星期 + 起止节）合并周次，否则课表上会出现两条一模一样的课。

`confidence` 只服务于确认框，写库前由 `page_course._merge()` 摘掉——它不该落进
data.json。

确认框（`CourseScanDialog`）不是客套：课表错一节就是走错教室，所以模型结果先
列出来让人逐门勾，低把握（< 0.6）的还会标一句"建议核对"。
合并规则与 JSON 导入共用一份，重复识别同一张图只会更新，不会翻倍。

### 上课提醒

**不走日程表**。课表几十门课，全塞进日程等于复制一份课表，日程页会彻底没法用。
所以 `remind.course_events()` 直接读 `course.classes_today()`，每节课开始前
`advance_min`（默认 30）分钟弹一次，去重键是 `c|<课程id>|<上课时刻>`：下一周
同一门课会再提醒一次，同一节不会重复弹。

已经用「顺便加进日程」加过的课会被跳过（按标题 + 时间比对），避免同一节课弹两遍。
`to_task()` 仍然保留，用于"这一节我想单独盯着"的场合。

### WakeUp JSON

导入走 WakeUp 课程表的 JSON（`CourseDetailBean`：`courseName / day / room /
teacher / startNode / endNode / startWeek / endWeek / type`，type 0 每周、
1 单周、2 双周）。这个格式是 GitHub 上那批教务导出脚本（如 `hyl64/shnu-`
的 `wakeup_gen.py`）的事实标准，所以按它做主线，另外兼容 `{"courses": [...]}`
这种带外壳的写法。

内部统一成 `weeks` 列表，导出时再收回去：能压成单双周就写 `type=1/2`，
压不住才按连续段拆行——否则一门单周课会被拆成 8 条同名记录，导进 App 像 bug。

## 专注：状态放窗口，不放页面

`App.focus` 是一个 dict（mode / left / total / running / task / round），
`App._focus_loop()` 每秒 `focus.tick()` 一次。放页面对象里不行：窗口放大时
`_rebuild_all()` 会重建整页，计时器会归零。

`focus.tick(state, seconds)` 只吃"过了几秒"，不读时钟，所以可以直接写断言。
休息不记日志——记了"今天 12 条记录"里一半是 5 分钟短休，统计会虚高。

一个跨页联动：专注进行中（work 段），`App._tick()` 会把 water 事件过滤掉，
但**不**调 `mark_fired`，所以这一轮结束后 due 还停在原地，下一个 tick 自然补一次。

## 界面约定（改布局前先看这几条）

- **三个倍率各管一件事**（`theme.py`），改之前先分清是哪个：
  - `scale` 布局倍率 = DPI/96，管间距和控件像素尺寸（`t.px()`）；
  - `ppp` 每磅像素数 = DPI/72，管字号换算（`t.f()`）。Tk 的 `tk scaling`
    就是"每磅像素"，系统默认 dpi/72；**写成 dpi/96 会把所有字号压小 25%**，
    高分屏上字小就是这么来的；
  - `ui` 字号倍率（1.0–1.22），跟着窗口宽度走：普通窗口 1.0，全屏 1.2 左右，
    `t.grow()` 让进度环、图表、弹窗宽度一起长。
- **侧栏基准 240 px**，导航项 `208×54`（`咕咚校园.py` 顶部 `SIDE_BASE` /
  `NAV_H_BASE`），宽度随 `ui` 放大，全屏约 288。导航项的图标位置、字号都按
  高度比例算，改 `NAV_H_BASE` 一处就整体等比缩放。
- **字号是命名字体**：`t.f()` 返回 `tkfont.Font` 而不是元组，`t.set_ui()` 改一次
  size，所有标签和画布文字立刻跟着变；但按钮、进度环这些"按字号量出来的尺寸"
  不会自动变，所以 `App._apply_ui_for_size()` 会重建一次界面（拖动窗口时
  有 260 ms 防抖，只重建一次）。
- **滚轮是像素级的**（`ScrollFrame.STEP_PX = 62`，canvas `yscrollincrement=1`）。
  按"行"滚时触摸板的小 delta 会被 `int()` 截成 0，手感就是滚不动。
  滚轮事件由主窗口统一接（`App._on_wheel`），不靠 canvas 的 `<Enter>/<Leave>`
  ——鼠标移到卡片上会被误判成"离开画布"，滚轮时灵时不灵。
- **窗口放大时页面要铺满**：`ScrollFrame` 把 body 高度设成 `max(视口高, 内容高)`，
  所以内容不满一屏时页面也撑得开；内容变多后靠 `refit()` 重新量一次
  （body 尺寸没变就不会有 `<Configure>`，不补这一下滚动区会停在旧高度）。
- **文案里的 emoji 不进界面**：`content.clean()` 会去掉 BMP 外的字符，以及
  ✨✅ 这类 Tk 画成碎字形的符号段（U+2600–U+27BF 等），文案原文仍完整
  保留在 `quotes.py`。

## 加功能时改哪里

| 想做的事 | 改哪里 |
|---|---|
| 改配色 | `theme.py` 的 `LIGHT` / `DARK`，页面里只用语义键 |
| 加一个页面 | 新写 `page_xxx.py`（继承 `BasePage`），在 `咕咚校园.py` 的 `PAGES` 里加一行 |
| 加一种提醒来源 | `remind.py` 增加一个事件生成函数，并在 `collect()` 里并入 |
| 改课表作息 / 节次 | `course.py` 的 `DEFAULT_SLOTS`，或在课表页「编辑作息」 |
| 改课表导入格式 | `course.py` 的 `parse_wakeup()`（WakeUp）或 `normalize_item()`（通用字段别名） |
| 改识图提示词 | `course.py` 的 `SCHEDULE_PROMPT`；模型输出怎么收由 `from_model()` 决定 |
| 改上课提醒提前量 | 课表页「学期与作息」那一行，或 data.json 的 `course.remind.advance_min` |
| 改数字框的行为 | `widgets.Stepper`：`validatecommand` 管能打什么字，`_commit` 管夹取与提交 |
| 改某个参数的取值范围 | 调用处的 `Stepper(..., lo, hi, step=...)`，夹取在控件里，回调收到的一定合法 |
| 改番茄钟规则 | `focus.py` 的 `MODES`；时长本身在 data.json 的 `focus` 段 |
| 改饮水量估算的系数 | `water.py` 顶部 `WATER_ML_PER_KG` / `SEX` / `ACTIVITY` / `CLIMATE` / `BODY` |
| 改全局热键 | `hotkey.py` 的 `PLAN`（每个动作可以写多组备选，被占用会自动顺位） |
| 改话术 | `quotes.py`（由文案库生成，保持结构即可） |
| 换 AI 供应商 | 设置页填地址/模型名即可，代码里没有硬编码供应商 |
| 打包成 exe | `pyinstaller -w -F --add-data "assets;assets" 咕咚校园.py`；数据会写在 exe 同目录 |

## 自测

逻辑部分（饮水统计、连续天数、提醒触发、静默时段、日程分区、课表周次、番茄钟计时、
配置持久化）不依赖界面，可以直接用脚本跑断言；`water.py`、`remind.py`、`rules.py`、
`course.py`、`focus.py` 里没有全局状态，便于单测。

课表三条链路可以这样验一遍（不联网、不改数据）：

```python
from datetime import datetime
from gd import course, remind

# ① WakeUp JSON 往返
items, meta = course.parse_wakeup([
    {"courseName": "高等数学", "day": 1, "startNode": 1, "endNode": 2,
     "startWeek": 1, "endWeek": 16, "type": 0},
])
assert course.export_wakeup({"items": items})[0]["courseName"] == "高等数学"

# ② 识图结果归一化：中文星期 + 单双周合并
rows = [{"courseName": "物理", "day": "周三", "startNode": 1, "endNode": 2, "weeks": "1-15单"},
        {"courseName": "物理", "day": 3, "startNode": 1, "endNode": 2, "weeks": "2-16双"}]
merged = course.from_model(rows)
assert len(merged) == 1 and merged[0]["day"] == 3 and merged[0]["weeks"] == list(range(1, 17))

# ③ 提前 30 分钟：13:30 的课，13:00 触发，12:59 不触发
data = {"semester_start": "2026-11-23", "total_weeks": 18,
        "slots": [{"node": s[0], "start": s[1], "end": s[2]} for s in course.DEFAULT_SLOTS],
        "items": [{"id": "c1", "name": "高等数学", "day": 6, "start": 5, "end": 6,
                   "weeks": list(range(1, 17))}]}
pairs = course.classes_today(data, datetime(2026, 11, 28, 10, 0))
assert pairs[0][1].strftime("%H:%M") == "13:30"
```

## 素材来源

`assets/` 里的头像、贴纸、页面插画来自原「咕咚校园桌面助手」自带资源（同一条 IP 设定），
打包前已按用途裁成圆形/圆角并缩放到目标尺寸，运行时不依赖 Pillow。

## 答辩材料

| 文件 | 内容 |
|---|---|
| `咕咚校园-项目介绍与答辩说明.md` | 项目定位、差异化、答辩 Q&A |
| `咕咚校园-项目方案.pptx` | 方案汇报（页面结构与小程序的对应关系） |
| `咕咚校园-项目文档-目录版.docx` | 项目文档目录版 |

答辩材料是原来那条汇总线留下的，讲的是「桌面 + 日程 + 小程序」整体；
本分支只提供桌面端代码，小程序原型与 AIGC 素材包不在这里，
需要看那部分请回 `豆包-AIGC素材与小程序原型` 分支。

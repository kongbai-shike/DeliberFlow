# 多智能体圆桌会议（毕设原型）

一个用 LangGraph + FastAPI + Vue 3 做的多智能体会议原型：若干角色专家就同一议题开会，观察员每轮把发言压成摘要并量化共识，最终输出「结论 + 共识轨迹 + 未被解决的异议」。前端是 Vue 3 + Element Plus + ECharts，后端是 FastAPI（SSE 流式推送会议进程），会议引擎仍是 LangGraph。

会议怎么开是可插拔的：同一张会议图支持三种**收敛模式**（同步德尔菲 / 自由群聊 / 投票聚合），换模式不改图结构，只换「谁能看到谁」和「什么时候停」。这样同一个议题可以在三种组织方式下各跑一遍，把「讨论方式」当成实验变量来量化。

它想回答的问题不是「让 AI 聊起来」，而是：

1. 多个立场不同的 Agent 能否在没有人类主持的情况下收敛到**可执行**的共识？
2. 如果能，收敛过程能否被量化、被看见？
3. 如果不能，系统能否诚实地承认「没谈拢」，而不是编一个流畅的假共识？

## 快速开始

> 目录名是 `project/demo`（不是 `meeting_demo`）。下面所有命令都在 `project/demo` 里执行；
> 在别处执行会报 `ModuleNotFoundError: No module named 'backend'`。

Windows 上最省事的方式是双击 `start.bat`（等价于 `start.ps1`）：它会先检查依赖、`.env`、
前端产物和端口占用，四项都通过才启动 uvicorn，任何一项不满足都会直接告诉你缺什么。

手动步骤：

```bash
cd project/demo                  # 必须在这个目录，backend 是相对它的包
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
```

在 `project/demo/.env` 写入（当前用 OpenCode Go 订阅，比官方直连便宜）：

```dotenv
OPENAI_BASE_URL=https://opencode.ai/inference/go/openai/v1
OPENAI_API_KEY=oc_sk_...
LLM_REASONING_EFFORT=low
```

想换回官方 DeepSeek 直连，把 `.env` 换成：

```dotenv
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=sk-...
LLM_MODEL=deepseek-flash
```

官方直连当前支持的模型名是 `deepseek-flash` 和 `deepseek-v4-pro`；不设 `LLM_MODEL`
会沿用默认值 `deepseek-v4.1-flash`（只适用于 Go 网关），直连会报 400「模型不支持」。
想要更强的推理可改成 `LLM_MODEL=deepseek-v4-pro`，成本与延迟通常也会上升。

两个网关的差异写在 `meeting/llm.py` 里，改配置时留意：

| 约束 | 说明 |
| --- | --- |
| `x-opencode-session` | Go 网关**必需**，缺了直接 400 `MissingSessionID`。客户端按进程+线程生成稳定 id，可用 `OPENCODE_SESSION_ID` 覆盖 |
| reasoning 计入 `max_tokens` | `deepseek-v4.1-flash` 在 Go 上默认满档思考，裁判提示词给 900 时 reasoning 会把预算吃光、正文为空。客户端对推理模型抬到 2500 下限，并默认 `reasoning_effort=low` |
| 模型 id | `LLM_MODEL` 环境变量可覆盖，默认 `deepseek-v4.1-flash`（Go 上另有 `deepseek-v4-pro`；官方直连用 `deepseek-flash` / `deepseek-v4-pro`） |

启动后端（FastAPI，同时托管前端静态文件）：

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### 跑不起来时按这个顺序查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `No module named 'backend'` | 不在 `project/demo` 里启动 | `cd project/demo` 再启动 |
| 浏览器一直白屏 / 转圈 | 前端没构建，或 JS 没压缩 | 确认 `frontend/dist/index.html` 存在；后端已开 gzip（2.19MB → 720KB） |
| `[Errno 10048]` 端口被占用 | 上一次的服务还在跑 | `netstat -ano \| findstr :8000` 找到 PID，`Stop-Process -Id <PID> -Force` |
| 页面能开但点「开始会议」无反应 | 后端没起 / 端口不一致 | `curl http://127.0.0.1:8000/api/health` 应返回 `{"status":"ok"}` |
| 会议跑到一半报 500 | `.env` 里的 key 失效或额度用尽 | 看后端控制台的首个 traceback，通常含 `401` 或 `insufficient` |
| 公网 `meeting.xiesy.me` 打不开 | instabox 机器被平台暂停，或容器里服务掉了 | 访问一次公网 URL 会唤醒；仍不通就看 keeper 日志 |

开发前端（热更新，代理 /api 到 8000）：

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # 产物进 frontend/dist，由后端直接托管
```

打开 http://localhost:8000 即可使用（已构建 dist 时）。默认辩论 8 轮（不含开场轮），最多 20 轮；一旦判定「已收敛」会提前结束，不会硬跑满。

或命令行跑一场并自动存档（不依赖前端）：

```bash
python run_cli.py --preset 1 --rounds 3
python run_cli.py --preset 2 --agents market,finance,risk,product --rounds 3

# 换收敛模式
python run_cli.py --preset 1 --mode free_chat --rounds 3

# 套用场景模板（模式、议程、准则、角色、轮数全部跟随模板）
python run_cli.py --scenario quick_poll --no-save
python run_cli.py --scenario product_brainstorm --rounds 3   # 显式参数覆盖模板
```

多模式对比实验（同一批议题 × 三种模式，产物进 `project/experiments/`）：

```bash
# 先小规模试跑，确认耗时与 token 预算
python run_experiment.py --topics price_war --modes delphi,free_chat,vote --rounds 3 --repeats 1 --name pilot --no-save-runs

# 正式批次：3 议题 × 3 模式 × 1 次，约 40 分钟
python run_experiment.py --topics price_war,ai_budget,four_day_week --modes delphi,free_chat,vote --rounds 4 --repeats 1 --name main-v1 --no-save-runs
```

产物：`raw.jsonl`（每场一行，含共识轨迹与 token）、`summary.csv`（按 议题×模式 聚合）、`README.md`（本批次口径）。实验设计与预期结论写法见 `project/docs/多模式对比实验方案.md`。

### 批次可续跑：追加、补单场、重算汇总

```bash
# 议题分批跑完之后，把记录追加进同一批次（aggregate 按全量重算）
python run_experiment.py --topics four_day_week --repeats 3 --rounds 4 --name main-v7 --append

# 某一场因为「LLM 返回空内容」之类的原因失败时，只补那一场（不重跑整批）
python fill_gap.py --append-to main-v7 --topic price_war --mode vote --repeat-start 3 --runs 1

# 手工合并 raw.jsonl 之后，只重算 summary.csv / README.md，不跑新样本
python run_experiment.py --name main-v7 --regen-only

# 统计报告（区间、配对差、双通道相关性、轨迹形态）
python analyze_experiment.py main-v7
```

`--append` 与 `--regen-only` 都会先读回 `raw.jsonl` 里已有的成功样本，所以聚合结果永远按全量算——没有这两个开关时，第二次追加会把第一批的汇总覆盖掉。

测试：

```bash
pytest -q tests
```

## 三种收敛模式

| 模式 | id | 角色能看到什么 | 轮次 | 对应 |
| --- | --- | --- | --- | --- |
| 同步德尔菲 | `delphi` | 只看观察员压缩后的**累计摘要**（同轮互不可见） | 多轮，共识达标提前结束 | 经典 Delphi / 本项目原始基线 |
| 自由群聊 | `free_chat` | 本轮**前面已发言者的原话** + 未发言者的摘要 | 多轮 | AutoGen GroupChat 式的顺序发言 |
| 投票聚合 | `vote` | **什么都看不到**，也没有下一轮 | 1 轮 | JEV 式群体判断，作为「交流有没有用」的对照基线 |

实现上只有一层薄抽象：`meeting/strategies.py` 里的 `Strategy` 只负责三件事——给每个角色拼「别人说了什么」（`peers_section`）、写进系统提示词的会议机制说明（`mechanism`）、以及停止判定（`finalize_status`，投票模式用它把 `continue` 改写成 `converged`/`voted`）。加第四种模式 = 写一个子类 + 注册，图不用动。

关键约束：**机制说明必须和真实注入的信息严格一致**。德尔菲模式下如果提示词里留着「你可以回应他人」，模型就会编造「我听到了某某说」的记忆。三种模式的可见性写死在提示词里，并由 `tests/test_strategies.py` 断言（德尔菲的 peers 段不能出现原话、投票模式连摘要都不能有）。

### 议程模板（分阶段开会）

收敛模式管的是**「谁能看到谁」**，议程模板管的是**「现在该干什么」**。两者正交：同一套 Agent、同一张图，阶段不同，对发言的硬要求就不同。

不分阶段时，模型从第一轮就直接选方案——实测就是这样，"产品头脑风暴"会退化成"三个人各自表个态"。`meeting/agenda.py` 把会议拆成阶段，每阶段带一句**写进提示词的硬要求**：

| 议程 | id | 阶段链 | 总轮数 | 适用 |
| --- | --- | --- | --- | --- |
| 头脑风暴 | `brainstorm` | 发散(2) → 归类(1) → 收敛(2) | 5 | 需求早期：先要"至少两个具体做法 + 各自前提"，再归类合并，最后才允许选 |
| 设计评审 | `review` | 独立评审(1) → 逐条质询(2) → 定稿(1) | 4 | 方案评审：第一轮强制独立（不许参考别人），第二轮必须点名回应别人的否决理由 |
| 决策谈判 | `negotiation` | 立场陈述(1) → 交叉质询(2) → 条件谈判(2) → 裁定(1) | 6 | 预算/投资：先一句话立场，再谈条件（给什么条件我改主意），最后裁定 |
| 单轮 | `single` | 1 轮 | 1 | 投票基线与快速表态 |

几个设计要点：

- **阶段定位靠累计轮数**（`AgendaPlan.stage_at`），不是靠"当前是第几阶段"这种外部状态——所以议程中途改不了也不需要改，`tests/test_agenda.py` 断言了定位与 `index_at` 一致。
- **硬要求必须真的不同**。发散阶段的提示词里写"不要急着选方案"，收敛阶段写"必须落到选择"。测试断言这两段文本不相等且各自包含关键句——分阶段如果只是换个标题，等于没分。
- **发散阶段的产物被显式收集**。观察员每轮输出 `proposals`（谁的、什么做法、归到哪一类），报告里汇总成"提出的候选做法"一节。这是决策链里 S2（方案生成）的第一个可量化产物：能数出这场会一共想出几个做法、几个被合并。
- **轮数要够走完议程**。`tests/test_agenda.py` 断言每个场景模板声明的 `max_rounds` ≥ 它议程的总轮数，否则后几个阶段永远进不去，议程形同虚设。

CLI 与实验脚本都能指定：`--agenda brainstorm`（或 `none` 表示不分阶段）。`run_experiment.py` 默认跟随议题自身设定，所以加 `--agenda none` 就能做"分阶段 vs 不分阶段"的对照。

### 场景模板

`meeting/config.py` 的 `SCENARIO_TEMPLATES` 给出四套「角色 + 模式 + 议程 + 轮数 + 反馈」的默认组合，前端「场景模板」下拉一键套用：

| 模板 | 模式 | 议程 | 角色 | 用途 |
| --- | --- | --- | --- | --- |
| 设计评审 | 德尔菲 | 评审（4 轮） | 产品 / 风险 / 财务 | 评委先各自独立打分，再逐条质询，最后定稿 |
| 产品头脑风暴 | 自由群聊 | 头脑风暴（5 轮） | 产品 / 市场 / 财务 | 需求早期：先发散两个做法，再归类，最后收敛 |
| 预算/投资决策 | 德尔菲 | 谈判（6 轮） | 财务 / 市场 / 风险 / 法务 | 带条件的决策：什么条件下追加、什么条件下止损 |
| 快速投票 | 投票聚合 | 单轮 | 市场 / 财务 / 风险 | 无交流基线，用来对照讨论带来的改变 |

## 机制设计（以德尔菲模式为基线）

### 1. 同步德尔菲式轮次

每一轮里，所有 Agent 基于**上一轮结束时的状态**独立发言，同轮内互相看不到。这样做的原因：

- 避免「第一个发言的人定调」造成的锚定与从众；
- 让「观点变化」发生在轮与轮之间，便于测量 movement；
- 对比 AutoGen GroupChat 的广播模式：那边每个 Agent 看到所有人的原文，容易互相模仿语气、吸收立场。

自由群聊模式则刻意保留了这个「污染源」，用来做对照：如果讨论真的有用，它应该比投票基线更快收敛到更稳的结论；如果只是从众，共识会虚高而裁判分不动。

### 2. 每个角色有独立历史视图

Agent 每轮拿到的上下文是：

- 自己的最近 3 条完整发言；
- 其他 Agent 的**累计 brief**（观察员维护，≤60 字/人），不是原文；
- 本轮议程、当前核心分歧；
- 可选的匿名群体分布（A/B 实验变量）；
- 仅当观察员判定它跑题时，才有一条**只对它可见**的提醒。

这样角色一致性不依赖「每轮把长提示词重新拼一遍」，而是靠信息结构本身限制污染源。

### 3. 双通道共识 + 几何平均

- **分布共识（立场通道）**：每个 Agent 每轮输出对各「立场档位」（`stance_options`，随议题生成）的概率分布，先求平均分布，再算 `1 − 归一化广义 JS 散度`（底面 log2，上限按 `min(角色数, 档位数)` 归一化；全一致=1，完全对立→0）。v8 之前「各角色两两 JS 散度取平均」的做法在 4 档下会虚高到 0.98 左右，已弃用。
- **方案分布（辅助字段）**：每个 Agent 另外输出对各候选方案的概率分布，按同一公式算得 `option_consensus`（`final_distribution_consensus` 在 v8 指立场通道，`option_consensus` 只作辅助展示，不进入综合共识）。
- **裁判共识**：观察员单独判断「各方是否指向同一个可执行方案」，给 0~1 分。
- **综合共识**：`dist^(1-w) * judge^w`，默认 `w=0.5`；这里的 `dist` 是立场分布共识。

最初用算术平均时，出现过「三个人都选小幅降价、但执行条件完全对立」却被算成 0.87 的情况。改成加权几何平均后，任一通道低都会把总分拉下来——共识必须两个通道同时成立。

### 4. 收敛与僵局

综合共识 ≥ `0.78`，且最近两轮 movement 足够小 → `converged`；
movement 连续走低但共识不足 → `stable_partial`（稳定分裂）；
共识低且不动 → `deadlock`；
轮数用尽 → `max_rounds`。

UI 与报告都使用同一套状态标签，不把「轮数用完」写成「达成一致」。

### 5. 防偏题：三分类，而不是「偏了就拉回」

观察员每轮给每个 Agent 打一个标签：

- `on_topic`：在议题内；
- `role_emphasis`：角色职责范围内的合理强调（例如财务反复算现金流）——**不算偏题**；
- `drift`：真正无关的漂移。

只有 `drift` 会在下一轮收到定向提醒，要求说明该点与议题的关系或回到议题。粗暴拉回会抹掉角色价值，这一层区分是刻意的。

### 6. 未解决异议必须显式保留

最终异议清单有两个来源：

- 观察员逐轮记录的 `unresolved`（含「接受方案但执行条件有保留」的条件异议）；
- 程序化补齐：最终立场不是群体众数，或仍对非众数方案保留 ≥0.2 概率的 Agent。

报告里异议与「什么能改变它」成对出现。项目宁可输出「部分收敛 + 3 条异议」，也不输出一个没有摩擦的假共识。

## S5 决策裁定：把「聊得怎么样」折算成「能不能执行」

共识分只说明**大家有多接近**，不说明**该不该执行**。0.87 的共识可能是「三方都同意选 B、但对 B 怎么落地吵了三轮」，这种情况不该被写成「已达成一致，可以推进」。所以会议结束后还有一层程序化裁定（`meeting/decision.py`），把讨论结论、准则排序、未解决异议折算成一张决策卡：

| 裁定 | 触发条件 | 语气 |
| --- | --- | --- |
| `decide` 可以执行 | 共识过阈值 + 异议质量 < 0.18 + 没有待落实的前置条件 | go |
| `conditional` 有条件执行 | 共识过阈值但执行边界没闭合，或共识 ≥ 0.65 且众数方案有 1/4 以上支持 | hold |
| `defer` 暂缓再议 | 僵局 / 没有众数方案 / 最高支持率 < 25% | stop |
| `escalate` 升级裁决 | 讨论结论与准则排序冲突，且准则评估本身可信（一致性 ≥ 0.60） | stop |
| `baseline` 仅作基线 | 投票模式：没有讨论过程，只有先验聚合，不能定案 | flat |

三个设计决定：

1. **裁定由程序算，不交给 LLM。** 如果裁定方向每场重写都漂移，决策卡就退化成又一段散文，和历史报告里的「结论」节没有区别。程序化的代价是不会说漂亮话，收益是同一份事实每次算出来完全一致，判定规则可以写进论文当可复现的方法。
2. **报告只复述，不许改判。** `REPORT_SYSTEM` 里加了两条硬约束：decision 是程序裁定，不能把「有条件执行」写成「可以执行」；必须复述 `label`/`headline`，依据用 `rationale`，前置条件用 `conditions`，翻案用 `overturn`，空值不等于零也不许编。
3. **异议不是瑕疵，是执行边界。** `conditions` 直接取自未解决异议的「什么条件下会改变」，所以一张决策卡读完，知道该做什么、还差什么、什么情况要回来重开。

顺带有了一个一致性检查：`comparison.aligned` 把「讨论选出谁」和「准则算出谁」当两条独立通道，冲突时不是简单取一个，而是按准则评估的可信度决定升级裁决还是提示先校准权重。

### 分裂信号：分布饱和但裁判不高

main-v6 的 27 场数据里，分布通道几乎恒在 0.99 附近（0.9490~0.9997，26/27 场 ≥ 0.95），裁判分在 0.50~0.82 之间波动。**分布项近似常数，所以综合共识 `dist^0.5 × judge^0.5` 实质上是裁判分的单调变换，双通道并没有真正提供两个视角。**

> ⚠️ 早先这里写的是「两者相关系数 −0.011（n=18）」。该数字已被证伪：同一指标在三个批次上算出 **−0.011（n=18）/ −0.125（main-v4, n=26）/ +0.452（main-v6, n=27）**，符号不一致，n<30 时不可下结论。**「双通道名不副实」的正确论证是分布通道饱和（只看取值范围即可），不是相关系数。**

这不是要拆掉分布通道，而是把它当作一个**检测器**：分布 ≥ 0.95 而裁判 < 0.70 时，说明群体在方案层面已高度一致、但观察员判定理由仍有分歧——属于「同意选哪个、不同意为什么」的表面共识。决策卡会在这种会上挂一条警示，提醒执行时容易在细节上翻车。main-v6 的 27 场里有 10 场落在这个信号上。

### S6 溯源：每条异议挂回原话

决策卡上的「未闭合的异议」是对发言的**转述**（LLM 生成），转述不可核实：读者无法判断这句话是某个角色的原意，还是模型润色后的近似。所以异议与发言之间需要一条可点击的硬链接。

编号在发言产生时就钉死，不在报告阶段回填：

- `turn_node` 每产出一条发言就写入 `speech_id = f"r{round_index:02d}-{agent_id}"`（`meeting/graph.py`），形如 `r03-market`。用「轮次 + 角色」而不是自增序号，是因为自增序号依赖遍历顺序，一旦报告阶段的遍历顺序或过滤条件变了，编号就会整体错位，而错位的编号在界面上看起来完全正常——这是最难发现的一类 bug。
- `report.py` 建一张 `(round, agent) → {speech_id, round, name, speech}` 的索引，`_speech_ref` 精确命中轮次；该轮不存在时回退到该角色最新一轮，仍查不到就返回 `None`，不编空壳引用。
- `decision.py` 的 `dissent` 每项透传 `speech_id / round / excerpt`（摘录截 120 字），`excerpt` 与 `speech_id` 一起走，界面不需要自己再查一遍。
- facts 里额外给一张扁平的 `speech_index`（`speech_id → {round, agent, name}`），前端靠它把 id 翻译成轮次，不必把整份 turns 传一遍。

前端（`MeetingView.vue`）的「跳到原话」把这条链路闭合：点击后切到「逐轮记录」标签页 → 展开对应轮次 → 滚动到那条发言 → 用 `.is-target` 高亮 2.4 秒。发言列表是 `el-collapse` 的懒渲染，刚展开时 DOM 还不存在，所以滚动是 `nextTick` 之后短轮询 6 次而不是一次性 `scrollIntoView`。

**导出的 markdown 也要能反查**：界面跳转依赖前端 DOM，而报告文件是另一条交付路径（论文附录、转发给别人的 md 都没有界面）。所以 `report.trace_appendix` 会在报告末尾追加一节「异议出处（程序生成）」，逐条列出 `编号（角色，轮次）：摘录`。

这一节刻意**不交给 LLM 写**：编号是 `rNN-agent` 这样的精确字符串，模型复述时容易写成 `r3-market`、`r03 市场专家` 或直接漏一条，而报告是导出物，错一位就跳不到原话，读者手上又没有界面可以核对。于是分工是——模型负责叙述，程序负责编号。`report_node` 在 LLM 成功和回退两条路径上都追加，且只在有可溯源条目时才追加（宁可没有这一节，也不给一个只有标题的空壳）。

**旧存档兼容**：2026-12-09 之前的存档没有 `speech_id`。索引会按 `r{round:02d}-{agent}` 就地推导，界面照常能跳；但 `excerpt` 为空，按钮退化成「跳到原话」不带编号。降级是显式的——宁可少一个编号，也不显示一个猜出来的编号。

对应测试 `tests/test_traceability.py`（19 例）钉的是这一层的契约：编号在 `turn_node` 里生成且唯一、精确轮次优先于最新轮、查不到返回 `None`、摘录截断、旧存档能推导、`dissent` 透传且容忍 `evidence` 缺失或类型错误、异议条数封顶 4 条；以及附录在 LLM 路径和回退路径上都出现、无可溯源条目时为空、格式错误的 `evidence` 被跳过、追加位置在正文之后。

## 可视化

- 综合/分布/裁判三条共识曲线 + 收敛阈值线（会议页右侧有**固定不随滚动**的迷你趋势图）；
- 每轮位移柱状图、角色一致性曲线；
- 群体平均占比饼图、单个 Agent 饼图；
- 各方案支持率随轮次的堆叠迁移图；
- 逐轮记录（摘要、评分、发言、分布、议程）；决策卡异议可点击跳回该条原话并高亮（S6 溯源）；
- 最终报告 Markdown 与整场 JSON 下载（历史运行页回看）。

> 关于 JEV：本项目只借鉴「每个 Agent 输出方案概率分布、用占比图呈现」的界面形态，**不是**对 JEV 的复现或接入。`feedback=distribution` 是一个可开关的实验变量，用来检验「看到匿名群体分布」究竟加速收敛还是造成从众，而不是默认开启的机制。

没有直接接 JEV，有三个理由：

1. 它是**输出形态/聚合层**，不是可调用的框架或算法。公开资料里找不到可复现的聚合规则（加权平均、对数池化还是 LLM 直接打分），硬接等于引入一个无法解释的黑箱，答辩时说不清共识是讨论出来的还是公式算出来的。
2. 本项目的研究对象是**讨论过程**。只保留「分布」会丢掉 speech、立场改变的理由和谁向谁让步，报告会退化成几个百分比；而角色一致性、防偏题、异议保留都依赖原文与摘要。
3. 更严谨的用法是把它当**对照组**而不是默认机制：单轮独立分布聚合（不讨论）vs 多轮讨论，比较最终共识、轮数与异议数量，才能回答「讨论到底增加了什么」。

## 与 AutoGen 2 的关系

调研过 AutoGen v0.4（AutoGen 2.0）的 GroupChat：共享线程、`GroupChatManager` 选发言者、`speaker_selection_method`、`max_round`、发言转移约束。本原型借用了「群聊 + 发言者调度 + 终止条件」的组织思路，但没有引入 AutoGen 依赖，原因：

- 项目技术栈要求 LangGraph；
- AutoGen 的「广播原文给所有人」正是角色漂移的来源；
- 同步轮次 + 摘要视图需要自己控制状态结构。

## 目录

```
meeting_demo/
  backend/
    main.py              FastAPI 后端：/api/meta、SSE 会议流、历史存档、静态托管
  frontend/
    src/
      views/             SetupView / MeetingView / HistoryView（Vue 3 + Element Plus）
      api.js             fetch + SSE 客户端封装
  app.py                 （保留）Streamlit 旧界面
  run_cli.py             命令行入口
  run_experiment.py      批量实验：议题 × 模式 × 重复，产 raw.jsonl / summary.csv
  fill_gap.py            只补某一场失败样本，写回同一份 raw.jsonl
  analyze_experiment.py  统计报告：区间、配对差、双通道相关、轨迹形态
  meeting/
    config.py            角色库、议题预设、MeetingConfig
    prompts.py           发言者 / 观察员 / 报告三层提示词
    graph.py             LangGraph 会议图（turn → assess → route → report）
    metrics.py           分布、JS 散度、共识、位移、状态判定
    llm.py               LLM 客户端、JSON 解析与修复、用量统计
    report.py            程序化事实 + 报告生成
    decision.py          S5 决策裁定（程序化，纯函数）
    criteria.py          S4 评价准则集
    scoring.py           S4 多角色打分聚合与对照
    agenda.py            议程模板（分阶段开会）
    strategies.py        收敛模式（delphi / free_chat / vote）
    store.py             runs/ 存档与读取
  tests/                 指标、策略、议程、打分、裁定、CLI 的单测
  runs/                  每场会议的完整存档
```

## 后端 API

| 端点 | 说明 |
| --- | --- |
| `GET /api/health` | 健康检查 |
| `GET /api/meta` | 角色库、议题预设、收敛模式、议程模板、准则集、场景模板、默认参数、状态标签 |
| `POST /api/meetings/stream` | SSE 流式跑会议：`round_start → agent_speech×N → round_assessed → … → report → final → saved` |
| `GET /api/runs` | 历史运行列表 |
| `GET /api/runs/{run_id}` | 单场完整存档（含 metrics/facts/rounds/report） |

## 部署到 instabox（公网）

1. 打包并上传到服务器（机器 id 见你的 instabox 控制台）：

```bash
tar -czf meeting_deploy.tar.gz --exclude='frontend/node_modules' --exclude='runs' --exclude='*.log' --exclude='__pycache__' --exclude='.git' --exclude='frontend/.esbuild-tmp' --exclude='.pytest_cache' --exclude='.env' --exclude='pytest-cache-files-*' .
# 通过 instabox API 的 files/upload-url 拿带签名 PUT URL，然后：
curl.exe -X PUT -H "Content-Type: application/octet-stream" --data-binary "@meeting_deploy.tar.gz" <url>
```

2. 服务器上解压、建 venv、装依赖：

```bash
tar -xzf meeting_deploy.tar.gz -C /data/workspace/meeting_demo
cd /data/workspace/meeting_demo
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
```

3. 注册成 systemd 服务（**必须**，否则机器重启后服务不会自动起来）：

```bash
sudo tee /etc/systemd/system/meeting-demo.service > /dev/null <<'EOF'
[Unit]
Description=Meeting Demo (FastAPI + Vue)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=user
WorkingDirectory=/data/workspace/meeting_demo
ExecStart=/data/workspace/meeting_demo/venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5
StandardOutput=append:/data/workspace/meeting_demo/backend_uvicorn.log
StandardError=append:/data/workspace/meeting_demo/backend_uvicorn.log

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now meeting-demo
systemctl is-active meeting-demo          # active
curl -s http://127.0.0.1:8000/api/health  # {"status":"ok"}
```

> **踩坑**：一开始用 `nohup ... &` 启动，机器被平台重启后进程就没了，公网 502。
> instabox 的容器虽然跑 systemd，但不会帮你恢复手动启动的进程，必须 `systemctl enable`。

发布端口：

```bash
# 在 instabox 控制台 / API 把端口 8000 发布为公网：
# POST /v1/machines/{id}/ports {"port":8000,"name":"meeting-app"}
# → 得到 https://8000-<machine-id>.instabox.tech
```

4. 说明：instabox 空闲约 30 分钟会自动暂停，访问公网 URL 会自动唤醒；单次运行有最大时长限制（免费计划 **120 分钟**），长会话需留意。

### 保活与自动重启

instabox 的两个限制会让 demo 隔一段时间就不可用：

| 限制 | 值 | 后果 |
| --- | --- | --- |
| `autoSuspendAfterSeconds` | 1800（30 分钟） | 没人访问就自动暂停 |
| `maxRunMinutes` | 120（2 小时） | 到点强制停止 |

对策是在一台常驻机器（Azure 学生机 `20.2.113.202`）上跑 keeper：

- **保活**：每 20 分钟打一次公网 URL，避开自动暂停
- **主动重启**：运行到 110 分钟时 stop→start，抢在平台 120 分钟强停之前
- **机器自愈**：发现 suspended 就 resume、stopped 就 start
- **服务自愈**：每 3 分钟探一次 `/api/health`，连续 2 次失败就进容器重启服务

守护机器 B 的实例在 `~/instabox-keeper-b/`（PM2 名 `instabox-guard-b`），守护机器 A 的是 `~/instabox-keeper/`（`instabox-guard`），两者完全独立。

```bash
pm2 list                       # 看两个 guard
pm2 logs instabox-guard-b      # 看日志
cd ~/instabox-keeper-b && ./start-guard.sh   # 改配置后重载
```

> **踩坑**：重启阈值一开始按 `maxRunMinutes=480` 配成 27000 秒，但实际是 120 分钟，
> 导致 keeper 的重启逻辑从未触发过——机器每次都是被平台强停，keeper 只是在事后把它拉回来。
> 已改为 6600 秒（110 分钟）+ 900 秒冷却。

#### 为什么要「服务自愈」

「机器 running」不等于「服务可用」。2026-11-30 就出过一次：keeper 在 11:14 按 110 分钟
阈值重启了机器，但当时服务是用 `nohup` 起的，重启后进程消失，端口后面空无一物。
机器状态一直是 `running`，公网却持续 502，**挂了近一小时才被发现**。

两层防护：

| 层 | 解决什么 | 手段 |
| --- | --- | --- |
| systemd | 容器重启后进程消失 | `Restart=always` + `enable`，开机自动拉起 |
| keeper 服务自愈 | 进程在但服务崩了（OOM、端口冲突、配置写错） | 探活失败 → 进容器 `systemctl restart` |

服务自愈的节奏是**独立于保活**的：

```python
KEEPALIVE_INTERVAL = 1200  # 20 分钟，对抗"30 分钟自动暂停"
HEALTH_INTERVAL    = 180   # 3 分钟，对抗"服务已经挂了"
HEALTH_FAIL_STREAK = 2     # 连续 2 次失败才动手（避免瞬时抖动误重启）
```

> **踩坑**：第一版把健康检查塞进保活循环里，结果要连续失败 2 次 × 1200 秒 = **40 分钟**
> 才能发现服务挂了，跟没有自愈差不多。服务故障是分钟级的，必须用独立节奏。

关键环境变量：

| 变量 | 机器 A | 机器 B |
| --- | --- | --- |
| `IB_SERVICE_NAME` | `reader` | `meeting-demo` |
| `IB_HEALTH_URL` | `https://novel.xiesy.me/api/health` | `https://8000-….instabox.tech/api/health` |
| `IB_SERVICE_RESTART_CMD` | `pm2 restart reader-worker --update-env` | 留空，走默认 `systemctl restart` |
| `IB_SERVICE_HEALTH_OK` | `"status":"online"` | `active` |

> **踩坑**：机器 A 有两个 PM2 进程（reader-worker、source-sync），最初写的是
> `pm2 restart all`，会把正常的那个也一起重启。改用 `IB_SERVICE_RESTART_CMD`
> 精确指定进程名。

实测记录（机器 B，人为 `systemctl stop meeting-demo`）：

```
20:32:17  健康·连续失败 1/2 次
20:35:18  健康·连续失败 2/2 次 —— 执行修复：meeting-demo
20:35:24  服务自愈·执行 -> stdout='active' exit=0
20:35:24  健康·=== 服务修复完成（累计 1 次）===
```

从服务挂掉到自动恢复约 3 分钟（受 180 秒检查间隔影响）。

### 自定义域名（meeting.xiesy.me）

instabox 网关会校验 Host 头，非 `*.instabox.tech` 的请求一律返回 404，因此**不能直接把 CNAME 指向 instabox**。改用 Cloudflare Worker 反向代理：

- Worker `meeting-demo`（账号 `6c0b4246c33cf4c0238940a4384f1ad8`）把请求转发到 `https://8000-agq7gmgeagusrlgcltzbdhclj4.instabox.tech`，并把 Host 头改写为源站域名。
- 绑定自定义域名 `meeting.xiesy.me`（zone `xiesy.me`）后，Cloudflare 自动签发证书。
- 本地源码：`D:\DSH_work\cf-mcp-proxy\worker-meeting.js`。

Worker 的两个关键处理：

| 问题 | 处理 |
| --- | --- |
| 网关校验 Host | `headers.set('host', ORIGIN_HOST)` |
| SSE 被缓冲 | 剔除 `content-encoding`/`content-length`（fetch 已解压）；`text/event-stream` 额外设 `cache-control: no-cache, no-transform` |

验证命令：

```bash
curl https://meeting.xiesy.me/__proxy_health     # {"ok":true,...}
curl https://meeting.xiesy.me/api/health         # {"status":"ok"}
curl -N -X POST -H "Content-Type: application/json" \
  -d '{"topic":"...","agent_ids":["market","finance","risk"],"options_config":{"max_rounds":1}}' \
  https://meeting.xiesy.me/api/meetings/stream   # SSE 逐条到达
```

> 注：本地机器若开着 Clash 类代理（fake-ip 模式，DNS 返回 198.18.x.x），访问该域名会绕道境外，测速偏慢属本地网络问题；从服务器侧实测首页 0.9s、JS 1.6s。

## 实测样例

**价格战议题（3 角色，开场 + 3 轮）**：

| 指标 | 值 |
| --- | --- |
| 状态 | 达到轮数上限（非自然收敛） |
| 综合共识 | 0.7906（分布 0.9921 / 裁判 0.63） |
| 群体最支持 | 小幅降价 5%~10%，51.3% |
| 未解决异议 | 3 条（均为条件异议） |
| Token | 52,975 |

**AI 预算议题**（3 角色，开场 + 3 轮）：

| 指标 | 值 |
| --- | --- |
| 状态 | 达到轮数上限 |
| 综合共识 | 0.7795（分布 0.98 / 裁判 0.62） |
| 群体最支持 | 投入 10%~15%，小步验证，60% |
| 未解决异议 | 3 条 |
| 偏题次数 | 0 |

**AI 预算议题（把上限放宽到 8 轮）**：

| 指标 | 值 |
| --- | --- |
| 状态 | 已收敛（第 4 轮触发，实际未跑满） |
| 综合共识 | 0.8448（分布 0.99 / 裁判 0.72） |
| 群体最支持 | 投入 10%~15%，小步验证，78.7% |
| 未解决异议 | 3 条（撞单签字是否设逾期自动通过等执行条款） |
| Token | 68,966 |

**四天工作制议题**（3 角色，上限 12 轮，实际第 5 轮收敛）：

| 指标 | 值 |
| --- | --- |
| 状态 | 已收敛（第 5 轮） |
| 综合共识 | 0.8822（分布 1.00 / 裁判 0.78） |
| 群体最支持 | 按团队试点后再定，74.7% |
| 未解决异议 | 3 条（远程基线、触发阈值 15% vs 20%、回退签发权） |
| Token | 84,384 |

**价格战议题（把上限放宽到 12 轮）**：

| 指标 | 值 |
| --- | --- |
| 状态 | 已收敛（第 3 轮触发，实际未跑满） |
| 综合共识 | 0.8240（分布 1.00 / 裁判 0.74） |
| 群体最支持 | 小幅降价 5%~10%，80.7% |
| 未解决异议 | 3 条（降价幅度与触发条件） |
| Token | 59,039 |

价格战这场很能说明设计意图：三个 Agent 在「不要全线降 20%」上高度一致，分布共识接近 1；但裁判共识只有 0.63，因为「先做哪一臂、未售库存怎么补差」始终没谈拢。系统没有把 0.79 包装成成功，报告结论写的是「部分收敛」。

AI 预算这场在 3 轮上限下停在 0.7795——离 0.78 只差一点，但判定仍是「达到轮数上限」而不是「收敛」。这是刻意保留的严格性：阈值边缘不允许四舍五入成共识。

同一议题把轮数上限放宽到 8 轮后，第 1 轮各方从「方向一致、条件对立」转为接受同一套「分档释放 + 90 天验证」框架，共识从 0.69 → 0.77 → 0.78 → 0.83 → 0.84，第 4 轮同时满足「≥0.78 且最近两轮 movement ≤0.12」而判为已收敛。说明**轮数不足会把「本来能收敛」的会议误判成没谈拢**；但收敛不等于条款谈定，3 条执行层异议仍被完整保留，报告写的是「低置信度的部分收敛」。

四天工作制这场则是自然收敛的正面例子：上限给到 12 轮，第 5 轮就同时满足阈值与稳定性，其后不再消耗轮次。三方从「两个极端选项」走到「按团队试点 8~12 周」，回退签发权、阈值分级都有实质让步，但阈值数字（15% vs 20%）仍未对齐，3 条异议照常保留。

价格战是「给足轮数后由 max_rounds 变 converged」的最直接证据：同样是 3 个角色，3 轮上限时停在 0.7906 判「达到轮数上限」，12 轮上限时第 3 轮就满足「≥0.78 且最近两轮 movement ≤0.12」，判「已收敛」0.8240。三个议题（价格战第 3 轮、AI 预算第 4 轮、四天工作制第 5 轮）在 8~12 轮上限下全部自然收敛，且都在 6 轮内触发，没有一个跑满上限。

这也提示：单场 3 轮只适合快速演示，做实验至少给到 8 轮，复杂议题可以直接放到 12~20 轮，让系统自己提前结束。

## 实验建议

1. **反馈 A/B**：`feedback=distribution` vs `none`，比较收敛轮数、最终共识、异议数量，检验 JEV 式占比反馈是否真的加速收敛。
2. **角色数**：3 / 4 / 5 人，观察人数增加对共识与 token 成本的影响。
3. **阈值敏感性**：0.70 / 0.78 / 0.85 下 `converged` 与 `max_rounds` 的比例。
4. **温度**：0.3 / 0.7 / 1.0 对观点多样性与角色一致性的影响。
5. **重复运行**：同一配置跑 3~5 次，报告共识的均值与方差，避免单场结论。

## 局限

- 共识裁判仍是 LLM 打分，存在位置/措辞偏好；目前用低温度与结构化字段降低方差，但没有人工标注校准。
- Agent 自报的概率分布未经过校准，只能作为相对权重使用。
- 角色一致性目前由观察员主观评分，尚未做独立的 persona 分类器验证。
- 单场成本约 2~5 万 token，轮数与角色数不能无限加。
- 议题、角色、方案均为中文语境下的预设，跨领域泛化未验证。

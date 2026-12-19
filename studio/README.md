# WayPoint 与 TicketDesk

两个独立的业务场景，共用Vue 3、TypeScript、FastAPI、SQLite和本机模型加载代码。行程助手使用虚构的澄湾片区。工单台使用虚构商店的知识库和人工编写的问法。全程可在本机处理，运行时无需调用付费接口。

| 入口 | 能现场验证什么 | 关键代码 |
| --- | --- | --- |
| `/#/travel` | 雨天、降预算、锁定景点后能否得到可行路线 | [意图和打分](waypoint/intent.py) · [求解与复核](waypoint/solver.py) · [前端](ui/src/Waypoint.vue) |
| `/#/desk` | 引文来自哪里，何时转人工，纠错有没有记录 | [分类与检索](desk/engine.py) · [事务](persistence.py) · [前端](ui/src/TicketDesk.vue) |

## 从源码启动

复测环境为Windows x64、Python 3.12和Node.js 24。以下命令从仓库根目录运行。建议使用新虚拟环境。依赖清单位于[requirements.txt](requirements.txt)，前端以锁文件安装。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r studio/requirements.txt
.\.venv\Scripts\python.exe -m pip install "llama-cpp-python==0.3.19" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --only-binary=llama-cpp-python
.\.venv\Scripts\python.exe -m studio.download_models
npm --prefix studio/ui ci
npm --prefix studio/ui run build
.\.venv\Scripts\python.exe -m studio --open travel
```

默认使用 `http://127.0.0.1:8735/`。顶部可以切换两个项目。端口被占用时加 `--port 0`。退出用 Ctrl+C。SQLite数据保存在 `studio/.local/studio.sqlite`，可通过 `--db` 指定独立文件。模型目录由 `STUDIO_MODELS` 指定，默认为 `studio/models`。

下载器获取[Qwen3-0.6B Q8](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF)和[中文BGE量化模型](https://huggingface.co/Xenova/bge-small-zh-v1.5)，固定版本并核对文件大小与SHA-256。下载量约664 MB。原始向量模型见[BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)。CPU推理依赖使用[官方Python绑定](https://llama-cpp-python.readthedocs.io/en/latest/)。没有模型文件也能运行规则、标签和词频检索。界面列出当次实际使用的方法，完整离线评测需要两个模型。

## 01　行程规划

```mermaid
flowchart LR
  U[中文请求和表单] --> Q[Qwen3 结构化偏好]
  U --> R[核对时间和硬约束]
  Q --> B[BGE 与主题排序]
  R --> D[时间窗动态规划]
  B --> D
  D --> V[独立回放验算]
  V --> H[SQLite 保存父子版本]
  H --> UI[路线与费用对比]
```

1. 输入“带孩子体验科学，步调轻松，必去星空剧场”。保留初始时间09:30、270分钟、预算120元。它会从南门出发，按开放时段游览，预留返程。
2. 在上一版输入“下雨了，预算改成50元，保留星空剧场”。比较花费与停留，检查必去点仍在，室外步行时间依旧计入。
3. 输入“预算改成30元，必去青瓷工坊”。系统列出必去点总价和差额，可回到上一版。开启“查看决策依据”可查看每个候选点的语义分、主题与权重。

**为什么让模型选偏好，而由程序算路线？** 模型返回限定枚举的主题与节奏。明确给出的时长、预算、室内要求、必去与跳过由解析器和表单核验。BGE用512维向量匹配地点。主题匹配、语义名次、明确提到的地点共同决定固定分数。求解器在可行路线中最大化总分，再比较返程时刻和花费。

状态 `(visited, last)` 只保留最早离开时刻。固定访问集合后费用与得分相同，允许等到开门，因而较早到达可覆盖较晚到达的后续选择。复杂度为 `O(n²·2ⁿ)` 时间、`O(n·2ⁿ)` 空间，适合本例10个点。回放阶段重新核对开闭馆、游览时长、预算和往返。地图距离使用模拟平面距离乘1.22，服务对象为这一片区的演示数据。

前端用 `POST /api/journeys` 读取SSE事件。`stage` 更新步骤，`result` 返回本次不可变版本，`failure` 显示输入错误。`parent` 指向旧版本。所有约束随请求显式提交，避免依赖模型记住先前会话。模型用单个加锁的推理上下文，适合局域单用户演示。

## 02　客服工单

```mermaid
flowchart LR
  T[模拟工单] --> P[常见标识替换]
  P --> C[字符 TF-IDF 与逻辑回归]
  P --> B[BGE 语义召回]
  C --> F[倒数排名融合]
  B --> F
  F --> G{能否给出依据}
  G -->|证据充分| K[引用原文与知识编号]
  G -->|风险或歧义| M[转人工]
  K --> A[人工核对与纠错]
  M --> A
  A --> S[版本校验与审计记录]
```

- 用“配送地址”试普通咨询。首选是 `SHIP-02`，草稿直接取自[知识库](desk/knowledge.py)。点不同候选可改责任团队和依据，最终指向一条已知知识。
- 用“重复付款”“多个问题”和“超出知识库”测试拦截。敏感事项、多个主题、分类与知识冲突、文字或语义证据不足时交给人工。页面只生成内部参考，不接外部客服系统。
- 同一个工单在两个标签页中打开，分别保存。服务端在同一事务内按当前版本更新、写复核日志。已有并发更新时返回HTTP 409。导出字段排除了原始正文和自由备注。

分类器学习6个团队的90条示例。倒数排名融合把词频和语义的名次相加，分类器输出用于轻量加权。27条验证样例用于阈值网格搜索，错给一条草稿扣5分，给出一条正确草稿加1分。数字是本演示对错答成本的设定。词频方案和混合方案分别选择阈值。回复直接摘录知识条目，适合要求可追溯的固定流程。

## 复现实验

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s studio/tests
npm --prefix studio/ui test
.\.venv\Scripts\python.exe -m studio.evaluate
```

[逐条评测记录](reports/evaluation.json)包含每条测试问题、参考答案、前三条候选、是否给草稿及原因。语料为[训练集](desk/train.tsv)、[验证集](desk/validation.tsv)和[测试集](desk/test.tsv)。三份集合按文本去重。同一知识条目会有不同问法。测试数据规模较小，指标用于分析取舍。

| 评测项 | 词频与分类先验 | 加入语义检索与融合 |
| --- | ---: | ---: |
| 36条库内问题的首条命中 | 34 | 33 |
| 36条库内问题的前三条命中 | 36 | 36 |
| 48条工单中给出草稿 | 7 | 20 |
| 草稿引用与标注一致 | 7/7 | 20/20 |
| 12条库外问题中转人工 | 12 | 12 |

分类器在36条库内问题上正确分流32条，宏平均F1为0.8878。加入语义检索后，首条推荐少命中1次，草稿覆盖率从14.58%提高到41.67%。覆盖率差异包含阈值选择的影响。保留前三条和人工纠正入口，是因为首选仍可能出错。

行程主题识别的14条示例中，规则命中9条，Qwen单独命中8条，组合后命中13条。组合方法将“刻印明信片”错分成亲子，实际标注为手作。下一轮可增加近义表达，另收集一批未参与开发的新问题。路线优化另用36组五地点样例和完整排列交叉验证。

## 本机响应与并发复核

从仓库根目录运行。脚本用临时SQLite数据库和系统分配的本地端口，每个模式启动一个独立服务，测试后关闭。需要两个本机模型。计时从发起HTTP POST开始，到读完JSON或SSE响应为止，包含本机连接、检索或求解与写入，不含启动和浏览器渲染。

```powershell
.\.venv\Scripts\python.exe tools/benchmark_studio.py
```

以下为Windows x64、Intel Core i7-14650HX、Python 3.12.10、CPU推理的两次实测。每个接口先预热1次，按[评测记录](reports/evaluation.json)中的顺序逐条提交，再按相同顺序重复一次。单位为毫秒。

| 本机配置 | 每轮请求数 | 新输入中位数（两次） | 相同输入第二轮中位数（两次） |
| --- | ---: | ---: | ---: |
| 行程 · 规则、BGE及Qwen3 | 14 | 623.91 / 619.04 | 30.81 / 30.91 |
| 行程 · 规则及BGE | 14 | 30.53 / 30.49 | 30.70 / 30.84 |
| 工单 · 混合检索 | 48 | 30.90 / 30.72 | 31.10 / 30.72 |

相同的行程文本可以复用意图与向量缓存。时间窗求解和数据库写入仍会执行。工单的分类和知识排序也每次执行。两次测试中，四个请求同时复核同一工单版本，均为一个200、三个409，只有一条审计记录。

[复测脚本](../tools/benchmark_studio.py) · [逐次耗时、样本数与状态码](../docs/local-http.json)

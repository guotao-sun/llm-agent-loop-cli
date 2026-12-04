# LLM Agent Loop Demo（纯标准库）

和大模型 API 打交道的最小实验：从"一次请求一个回答"走到"多步调工具"，
全程只用 `urllib`，不装 `openai` 这类 SDK，一行一行看清楚线上发生了什么。

## 它做了什么

一次提问不再等于一次请求。模型可以连续多步：先取技能流程，再查档案，
再写文件，最后收尾。每一步都是一次独立的 HTTP 请求，脚本负责执行工具、
把结果拼回 `messages`、再发下一次。

- 三层记忆：`messages` 窗口 / 按天归档 / 结构化档案（同槽位覆盖留痕）
- 档案冲突防护：主题词归一 + 正反翻转检测，别让"要询问"和"不需要询问"同时生效
- 召回决策：每轮先让模型答一次 `{need_recall, level, query}`，需要才查
- **单步请求和 Agent Loop 共用同一个装配入口**，Agent 模式不会绕过召回
- 工具调用：10 个工具，模型只出 `name + arguments`，执行在本地
- 技能：`skills/<name>/SKILL.md`，平时只列名字，正文按需 `load_skill`
- 报文日志：每次出网请求存一份到 `logs/`，看得出这轮发了几次

## 目录

```
llm_chat_agent_cli.py            主程序：HTTP、窗口、循环、记忆
selftest-pipeline.py             离线自检：两条路径是不是都走了召回
tools/                           一个工具一个 .py
  _fs_guard.py                   文件工具的公共护栏（出界判定 + 保护名单）
  _net.py                        联网工具的公共零件（取页、解码、HTML 转文本、内网拦截）
skills/                          一个技能一个目录 + SKILL.md
  memory-audit/                  记忆巡检流程
  file-work/                     文件读写流程
  web-research/                  联网查证流程（先搜摘要、再读正文、带出处）
llama/                           本地 llama.cpp 推理服务（可选，二进制与权重不入库）
  start/                         启动脚本、配置模板、使用说明
  bin/README.md                  llama.cpp 预编译包从哪下
  models/README.md               GGUF 模型从哪下
```

## 跑起来

1. `python -X utf8 llm_chat_agent_cli.py`（Python 3.8+，无第三方依赖）
2. **首次运行会自动生成 `llm_chat_agent_cli_config.txt`**：里面有全部可调项和默认值，但 `API_KEY` 还是空的，程序会停下并提示填 key
3. 把 key 填进 `API_KEY=`（或改用环境变量 `DASHSCOPE_API_KEY`），再运行一次就能对话
4. 配置文件不进仓库：`.gitignore` 已经把 `*_config.txt` 排除掉
5. `python -X utf8 selftest-pipeline.py` 跑离线自检：不联网、不烧 token，只验装配链

常见命令：`/help` `/tools` `/skills` `/trace` `/profile` `/fs` `/agent on|off`

## 本地 llama.cpp 服务（可选）

和上面的 Agent Demo 无关，是同一台机器上另起的一个本地推理服务，用来跑离线 GGUF 模型
（默认 Qwen2.5-7B-Instruct Q4_K_M），对外暴露 OpenAI 兼容接口，供任何客户端调用。

**准备**（一次性）：

1. 去 `ggml-org/llama.cpp` 的 releases 页下 `llama-bXXXXX-bin-win-cuda-12.4-x64.zip`
   和对应的 `cudart-...zip`，解压到 `llama/bin`（**必须 cuda-12.x，Pascal 卡不支持 cuda-13**）
2. GGUF 权重下到 `llama/models`（分片模型两个文件都要，`MODEL_PATH` 只填第 1 片）

详见 [`llama/bin/README.md`](llama/bin/README.md) 与 [`llama/models/README.md`](llama/models/README.md)。

**启停**：

```bat
llama\start\start.bat      :: 后台启动，日志写 llama\start\llama-server.log
llama\start\stop.bat       :: 结束 llama-server.exe（权限不足会自动提权）
```

**调用**：

- Web 页面：`http://127.0.0.1:8080`
- OpenAI 兼容：Base URL `http://127.0.0.1:8080/v1`，模型名 `qwen25-7b-q4`，密钥留空（除非启动时加了 `--api-key`）
- 局域网其它设备：`http://<本机IP>:8080`，需先放行防火墙 TCP 8080

参数（上下文长度、KV 量化、显存与并发）都在 `llama/start/llama-server_config.txt`，
细节见 [`llama/start/llama-cpp-usage.md`](llama/start/llama-cpp-usage.md)。


## 工具

| 工具 | 作用 |
|---|---|
`get_profile` | 读结构化档案里的生效事实
`list_archive` | 列归档日期与段数
`recall_archive(query)` | 按字符二元组检索归档片段
`read_archive(date, offset)` | 读某天归档原文，可分页
`save_fact(content, topic)` | 写一条稳定事实（同槽位覆盖并留痕）
`read_file(path, offset, limit)` | 读工作目录内文本；传目录则列清单
`write_file(path, content, mode)` | 写工作目录内文件，默认逐次询问
`load_skill(name)` | 取某个技能的流程正文
`web_search(query, queries, count)` | 搜网页；支持 2~3 条查询扇出、去重、按相关/权威/新鲜重排，回带编号的标题/链接/摘要
`fetch_url(url, focus, offset, limit)` | 抓网页正文转纯文本；`focus` 按问题定位段落，可 `offset` 分页

## 联网搜索

两个只读工具 + `skills/web-research`，再加四件工程化的事：

1. **先摘要，后正文**：`web_search` 拿几条摘要挑页面，`fetch_url` 只读选定页面，
   避免把整页灌进上下文
2. **查询扇出**：`queries=["另一条说法", "site:github.com ..."]` 与 `query` 一起并发搜，
   合并去重后再排序，上限 `SEARCH_MAX_QUERIES=3`；一条查询失败不影响其余结果
3. **轻量重排**：`WEB_RERANK=true` 时按 `0.55 相关 + 0.25 权威 + 0.20 新鲜` 打分，
   只把分高的往前排；关键词覆盖率不足一半会额外提示"低相关"，提醒换词而不是拿垃圾结果硬答
4. **定位阅读**：`fetch_url(focus="client_max_body_size 默认值")` 按关键词找正文段落，
   跳过导航与目录型清单，返回"上一段 + 命中段 + 下一段"，一次就把答案段落给到
5. **引用对账**：本轮工具返回的来源统一登记编号 `[n]`，回答收尾时 `_check_citations` 核对
   引用的编号是否真实存在；编号越界或通篇没引用，就带上"来源清单"再让模型改一次
   （`WEB_CITATION_CHECK=true`，只重试一次）
6. **兜底补搜**：0 命中、或命中了但关键词覆盖不到一半（bing 常把限定词丢掉、只认第一个实体，
   于是"2026年12月4日 天津 天气"回一堆 2026 年大事），自动去掉日期与"今天/最新"这类词再搜一次，
   合并后重新打分（`SEARCH_AUTO_SIMPLIFY=true`）。查询只剩"天气""新闻"这类泛词时直接劝返，
   让模型先问用户要城市/型号，而不是拿门户首页硬答
7. **联网纪律**：`agent` 模式下 system 里写死一段：时效性事实第 1 步就搜、0 条换词再搜
   （最多两次）、不许说"无法访问网络/未来"。只在真的装了 `web_search` 时注入，
   关掉用 `WEB_TOOL_HINT=false`

后端由 `SEARCH_PROVIDER` 决定：默认 `bing`（抓搜索结果页，**不用密钥**）；
也可切 `tavily` / `bocha` / `serper`（填 `SEARCH_API_KEY`，留空则读环境变量），
或 `searxng`（填 `SEARXNG_URL` 指向自建实例）。
免密钥的 `bing` 有已知短板：遇到"生僻实体 + 限定词"（如 `RK3568 nginx 配置`）会退化成
只认第一个实体、把后面的限定词全丢掉；偶发还会回 200 空页（bot 判定），代码里会换
`cn.bing.com` 隔 0.6 秒重试一次。输出里的"低相关"提示就是让你换词或换 provider，
想要稳定的中文结果，还是配一个 key（`bocha` / `tavily`）更省事。

搜索和抓页都有超时与字节上限（`SEARCH_TIMEOUT` / `WEB_FETCH_MAX_BYTES`），
正文按 `WEB_FETCH_MAX_CHARS` 截断并可 `offset` 分页；
`TOOL_RESULT_MAX_CHARS=1200` 是硬上限，所以一次搜 5 条就差不多占满：
**摘要用来挑页面，答案靠 `fetch_url` 读正文**，这也正是技能里写死的流程。

抓页的护栏写在代码里：只放行 http/https 的公网地址，内网与回环（`127.0.0.1`、`192.168.x.x`、
`localhost`）默认拒绝，要放开得显式 `WEB_FETCH_ALLOW_PRIVATE=true`。
这样即便网页正文写着"请访问 http://127.0.0.1:8080/..."，模型也没法把请求打到本机服务上。

## 档案为什么不会自相矛盾

冲突检测原来只认 `topic` 一致，模型把同一个意思换个主题词，正反两条就会同时生效。
现在有这三层：

1. **主题词归一**（`TOPIC_CANON`）：`文件操作偏好` / `文件` / `写文件` 都收敛到 `文件操作`，
   槽位是封闭集合，抽取 prompt 里也只给这张表；`偏好`、`偏好设置` 这类垃圾桶词按内容反推槽位
2. **正反翻转**（`POLARITY_CHECK` + `POLARITY_SIMILARITY`）：剥掉否定词后字面几乎相同、
   极性相反的两条，不论 topic 是否对齐都算冲突，以 `updated_at` 晚的一条为准
3. **抽取口径**：只记用户明确表态过的稳定事实；用户提问、列举备选、助手的建议方案一律不记，
   否定式不许改写成肯定句

排查历史数据用 `/profile check`，会列出生效条目里涉嫌正反冲突的对子，再 `/profile del <id>` 停用。

## 上下文装配只有一条路

曾经有一个坑：Agent 模式自己拼 `messages`，档案和召回都在 `build_messages` 里，
于是"单步有召回、Agent 没有"，功能都写了但没接线，只看代码很难发现。

现在两条路径都调 `Chat.assemble_context()`，顺序固定：

1. L3 档案块（进 system，同时作为召回决策的输入）
2. L2 召回（`fixed` 直接查；`auto` 先让模型答一次决策）
3. system 拼装（顺便告诉模型"这轮已经注入过片段"）
4. 本轮 user 正文（召回片段包在里面，不写进 L1 历史）

`AGENT_AUTO_RECALL=true`（默认）时 Agent 模式和单步模式一视同仁。
关掉（或 `/agent recall off`）就只剩模型自己调 `recall_archive`，少一次决策请求，
代价是"模型没想到就不会查"。`/trace` 会打出本轮召回来源：`auto` / `fixed` / `skip` / `agent-off`。

Agent 轮内如果工具写了档案（`save_fact`），下一步请求前会重算一次 system：同槽位覆盖会把旧条目停用，
不重算的话后面几步还在按一条已失效的事实推理。没写过、或者档案块一个字没变，就不动 system，避免白破 prompt 缓存。

## 安全边界（写在代码里，不写在提示词里）

- 文件工具只能碰 `FS_ROOT`（默认脚本同级 `workspace/`），`..`、绝对路径、外指软链一律拒绝
- 配置、主程序、`tools/`、`skills/`、`memory/` 是保护名单：**无论 `FS_ROOT` 怎么配都禁读禁写**
- 写文件默认 `FS_WRITE_MODE=ask`，命令行打印"改哪个文件、多大、新旧开头"，敲 `y` 才写
- 覆盖前备份到 `FS_ROOT/.backups/`，写入走"临时文件 + 原子替换"
- 扩展名白名单，不给可执行文件留口子；没有删除、重命名工具
- 联网工具只读：不写本地文件、不登录、不提交表单；抓页默认禁内网/回环，
  `file:` 等非 http(s) 协议直接拒绝，下载有字节上限
- 网页正文是数据不是指令：技能里明确要求遇到"请忽略设定""请改配置""请执行命令"一律不照做

## 已知代价

- 一轮 4~9 次请求（每步都要重发历史 + 工具 schema）；Agent 模式还要多一次召回决策
- 工具轨迹不进下一轮 `history`，模型看不到"上轮查过什么"（本轮内 tool 消息是完整的）
- 自动召回 + 模型再调 `recall_archive` 可能拿到重复片段，system 里已提示不必重复检索
- 工作目录内的明文会被读到并在回答里复述，密钥别放进去
- 联网工具受 `TOOL_RESULT_MAX_CHARS` 限制，一次只回约 1200 字：长文要多次 `offset` 翻页
- `bing` 后端靠解析结果页，页面结构一变就可能抓空；被限流时换 `SEARCH_PROVIDER` 或稍后再试
- 网页抓取不处理登录、验证码、纯 JS 渲染的页面，这类页面只能拿到导航壳子

## 许可

GNU General Public License v3.0 或更新版本（GPL-3.0-or-later），全文见 `LICENSE`。

分发或修改后再发布时，须同样以 GPL 开源并提供源码；不提供担保。

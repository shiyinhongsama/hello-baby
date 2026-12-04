# 宝宝巴适 · 孕期助手（公开脱敏版）

> ⚠️ **这是脱敏后的公开版本**：所有姓名、日期、地址、机构、医保信息均为**虚构示例**，
> 不对应任何真实个人。仓库里不包含任何 API Key、凭据、对话记录或医疗报告。
> 真实运行请自行填入 `~/.hermes/profiles/yunqi/.env`，该文件不在版本控制内。

基于 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 的孕婴助手，接入飞书群。
设计文档见 [DESIGN.md](DESIGN.md)，助手操作规程见 [AGENTS.md](AGENTS.md)。

> 📚 **配套资料说明**：本项目另配套一批电子书与资料，供模型检索与阅读。因版权与授权限制，相关原文未随仓库公开；如需了解资料清单、整理方式或授权获取渠道，可联系作者。

## 它是什么

一个跑在飞书群里的孕期助手，服务爸爸和宝妈两位：

- **有出处的知识**：医学与政策条目按 A/B/C 分级，每条写明来源、日期、复核期；数字必须能在来源里逐字找到
- **分层取材**：产检时点、用药、剂量、政策查 A 级条目；"这正常吗""为什么会这样""生活上怎么办"用 B 级参考书和课程解释
- **确定性计算**：孕周、预产期、里程碑倒计时由 `scripts/pregnancy_week.py` 算，模型只读不算
- **持续跟踪**：把宝妈说过的每一个事实写进档案（`profile/`），推测单独放 `profile/observations/`
- **定时关怀**：早安（含天气）、晚间打卡、周报、情绪关注、睡前提醒（配图）、凌晨知识整理
- **报告整理**：收到检查报告照片/PDF，提取指标并解释含义，只解释不判定

## 效果示例

飞书群里，爸爸替宝妈随口一问，助手按"先给依据、再给建议、最后说什么时候要问医生"来答。
左图是"这正常吗 / 生活上怎么办"类问题，引参考书原文安抚；右图是"要不要补"类问题，
拆成两问：补到什么时候引 A 级共识原文，现在还要不要补对照家庭档案，不给剂量、建议问医生。

| 睡眠建议 · 引参考书原文 | DHA 补充 · A 级共识 + 对照家庭档案 |
|---|---|
| <img src="docs/screenshots/sleep-advice.jpg" alt="宝妈睡眠上有什么建议吗 —— 助手引用参考书原文作答" width="300"> | <img src="docs/screenshots/dha-supplement.jpg" alt="现在 DHA 还需要补吗 —— 助手拆成两问，引共识并对照家庭档案" width="300"> |

## 快速开始

```bash
# 1. 安装 Hermes（Python 3.14）
bash scripts/install_hermes.sh

# 2. 初始化 profile（人格、技能、配置、启动命令）
bash setup_host.sh

# 3. 填凭据
# 飞书凭据放宿主 .env；模型 Key 放 yunqi profile 的 .env
nano ~/.hermes/.env
nano ~/.hermes/profiles/yunqi/.env

# 4. 启动
./bin/yunqi-gateway gateway run
```

飞书应用创建、建群、设置投递目标见 [docs/feishu-setup.md](docs/feishu-setup.md)。

需要后台常驻时：

```bash
./bin/yunqi-gateway gateway install
bash scripts/fix_gateway_unit.sh   # 用 drop-in 固化启动参数，且不打断无变化的运行中服务
```

实际调试中遇到的路由、视觉、审批、刷屏、锁冲突与自启动问题，都整理在
[docs/troubleshooting.md](docs/troubleshooting.md)。

## 目录

| 位置 | 作用 |
|---|---|
| `profile/` | 画像、孕周状态、里程碑、打卡、时间线（**本仓库为示例数据**） |
| `knowledge/` | A 级知识条目、来源登记簿、政策条目、参考书层索引 |
| `scripts/` | 孕周计算、每日状态、全层检索、天气、生图、无头浏览器抓取 |
| `hermes-profile/` | Hermes 人格（SOUL.md）、配置、cron 任务定义、技能模板 |
| `tests/` | 孕周计算与部署配置的回归测试 |

## 核心脚本

```bash
python scripts/pregnancy_week.py          # 孕周 / 预产期 / 里程碑
python scripts/daily_state.py             # 每日状态刷新 + 里程碑提醒
python scripts/search_kb.py 孕吐           # 一次扫完 A 级 / B 级 / OCR 三层候选
python scripts/weather.py                 # 早安问候用的天气 + 生活提醒
python scripts/night_image.py             # 睡前提醒的插图（MiniMax image-01）
python scripts/chromium_fetch.py --search "关键词"   # 无头浏览器检索
```

`scripts/search_kb.py` 依赖 `knowledge/terms.yaml` 的同义词表，把主题词扩成近义词并集——
用户说"见红"、条目写"阴道出血"，只搜原词会漏。

## 知识库治理

- 每个知识文件一个**问题**，文件头写明 `tier / status / region / sources / next_review / boundary`
- `tier`：**A** 官方机构或学会指南 · **B** 三甲医院科普或权威平台 · **C** 仅作线索，不得作依据
- `region` 非中国/上海的流程类内容只能参考，不能说成上海的流程
- 来源登记在 `knowledge/sources.yaml`，`kb_units` 反向登记知识单元
- 复核周期：政策类每月、核心指南每季度、国际专题每半年；医生新诊断或政策通告立即核验

## 定时任务

| 任务 | 时间 | 说明 |
|---|---|---|
| 每日孕周状态更新 | 00:05 | 脚本执行，没话说就静默 |
| 早安问候 | 08:00 | 带天气提醒 |
| 晚间打卡 | 20:30 | 身体 / 饮食 / 情绪三问 |
| 周报 | 周一 08:30 | 上周回顾 + 本周变化 + 待办 |
| 情绪关注 | 周日 21:00 | 一周情绪回顾 |
| 月度回顾与政策待办 | 1 日 09:00 | 回顾 + 材料准备提醒 |
| 睡前提醒 | 23:00 | 带插图，温馨治愈 |
| 凌晨知识整理与次日规划 | 00:20 | 只写文件，不投递到群 |

## 夫妻共享群会话

群里的两个人共享**同一份对话上下文**——助手记得双方说过的话，不用重复交代背景。

这个开关叫 `group_sessions_per_user`，设为 `false` 时群会话的 key 不带发言人 ID：

```
group_sessions_per_user: false   →  agent:yunqi:feishu:group:oc_xxx            （共享）
group_sessions_per_user: true    →  agent:yunqi:feishu:group:oc_xxx:ou_xxx     （各说各的）
```

⚠️ **必须写在宿主 profile 的 `~/.hermes/config.yaml`**（网关实际读的就是这个文件）。
只写在 `~/.hermes/profiles/yunqi/config.yaml` 里**不生效**——网关跑在宿主 profile 上，
读不到被服务 profile 的这项配置。

`setup_host.sh` 会幂等维护宿主配置（`group_sessions_per_user`、`thread_sessions_per_user`、
`gateway.multiplex_profiles`），重跑不会覆盖你的其他设置。改完要**重启网关**才生效。

## 测试

```bash
python3 -m unittest discover -s tests -v
```

## 安全边界（不可破）

1. 不诊断、不开药、不建议停药换药，不查剂量、不给剂量
2. 医学知识只来自已登记来源，回答时说明出处；没有就说没有
3. 不编数字、不编研究、不编"医生说"
4. 检查报告只解释指标含义，不判定"正常/异常"
5. 出现 `knowledge/medical/red-flags.md` 的情况，第一句话就是建议立即就医
6. 政策回答附来源和发布日期，并提醒以官方最新口径为准

## 隐私

- 本仓库不含任何凭据、对话记录、医疗报告或个人可识别信息
- `profile/` 是**虚构示例**；真实数据放在 `~/.hermes/profiles/yunqi/`（不在版本控制内）
- 参考书全文与受版权保护的原文不进 git
- 真实运行时 `data/` 目录含画像、报告、凭据与对话，需加密备份

## 致谢与免责

- 知识库内容来自公开的指南、政策与科普，每条都登记了来源与抓取日期
- 本项目只做知识整理与陪伴，**不能替代产检和医生**；出现危险信号请立即就医
- 参考书层仅用于解释与生活建议；产检时点、筛查方案、用药、剂量、数字、政策一律以 A 级条目为准

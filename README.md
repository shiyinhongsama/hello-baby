# 宝宝巴适 · 宿主机版

基于 Hermes Agent 的孕期助手。这个目录直接从宿主机运行，不使用 Docker。

> 迁移源在 `/home/shiyinhong/yunqi`（含完整知识库），运行目录是本目录。两者内容一致，以本目录为准。

## 两条启动命令

```bash
yunqi-gateway gateway run   # 宿主网关（飞书接入用，后台常驻）
yunqi chat                  # profile 级命令（对话、cron、状态）
```

三个命令都已装到 `~/.local/bin/`，可直接在终端使用：`hermes`（通用入口）、`yunqi`（profile 级）、`yunqi-gateway`（宿主网关）。`hermes` 由 `setup_host.sh` 生成，直连已装好的 venv 并跳过依赖自检——官方自动生成的 wrapper 依赖 PM 提交的运行环境，在本项目里会直接报错。

这个 Hermes 版本每主机只有一个入站网关，由宿主 profile 启动并多路复用服务所有 profile（含 `yunqi`）。**不要**用 `yunqi gateway run`（带 `-p yunqi`），它会被拒绝启动。

`HERMES_DISABLE_LAZY_INSTALLS=1` 已内置在三个命令里（与官方 Docker 镜像一致）：跳过启动时的依赖自检和前端构建，**不会联网重装任何东西**。

## 夫妻共享群会话

群里的爸爸和宝妈共享**同一份对话上下文**——助手记得两人说过的话，不用重复交代背景。

这个开关叫 `group_sessions_per_user`，设为 `false` 时群会话的 key 不带发言人 ID：

```
group_sessions_per_user: false   →  agent:yunqi:feishu:group:oc_xxx            （共享）
group_sessions_per_user: true    →  agent:yunqi:feishu:group:oc_xxx:ou_xxx     （各说各的）
```

⚠️ **必须写在宿主 profile 的 `~/.hermes/config.yaml`**（网关实际读的就是这个文件）。
只写在 `~/.hermes/profiles/yunqi/config.yaml` 里**不生效**——网关跑在宿主 profile 上，读不到被服务 profile 的这项配置。

`setup_host.sh` 会幂等维护宿主配置（`group_sessions_per_user`、`thread_sessions_per_user`、`gateway.multiplex_profiles`），重跑不会覆盖你的其他设置。

改完要**重启网关**才生效：

```bash
yunqi-gateway gateway run     # 或 systemctl --user restart hermes-gateway
```

## 数据保存在哪里

| 位置 | 内容 |
|---|---|
| 本目录 `profile/` | 画像、孕周状态、里程碑、打卡、周报、观察、时间线 |
| 本目录 `knowledge/` | 医学/政策知识、参考书、来源原文、检查报告 |
| `~/.hermes/profiles/yunqi/sessions/` | 对话记录 |
| `~/.hermes/profiles/yunqi/memories/` | Agent 长期记忆 |
| `~/.hermes/profiles/yunqi/cron/output/` | 定时任务输出 |
| `~/.hermes/profiles/yunqi/logs/` | 运行日志 |
| `~/.hermes/profiles/yunqi/.env` | 飞书与模型凭据 |

以上都是宿主机普通目录，重启不会清空。备份时同时保存**本项目目录**和 `~/.hermes/profiles/yunqi/`。

## 首次安装

要求：Linux、`git`、`uv`、可联网。安装脚本使用 Python 3.14 和 Hermes v0.21.6。

```bash
cd /home/shiyinhong/yunqi-host
bash scripts/install_hermes.sh
bash setup_host.sh
```

如网络需要代理，可在执行前设置：

```bash
export HTTPS_PROXY=http://127.0.0.1:7897
export HTTP_PROXY=http://127.0.0.1:7897
```

`setup_host.sh` 可重复执行：已有 `.env`、会话、记忆和 cron 记录不会被覆盖；它只负责把模板里的路径换成本机路径。

## 不配飞书也能验证

```bash
~/.hermes/hermes-agent/venv/bin/python scripts/pregnancy_week.py
~/.hermes/hermes-agent/venv/bin/python scripts/ocr_index.py lookup 海蒂 孕吐
~/.hermes/hermes-agent/venv/bin/python -m unittest discover -s tests -v
```

OCR 原始书籍默认从本目录 `data/books/` 读取，也可用 `YUNQI_BOOKS_DIR` 指定。OCR 文本检索不依赖原始书籍；渲染原页时才需要。

## 配置并启动飞书

编辑：

```bash
nano ~/.hermes/profiles/yunqi/.env
```

至少填写：

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `MINIMAX_CN_API_KEY`

前台启动并查看日志：

```bash
hermes gateway run
```

终端对话调试（不经过飞书，但仍需模型 Key）：

```bash
yunqi chat
```

飞书应用、建群和 `/set-home` 步骤见 `docs/feishu-setup.md`。

## 定时任务

任务模板已随 profile 导入（**7 个**，默认暂停）：

| 任务 | 时间 | 说明 |
|---|---|---|
| 每日孕周状态更新 | 00:05 | `no-agent` 跑脚本，没话说就静默 |
| 早安问候 | 08:00 | 带天气提醒 |
| 晚间打卡 | 20:30 | 三问，简短 |
| 周报 | 周一 08:30 | 上周回顾 + 本周变化 |
| 情绪关注 | 周日 21:00 | 一周情绪回顾 |
| 月度回顾与政策待办 | 1 日 09:00 | 回顾 + 政策材料准备 |
| **睡前提醒** | **23:00** | **带插图，温馨治愈** |

```bash
yunqi cron list --all
yunqi cron run <id>          # 手动跑一次看效果
bash scripts/setup_cron.sh --resume # 飞书接通后全部恢复
```

### 早安问候的天气提醒

任务会先跑 `python scripts/weather.py` 取当天天气，定位点自动取自 `profile/family.yaml` 的居住地（目前是上海市青浦区徐泾镇）。

- 数据源：Open-Meteo（免费、免 key）；直连优先，失败自动回退本机代理 `127.0.0.1:7897`
- 输出：温度、体感、天气、湿度、风、降水、空气质量，外加几条生活提醒
- 取不到数据时输出“天气不可用”并正常退出，**不阻塞早安问候**
- 改位置：只改 `profile/family.yaml` 的 `residence`，脚本自动跟随

```bash
python scripts/weather.py            # 按档案里的居住地
python scripts/weather.py 上海        # 指定城市
```

### 睡前提醒的插图

`python scripts/night_image.py` 用 MiniMax `image-01` 生成温馨治愈的插图，存到 `data/images/night/`。

- **当天已有图直接复用**，不会重复消耗生图额度（需要重生成用 `--force`）
- 提示词按日期轮换（夜晚、暖光、安静、治愈）
- 生图失败会输出“图片不可用…”并正常退出，任务退化为纯文字提醒
- 回复格式：第一行 `MEDIA:<路径>`，空一行再写文字；cron 投递会自动把 `MEDIA:` 剥离并上传图片

```bash
python scripts/night_image.py
python scripts/night_image.py --force
```

## 更新与维护

- 改预产期：编辑 `profile/mom.yaml`，运行 `~/.hermes/hermes-agent/venv/bin/python scripts/pregnancy_week.py --write`。
- 完成里程碑：在 `profile/milestones.yaml` 填 `done: 日期`。
- 更新助手技能或配置模板后：重跑 `bash setup_host.sh`。
- 本地和云端 gateway 不要同时运行。

## 备份示例

```bash
tar czf "yunqi-host-$(date +%Y%m%d-%H%M%S).tar.gz" \
  -C /home/shiyinhong yunqi-host \
  -C "$HOME/.hermes/profiles" yunqi
```

备份包含敏感信息，应加密并限制访问。

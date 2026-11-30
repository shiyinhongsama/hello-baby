# 飞书接入与运维排查

本文基于 Hermes Agent v0.21.6 的实际接入与调试记录，重点是多路复用、模型凭据位置、图片处理、群聊噪音和 systemd 自启动。页面中的 ID 均为占位符。

## 一、最短接入路径

### 1. 安装与初始化

```bash
bash scripts/install_hermes.sh
bash setup_host.sh
```

脚本会准备项目配置、技能、人格、profile 级命令，并维护宿主网关配置。

### 2. 优先使用扫码向导

在可交互的本地终端运行：

```bash
hermes gateway setup
```

不要带 `-p yunqi`。向导会把凭据写到宿主 `~/.hermes/.env`。

1. 平台选择 **Feishu / Lark**。
2. 优先选 **Scan QR code to create a new bot automatically**。手机飞书扫码确认后，会自动创建应用并写入 App ID / Secret。
3. 私信授权：家庭自用建议 **Only allow listed user IDs**。扫码向导可自动带出操作者的 open_id。这个选项只管私信，不会阻止群成员在群里使用机器人。
4. 群聊：选 **Respond only when @mentioned in groups**。项目随后会把 `FEISHU_REQUIRE_MENTION=false` 写入宿主 `.env`，让家庭群不必每次 @。
5. `Home chat ID` 可以先留空，机器人进群后再在群里发 `/set-home`。

扫码不可用时，按下文手动创建应用。

### 3. 手动创建应用的备选步骤

在 https://open.feishu.cn/app 创建企业自建应用，开启机器人能力，然后：

- 权限管理：开通 `im:message`、`im:message:send_as_bot`、`im:resource`、`im:chat`、`im:chat:readonly`、`contact:user.id:readonly`；按需增加消息表情和已读回执权限。
- 事件与回调：订阅方式选**长连接**，添加 `im.message.receive_v1`，按需添加机器人入群、表情和已读事件。
- 版本管理与发布：创建并发布版本。**未发布或开发中的版本无法可靠进群。**

把 App ID / Secret 填进 `~/.hermes/.env`：

```bash
FEISHU_APP_ID=cli_xxxxxxxx
FEISHU_APP_SECRET=<你的 App Secret>
```

### 4. 建群、入群与投递目标

新建一个只包含家庭成员和机器人的群，将机器人拉进群，再让家庭成员加入。

群里发：

```text
@宝宝巴适 你好
@宝宝巴适 /set-home
```

`/set-home` 会把当前群保存为投递目标；这一步不做，定时任务不会推到群里。

最后恢复任务并检查：

```bash
bash scripts/setup_cron.sh --resume
./bin/yunqi cron list --all
```

## 二、凭据和配置到底放哪

这是多路复用下最容易出错的地方：

| 内容 | 文件 | 作用域 |
|---|---|---|
| 飞书 App ID / Secret、连接方式、访问策略 | `~/.hermes/.env` | 宿主网关进程 |
| 模型 Key | `~/.hermes/profiles/yunqi/.env` | yunqi profile 的推理任务 |
| 群会话共享、平台路由、审批策略 | `~/.hermes/config.yaml` | 宿主网关 |
| 群聊展示与模型视觉能力 | `~/.hermes/profiles/yunqi/config.yaml` | 每个 turn 的运行配置 |

飞书连接凭据只写在 profile 的 `.env` 中，网关是读不到的；而 turn 级别的展示配置只写在宿主配置中，又可能压不过被服务 profile 自己的设置。两类配置不要混放。

## 三、实测踩坑与修法

### 1. 群里能回"未连接 AI 模型"，但模型在终端可用

检查会话日志：

```text
session=agent:main:feishu:group:oc_xxx
Model resolution failed ...
```

若这里是 `agent:main`，说明消息落到了宿主 profile，而不是带模型凭据的 `yunqi`。

在宿主 `~/.hermes/config.yaml` 加平台级路由：

```yaml
profile_routes:
  - name: 飞书家庭群
    platform: feishu
    profile: yunqi
    enabled: true
```

不带 `chat_id` 表示飞书群和私信都路由到该 profile。加完重启网关。

### 2. 想让群成员共享上下文，却没有共享

在宿主配置中设置：

```yaml
group_sessions_per_user: false
thread_sessions_per_user: false
```

这个配置同样在宿主 `~/.hermes/config.yaml`，不是只在 `profiles/yunqi/config.yaml` 中设置。`setup_host.sh` 会幂等维护它。

### 3. 收到报告图片，助手却一直搜终端

先检查图片是否真的入站，以及模型是否被识别为支持视觉。当前模型 ID 在能力目录里可能带厂商前缀，例如 `MiniMaxAI/MiniMax-M3.1-Flash`，而项目配置使用 `MiniMax-M3.1-Flash`，导致能力匹配失败、图片不传给模型。

在 profile 的 `config.yaml` 显式声明：

```yaml
model:
  supports_vision: true
```

同时，项目 `AGENTS.md` 的报告流程已加硬规则：看不到图就直接请用户重发并 @ 机器人；读图最多两次、不跑命令行裁剪/OCR，找不到图片就停下，不允许在终端里猜路径、grep 日志。

### 4. 助手反复执行命令，提示 guardian 空输出并被截断

现象类似：

```text
Smart approvals: guardian returned an empty answer (finish_reason=length), escalating
```

这是 smart 审批环节的模型输出被截断后反复升级。家庭自用可关闭审批循环：

```yaml
approvals:
  mode: off
```

危险命令仍有独立的硬底线规则，不等于关闭全部安全保护。

### 5. 群里不断出现 terminal、search 等过程

`tool_progress` 默认是 `all`，会把工具执行过程发到群里。项目的 profile 配置已改为安静模式：

```yaml
display:
  tool_progress: off
  interim_assistant_messages: false
  show_reasoning: false
  show_commentary: false
  background_process_notifications: off
  platforms:
    feishu:
      tool_progress: off
      live_status: off
```

这里要改**被服务 profile** 的配置，因为 turn 在 profile scope 下运行。

### 6. 网关重启后被 systemd 拉回旧路径

主单元可能被 `hermes gateway install` 或自检整体重写，导致：

- ExecStart 回到 PM 的独立运行时；
- 丢失 `HERMES_DISABLE_LAZY_INSTALLS=1`；
- 每次启动重新做依赖同步。

项目用 systemd drop-in 解决：

```bash
bash scripts/fix_gateway_unit.sh
```

它维护 `~/.config/systemd/user/hermes-gateway.service.d/override.conf`，内容没有变化时**不重启**，避免打断正在进行的对话。

### 7. 开机后代理尚未启动，飞书连不上

飞书 API 在国内直连即可。drop-in 中给飞书域名设置 `NO_PROXY`，避免代理启动顺序影响飞书；其他确实需要代理的访问仍走代理。

### 8. `database is locked`、删会话提示 active lease

若系统里存在长时间处于 D 状态的进程，可能一直占用 SQLite 或安装锁，单靠杀进程无法清掉。先确认：

```bash
ps -eo pid,stat,etime,cmd | awk '$2 ~ /D/'
```

这种情况需要重启机器清除内核态等待，再处理旧会话。正常状态下可以：

```bash
./bin/yunqi sessions list
./bin/yunqi sessions delete <session-id> --yes
```

会话内容会持续累积；图片排障或测试后若上下文膨胀，应先备份，再清理旧会话，避免把无关历史带进下一轮。

## 四、服务管理

```bash
# 安装并启用用户服务
./bin/yunqi-gateway gateway install

# 修正为项目所需的 drop-in
bash scripts/fix_gateway_unit.sh

# 查看状态与日志
systemctl --user status hermes-gateway.service
journalctl --user -u hermes-gateway -f

# 重启
systemctl --user restart hermes-gateway.service
```

服务启用后支持开机自启、失败自动重启；linger 开启时注销也会继续运行。

## 五、验收清单

1. 网关 `active`，飞书长连接已建立。
2. 群消息的会话 key 是 `agent:yunqi:...`，不是 `agent:main:...`。
3. 群成员共享上下文，能接住另一位成员刚说过的话。
4. 群里只出现最终答复，不显示工具和终端执行过程。
5. 图片消息带有附件并能被视觉工具读取；看不到图片时会明确说明，而不是空转。
6. 定时任务有 `Next run`，投递目标已通过 `/set-home` 设置。

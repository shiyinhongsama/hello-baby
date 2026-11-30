# 飞书接入步骤（Phase 1）

> 需要你在自己的终端里操作（要扫码、要 TTY）。大约 15 分钟。

宿主机版统一使用项目根目录的 `./bin/yunqi`；凭据保存在 `~/.hermes/profiles/yunqi/.env`。

## 1. 创建飞书应用并填凭据（扫码一键创建）

```bash
yunqi gateway setup
```

选 **Feishu / Lark** → 用飞书手机端扫码。Hermes 会自动在你的租户下创建一个机器人应用，
并配好所需权限和事件订阅（长连接模式，不需要公网地址），凭据写进
`~/.hermes/profiles/yunqi/.env`。

如果扫码流程不可用，按提示手动填 App ID / App Secret（在 https://open.feishu.cn 创建企业自建应用，
开启机器人能力，权限加：`im:message` `im:message:send_as_bot` `im:resource` `im:chat` `im:chat:readonly`
`im:message.reactions:readonly` `contact:user.id:readonly`；事件订阅 `im.message.receive_v1`；
连接方式选**长连接**；然后**发布版本**）。

## 2. 补充 .env

编辑 `~/.hermes/profiles/yunqi/.env`，确认/追加：

```bash
FEISHU_DOMAIN=feishu
FEISHU_CONNECTION_MODE=websocket

# 家庭群只有三个人，先放开；以后想收紧再改成两人的 open_id 逗号分隔
FEISHU_ALLOW_ALL_USERS=true
FEISHU_GROUP_POLICY=open
FEISHU_REQUIRE_MENTION=true
```

> 关于个人版：机器人和宝妈必须在同一个群里。如果个人版无法把宝妈拉进群或无法添加机器人，
> 在飞书里免费"创建团队"（标准版免费），把宝妈加进来，再建群。

## 3. 建群、拉人

1. 飞书里建群，名字随意（比如「宝宝巴适」）。
2. 拉入：你自己、宝妈、机器人（搜索应用名）。
3. 机器人的显示名字在开放平台「应用能力 → 机器人」里改成 **宝宝巴适**。

## 4. 启动网关

```bash
yunqi gateway status
yunqi gateway run        # 前台，先看日志确认连上
```

在群里发：`@宝宝巴适 你好`，有回复就通了。

## 5. 设家庭群为投递目标

在群里发：`@宝宝巴适 /set-home`
（或手动把群 chat_id 写进 .env：`FEISHU_HOME_CHANNEL=oc_xxx`）

## 6. 装成服务，开机自启

```bash
yunqi gateway install
yunqi gateway start
yunqi gateway status
```

## 7. 启动定时任务

```bash
bash scripts/setup_cron.sh --resume
yunqi cron list
```

每个任务可以先手动跑一次看看效果：`yunqi cron run <id>`（下一轮调度时执行）。

## 常用排查

| 现象 | 处理 |
|---|---|
| 群里 @ 了没反应 | 看 `yunqi logs` / `~/.hermes/profiles/yunqi/logs/`；确认应用已**发布版本**、事件订阅选了长连接 |
| 提示未授权 | `FEISHU_ALLOW_ALL_USERS=true` 是否在 yunqi 这个 profile 的 .env 里（不是默认 profile 的） |
| 定时消息没发 | `yunqi cron status` 看调度器；`FEISHU_HOME_CHANNEL` 是否设置 |
| 想收紧权限 | 日志里能找到两人的 `ou_xxx`，填进 `FEISHU_ALLOWED_USERS`，策略改回 `allowlist` |

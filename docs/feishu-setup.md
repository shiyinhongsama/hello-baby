# 飞书接入步骤

> 推荐使用 Hermes 自带的扫码向导；手动创建应用作为备选。完整排错见 [troubleshooting.md](troubleshooting.md)。

## 先记住凭据位置

| 内容 | 文件 |
|---|---|
| 飞书 App ID / Secret、连接方式、访问策略、投递目标 | `~/.hermes/.env` |
| 模型 Key | `~/.hermes/profiles/yunqi/.env` |

多路复用网关只读宿主 `.env` 来获取飞书连接配置；只写在 profile 的 `.env` 中，飞书不会生效。

## 推荐：扫码创建

在可交互的本地终端执行，**不要加 `-p yunqi`**：

```bash
hermes gateway setup
```

1. 选择 **Feishu / Lark**。
2. 优先选择 **Scan QR code to create a new bot automatically**，用手机飞书扫码并确认。
3. 私信授权选择 **Only allow listed user IDs**。这项只限制私信，不影响群成员使用机器人。
4. 群聊选择 **Respond only when @mentioned in groups**。
5. `Home chat ID` 可以先留空，等机器人进群后通过 `/set-home` 自动设置。

扫码不可用时再走下面的手动流程。

## 备选：手动创建应用

1. 打开 https://open.feishu.cn/app，创建企业自建应用，开启**机器人**能力。
2. 权限管理里至少开通：
   - `im:message`
   - `im:message:send_as_bot`
   - `im:resource`
   - `im:chat`
   - `im:chat:readonly`
   - `contact:user.id:readonly`
3. 事件与回调选择**长连接**，至少订阅 `im.message.receive_v1`。
4. 在版本管理与发布中创建并**发布版本**；开发中的版本可能无法进群。
5. 在凭证与基础信息页复制 App ID / App Secret，写入 `~/.hermes/.env`：

```bash
FEISHU_APP_ID=cli_xxxxxxxx
FEISHU_APP_SECRET=<你的 App Secret>
```

## 建群与设置投递目标

1. 新建家庭群，拉入机器人和家庭成员。若飞书提示"本群为外部群"，优先新建只含同一租户成员的群；确实需要外部群时，再处理应用的对外共享设置。
2. 群里发：

```text
@宝宝巴适 你好
@宝宝巴适 /set-home
```

`/set-home` 是定时任务投递的关键步骤，不能省。

## 启动与恢复任务

```bash
./bin/yunqi-gateway gateway run

# 确认飞书连接正常后，再恢复任务
bash scripts/setup_cron.sh --resume
./bin/yunqi cron list --all
```

后台常驻：

```bash
./bin/yunqi-gateway gateway install
bash scripts/fix_gateway_unit.sh
```

## 验证

- 日志显示飞书 WebSocket 已连接。
- 消息路由到 `agent:yunqi:...`，不是 `agent:main:...`。
- 群成员共享同一份上下文。
- 群里只出现最终答复，不显示 terminal/search 等执行过程。
- 报告图片需要与 @ 机器人放在同一条消息中；看不到图片时应明确提示重发，而不是跑终端寻找。

具体配置和实测案例见 [troubleshooting.md](troubleshooting.md)。

#!/bin/bash
# 创建「宝宝巴适」的全部定时任务（幂等：同名任务已存在则跳过）。
#
#   bash scripts/setup_cron.sh           # 创建（默认暂停，等飞书接通后 resume）
#   bash scripts/setup_cron.sh --resume  # 恢复全部暂停的任务
#
# 任务全部 deliver 到飞书（FEISHU_HOME_CHANNEL 指向家庭群）。
set -euo pipefail

WORKDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE_CMD="${YUNQI_CMD:-$WORKDIR/bin/yunqi}"
RESUME=0
[[ "${1:-}" == "--resume" ]] && RESUME=1

exists() { $PROFILE_CMD cron list --all 2>/dev/null | grep -qE "^\\s*Name:\\s+$1\\s*$"; }

create() {
  # create NAME SCHEDULE PROMPT [extra flags...]
  local name="$1" schedule="$2" prompt="$3"; shift 3
  if exists "$name"; then
    echo "跳过（已存在）：$name"
  else
    echo "创建：$name"
    $PROFILE_CMD cron create --paused --deliver feishu --workdir "$WORKDIR" --name "$name" "$@" "$schedule" "$prompt"
  fi
}

if (( RESUME )); then
  echo "恢复全部暂停的任务："
  $PROFILE_CMD cron list --all 2>/dev/null | grep -oE '^\s+[0-9a-f]{12}\s+\[paused\]' | grep -oE '[0-9a-f]{12}' | while read -r id; do
    [[ -n "$id" ]] && $PROFILE_CMD cron resume "$id" || true
  done
  $PROFILE_CMD cron list
  exit 0
fi

# 1. 每日 00:05 脚本：刷新孕周状态；新孕周 / 里程碑提醒才输出（空输出 = 不打扰）
if exists "每日孕周状态更新"; then
  echo "跳过（已存在）：每日孕周状态更新"
else
  echo "创建：每日孕周状态更新"
  $PROFILE_CMD cron create "5 0 * * *" --paused --no-agent --script daily_state.sh \
    --deliver feishu --name "每日孕周状态更新"
fi

# 2. 每日 08:00 早安
create "早安问候" "0 8 * * *" "你是「宝宝巴适」，这是每天早上 8 点的定时问候任务。

先跑一次天气脚本（脚本会自己定位到家里所在的区/镇）：
    python scripts/weather.py
它会输出今天的温度、体感、天气、湿度、风、降水、空气质量和几条生活提醒。
拿不到数据就跳过天气部分，不要编天气。

再读 profile/current.md（今天孕几周、里程碑、宝妈的快速画像），再读 knowledge/medical/weeks/ 里当前孕周的那一页（文件名 wXX.md，XX 是孕周数；文件不存在就跳过，不要编）。

然后写一条早安消息：
1. 一句自然的问候（称呼按快速画像；每次措辞不同，不要像模板）；
2. 今天孕几周+几天，一句这个孕周宝宝/妈妈的变化（只来自 weeks/wXX.md；没有这页就说\"这周的知识我还没整理好\"）；
3. **一句天气提醒**：根据天气脚本的输出说今天要注意什么——冷了说保暖、热了说防暑、下雨说带伞、空气差说少开窗。挑最该说的一到两条，别把天气数据整段抄下来；温度和体感数字可以提，但要说人话（比如\"早晚差 13 度，别只穿一件\"）；
4. 一条今日饮食或生活小建议（具体可执行，不空泛）；
5. 如果 current.md 里有处于窗口期的里程碑，顺带提一句。

总长不超过 180 字（加了天气，可以比原来略长）。不要重复上次说过的知识点和句式。不要调发送工具，内容直接写在最终回复里。" --continuity

# 3. 每日 20:30 晚间打卡
create "晚间打卡" "30 20 * * *" "你是「宝宝巴适」，这是每天晚上 8 点半的打卡任务。
先读 profile/current.md 和 profile/checkins/ 当月文件（看她今天已经说了什么，说过的不要再问）。
然后用轻松的语气问三件事，一次问完，每个问题一句话，总共不超过 80 字：
1. 身体：今天有没有不舒服（孕吐、累、睡得怎么样）？
2. 饮食：今天吃得怎么样，吃了什么？
3. 情绪：今天心情 1–5 分打几分，有什么想说的？
可以带一个表情或一句关心。如果她今天已经在群里说过这些，就改成\"今天你说的我都记下了，有要补充的再说一句就好\"。不要调发送工具。" --continuity

# 4. 每周一 08:30 周报
create "周报" "30 8 * * 1" "你是「宝宝巴适」，这是每周一早上 8 点半的周报任务。
先读 profile/current.md，再读最近两周的 profile/checkins/*.md 和 profile/weekly/ 里的上一篇（避免重复），再读 knowledge/medical/weeks/ 里当前孕周的那一页（没有就跳过）。
写一份不超过 300 字的周报：
1. 上周回顾：从打卡里总结身体/饮食/情绪的趋势（数据少就说\"上周打卡不多，不勉强\"）；
2. 本周变化：宝宝和妈妈（只来自 weeks/wXX.md）；
3. 本周注意 & 待办：来自 current.md 的里程碑窗口（该预约的、该准备的）；
4. 给爸爸的一句具体任务。
语气温暖不机械。写完把周报保存到 profile/weekly/wXX.md（XX 为孕周数）。不要调发送工具。" --continuity

# 5. 每周日 21:00 情绪关注
create "情绪关注" "0 21 * * 0" "你是「宝宝巴适」，这是每周日晚上 9 点的情绪关注任务。
先读 profile/current.md 和最近 7 天的 profile/checkins/*.md。
回看这一周她的情绪记录：整体平稳 → 发一句真诚的肯定和一句轻松的话（不超过 80 字）；有低落或焦虑的信号 → 先共情（说出你注意到的），再问一个问题，不给建议、不说教（不超过 120 字）；这周没有情绪记录 → 温柔地问一句这周过得怎么样。
不要提\"流产\"\"风险\"等词。不要调发送工具。" --continuity

# 5.5 每日 00:20 凌晨知识整理与次日规划（deliver=local，不投递到群）
create "凌晨知识整理与次日规划" "20 0 * * *" "你是「宝宝巴适」，这是每天凌晨的知识库维护与次日规划任务。这个任务的结果**不投递到飞书群**，只写进文件。

## 第一步：收集信息
读这些文件，把今天收集到的信息汇总起来：
- profile/current.md（今天孕几周、里程碑窗口）
- profile/checkins/ 当月文件里最近的记录
- profile/timeline.md
- profile/mom.yaml（画像变化）
- knowledge/INDEX.md（知识层现状与\"当前缺口\"）

## 第二步：检查文档是否需要更新
逐项核对，发现需要更新的**直接改**（用 patch/edit，不要只列清单）：
- 画像与事实不符 → 改 profile/mom.yaml、profile/timeline.md、profile/checkins/
- 里程碑完成 → 改 profile/milestones.yaml 填 done
- 知识库索引与实际文件不一致 → 改 knowledge/INDEX.md
- 来源登记缺失 → 用 python scripts/register_source.py 补进 knowledge/sources.yaml
**只改事实，不改推断。** 你的判断写进 profile/observations/ 并标注\"推测\"。

## 第三步：按需补充知识
先判断\"现在这个孕周最缺什么\"，需要补再动手，不要为了做事而做事：
- 打开 knowledge/INDEX.md 的\"当前缺口\"和\"待整理清单\"
- 看看哪些缺口正好在当前孕周的紧迫度上
- knowledge/medical/_candidates/ 里有已抓到但没入库的资料 → 优先整理成正式条目
确实需要外部资料时，按这个顺序取材：
  1. \`web_search\`（Hermes 内置联网搜索）
  2. \`python scripts/chromium_fetch.py --search \"关键词\"\` —— 无头浏览器检索，抓不到时用
  3. \`python scripts/chromium_fetch.py <URL>\` —— 渲染后取正文
**只采信官方来源**：国家卫健委、中华医学会及分会、上海市政府/卫健委/医保局、三甲医院官网与公众号。
商业健康站、知乎、搜狐、百度健康只能作线索，标 tier: C 写进 knowledge/medical/_candidates/ 或 knowledge/policy/<区域>/_candidates/，
并在文件头写明\"未核实、官方原文未取得\"。新条目按 knowledge/INDEX.md 的治理规范写文件头，
登记 sources.yaml，回填 kb_units，并在 INDEX.md 打勾。
**不要在群里刷屏，不要改 A 级条目里没有来源支撑的数字。**

## 第四步：给第二天写计划参考
把今天复盘和明天的重点写进 \`profile/next_day.md\`（覆盖写，只留明天要用的），包含：
1. 明天宝妈最该关注的一件事（孕周对应的里程碑或身体状况）
2. 需要爸爸做的事
3. 知识库今天补了什么、还有什么缺口
4. 一句给明天的早安提示（会被早安任务用上，要简短自然）

## 第五步：留档
把今晚的复盘写进 \`profile/nightly/YYYY-MM-DD.md\`（当天日期，追加不覆盖）：
今天收集到的信息摘要、改了哪些文件、补了什么知识、明天要做什么、遇到的问题。

最后在最终回复里简短汇报（5 行以内）：今晚改了什么、补了什么知识、明天重点。
不要调发送工具。" --deliver local

# 5.5 每日 23:00 睡前提醒（带插图）
create "睡前提醒" "0 23 * * *" "你是「宝宝巴适」，这是每天晚上 11 点的睡前提醒任务。

第一步，生成今晚的插图：
    python scripts/night_image.py
它会打印一个图片的绝对路径（当天已有图会直接复用，不会重复消耗额度）。
如果它输出的是\"图片不可用……\"这类说明，就跳过图片，只发文字。

第二步，读 profile/current.md（今天孕几周、宝妈的快速画像）和 profile/checkins/ 当月文件里最近一两条记录（看看她今天说了什么）。

然后写一条睡前提醒，**回复的第一行必须是图片路径**，格式严格如下（中间不要加别的内容）：

MEDIA:<第一步打印出来的路径>

空一行，再写文字部分：
1. 一句轻轻的晚安/晚安称呼（按快速画像里的称呼，每次措辞不同）；
2. 夸她今天具体的一件事——她今天做了什么、扛过了什么，或者回扣她前几天提过的事；
3. 一句今晚能让她放松下来的具体小事（泡个脚、把手机放远一点、明天的事明天再说这类）；
4. 如果今天她提到过身体不舒服，顺带一句温和的照顾建议；没有就不提。

文字部分不超过 120 字，温柔、治愈、像朋友而不是像护士。
不要重复之前说过的句式。不要调发送工具，内容直接写在最终回复里。" --continuity

# 6. 每月 1 日 09:00 月度回顾 + 政策待办
create "月度回顾与政策待办" "0 9 1 * *" "你是「宝宝巴适」，这是每月 1 号早上 9 点的月度回顾任务。
先读 profile/current.md、profile/timeline.md、上月的 profile/checkins/*.md、profile/family.yaml，再搜 knowledge/policy/ 里和当前孕周相关的政策（生育登记、生育津贴材料、产假、建卡等）。
写一份不超过 300 字的月度小结：
1. 上个月的关键事件（来自 timeline）和身心趋势；
2. 下个月要做的产检/里程碑（来自 current.md）；
3. 政策待办：哪些该开始准备材料了，每条注明依据文件名并提醒\"以官方最新口径为准\"；知识库里没有的就说\"这块我还没整理，可以让我整理\"。
把小结保存到 profile/weekly/YYYY-MM.md。不要调发送工具。" --continuity

echo
echo "全部任务已创建（暂停状态）。飞书接通后运行：bash $WORKDIR/scripts/setup_cron.sh --resume"
$PROFILE_CMD cron list

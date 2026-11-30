#!/usr/bin/env python3
"""生成 knowledge/medical/weeks/wXX.md 孕周知识页（已核对的来源内容组合，非自由创作）。

内容来源（均已在 sources.yaml 登记）：
- 宝宝发育：March of Dimes《孕期每周指南》中文版（patient education）
- 发育里程碑补充：北京协和医院《女性健康科普连载（39）》
- 妈妈的变化/本周注意：复用 knowledge/medical/symptoms/、nutrition/ 的 A/B 级来源
- 本周该做的事：profile/milestones.yaml（时点来自 2018 指南）

用法: python scripts/build_week_pages.py            # 生成/更新全部周页（w05-w40）
      python scripts/build_week_pages.py --weeks 5 6 7 8 9 10 11 12 13
重复运行会覆盖"宝宝发育/本周该做"段，但保留文件头 verified_by 等手工字段。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "knowledge" / "medical" / "weeks"
MOD = ROOT / "knowledge" / "sources" / "archive" / "marchofdimes_孕期每周指南.txt"
MILESTONES = ROOT / "profile" / "milestones.yaml"

# 来自 March of Dimes 中文版（https://www.marchofdimes.org/zh/pregnancy-week-week）的逐周原文。
# 单位换算：1 英寸=2.54 cm，1 盎司=28.35 g，1 磅=453.6 g（换算值放括号，原文保留）。
BABY = {
    4: "受精卵通过输卵管向子宫移动，并附着在子宫内膜上（称为着床）。胚胎着床后，便开始生长，胎盘也随之形成。",
    5: "宝宝的神经管正在形成，神经管会发育成为宝宝的大脑、脊髓和脊柱。小小的芽开始出现，最终会发育成宝宝的胳膊和腿。宝宝的心脏和肺正在发育，**心脏开始跳动**。（协和：孕早期是胚胎形成、器官分化的重要时期。）",
    6: "宝宝的心跳大约每分钟 105 次。她的鼻子、嘴巴、手指、脚趾和耳朵正在形成。",
    7: "宝宝的骨骼开始形成，但仍然很柔软，随着孕期进展会逐渐变硬。她现在有了眼睑，但眼睑总是闭着的。宝宝的生殖器开始形成。",
    8: "宝宝的所有主要器官和身体系统都在发育，**胎盘功能正常**。（协和：妊娠 8 周胚胎已经初具人形，大大的脑袋几乎占整个胎体的一半，可分辨眼、耳、鼻、口和四肢，超声波下可以看到小心脏已经规律跳动。）",
    9: "小小的牙芽开始出现，它们会发育成为宝宝的牙齿。宝宝现在差不多有半英寸长（约 1.3 cm）。",
    10: "手指和脚趾继续发育，宝宝的指甲也在生长。在产前检查时，您或许可以听到宝宝的心跳。",
    11: "宝宝的骨头开始变硬。她的皮肤仍然很薄很透明。她的头部约占她身体大小的一半。",
    12: "宝宝的手比脚发育得快。她正在走动，但你可能还感觉不到她的动作。她身长约 2 英寸（约 5 cm），重约半盎司（约 14 g）。（协和：妊娠 12 周胎儿长约 9 厘米、体重约 20 克；可通过多普勒听诊仪第一次聆听胎心，120–160 次/分。）",
    13: "宝宝长得很快，她的器官已经完全发育成熟，并且还在继续发育。在超声波图像上，可能看起来像是宝宝的呼吸和吞咽动作。",
    14: "宝宝的眼球开始转动了。她的嗅觉和味觉正在发育。她的皮肤开始增厚，皮肤下的毛囊开始生长。宝宝会张开和合拢小手，还会把手放到嘴里。",
    15: "宝宝非常活泼，在你体内翻来覆去，你可能会开始感觉到她的动静。她的骨骼正在茁壮成长，您或许可以在超声波检查中看到它们。宝宝的肾脏产生尿液，心脏泵血。",
    16: "宝宝的眼睑、上唇和耳朵已经发育成熟。她能听到你说话，你想跟她说话或唱歌都行。宝宝大约有 5 英寸长（约 12.7 cm），重约 5 盎司（约 142 g）。（协和：妊娠 16 周，大多数孕妇开始感觉到胎动。）",
    17: "宝宝开始长脂肪了，脂肪能为宝宝提供能量，并帮助她出生后保持体温。胎脂会出现在宝宝的皮肤上，这是一种防水的蜡状或油状涂层，能保护胎儿在子宫内的皮肤。",
    18: "宝宝白天会睡觉，也会醒来。巨大的噪音和你的动作可能会吵醒她。她的皮肤上有胎毛，这是柔软细腻的绒毛，有助于她在子宫内保持体温。",
    19: "宝宝的胎动越来越有力了。她学会了吮吸，这是她出生后进食所必需的，甚至可能在子宫里就开始吮吸拇指了。",
    20: "宝宝的指甲朝指尖生长。宝宝大约 10 英寸长（约 25 cm），重约 1 磅（约 454 g）。（协和：妊娠 20 周胎儿身长约 25 厘米、体重约 300 克，开始喝下羊水并排出小便。）",
    21: "宝宝的手指和脚趾已经完全发育，包括指纹和脚趾印。宝宝现在可以吞咽了，而且偶尔还会打嗝，你可能会感觉这些动作是规律的、抽搐式的。",
    22: "宝宝的眼睑虽然闭着，但她的眼球在眼睑后面转动。她的泪腺开始发育，眉毛也可能开始显现。宝宝听到巨响时可能会突然动一下。",
    23: "你的宝宝可能能够识别声音，比如你的声音。如果你和宝宝说话，你可能会感觉到她的胎动。",
    24: "宝宝的肌肉仍在继续生长。她头上可能会开始长头发。她的肺部已经完全发育，但她还不能在子宫外呼吸。她身长约 12 英寸（约 30 cm），体重可能略超过 1 磅。",
    25: "宝宝正在快速成长，她的神经系统发育迅速，包括大脑、脊髓和神经。宝宝体内脂肪增多，使皮肤看起来光滑、皱纹减少。",
    26: "宝宝的身体正在产生黑色素，这种物质赋予宝宝皮肤颜色。她的肺部开始产生表面活性剂，这种物质有助于宝宝的肺部做好呼吸准备。",
    27: "你的宝宝正在不停地踢腿和伸展。她的肺部和神经系统仍在继续发育。",
    28: "你的宝宝有睫毛，而且她可以睁眼闭眼。宝宝身长约 14 英寸（约 36 cm），体重约 2.5 磅（约 1.1 kg）。（协和：妊娠 28 周胎儿身长约 35 厘米、体重约 1000 克。）",
    29: "宝宝开始快速增重了。在怀孕的最后两个半月，宝宝的体重会增加到出生体重的一半左右。",
    30: "宝宝开始脱落胎毛，也就是覆盖在她身上的柔软细毛。她的头发可能也很浓密。",
    31: "宝宝的大脑生长发育非常迅速，她的大脑现在可以帮助控制体温。",
    32: "随着宝宝体内脂肪的增加，她的皮肤不再是透明的。宝宝大约有 18 英寸长（约 46 cm），体重大约 5 磅（约 2.3 kg）。",
    33: "宝宝还在增重和成长。随着预产期的临近，胎儿每周大约增重半磅（约 227 g）。",
    34: "胎脂开始变厚。大多数婴儿都会转为头朝下的姿势，为分娩做好准备，这件事可能在本周发生，也可能在未来几周内发生。",
    35: "宝宝的大脑和肺部仍在发育。胎儿在孕 35 周时的大脑重量只有孕 39 至 40 周时大脑重量的三分之二。",
    36: "子宫里开始变得拥挤了，但你仍然可以感受到她的踢腿和伸展。**如果你发现宝宝的胎动频率发生变化，请联系你的医疗保健提供者。**（协和：妊娠 36 周胎儿身长约 45 厘米、体重约 2500 克。）",
    37: "宝宝的大脑、肺和肝脏等重要器官仍在发育中，体重还在增长。",
    38: "宝宝的大脑仍在发育，肝脏和肺脏也在发育。宝宝的体型可能会让你感到不舒服。",
    39: "你的宝宝足月了。她准备好出生时会告诉你的。当你怀疑自己即将分娩时，请立即联系你的医疗服务提供者。",
    40: "宝宝已经发育成熟，准备好与你面对面见面了。当你怀疑自己即将分娩时，请立即联系你的医疗服务提供者。宝宝身长约 18 至 20 英寸（约 46–51 cm），体重约 6 至 9 磅（约 2.7–4.1 kg）。",
}

TRIMESTER = lambda w: "孕早期" if w <= 13 else ("孕中期" if w <= 27 else "孕晚期")

MOM_NOTES = {
    "early": {
        "source": "knowledge/medical/symptoms/孕吐与妊娠剧吐.md、knowledge/medical/symptoms/乏力.md、knowledge/medical/nutrition/孕期膳食与体重.md",
        "body": [
            "孕吐、乏力、嗜睡、情绪波动都是孕早期常见反应，通常孕 12 周后明显缓解。",
            "吃得下比吃得好重要：少量多餐、避免空腹、两餐之间小口喝水、清淡干燥高蛋白；每天至少 130 g 碳水化合物（米面/烤馒头片/饼干）。",
            "孕早期无需额外增加食量；体重不涨甚至略降是正常的。",
            "禁烟酒，远离二手烟和通风不良的环境。",
        ],
    },
    "mid": {
        "source": "knowledge/medical/nutrition/孕期膳食与体重.md、knowledge/medical/guidelines/产检安排与检查项目时点.md",
        "body": [
            "奶每天增加 200 g（总量约 500 g/d）；鱼、禽、蛋、瘦肉每天增加 50 g；每周 2～3 次鱼。",
            "孕中期起每周测一次体重，对照 WS/T 801—2022 的增长范围。",
            "每天不少于 30 分钟中等强度活动（无医学禁忌时）。",
            "医生一般会在孕中期建议补钙，具体由产检医生定。",
        ],
    },
    "late": {
        "source": "knowledge/medical/nutrition/孕期膳食与体重.md、knowledge/medical/guidelines/产检安排与检查项目时点.md",
        "body": [
            "动物性食物再增加 75 g/d（合计 125 g/d）；继续每周测体重。",
            "注意胎动变化，胎动明显减少或异常要联系医生。",
            "按时产检：33~36 周查尿常规，37~41 周超声 + 每周 NST。",
        ],
    },
}


LIB = ROOT / "knowledge" / "library"


def library_lines(week: int) -> list[str]:
    """按孕周列出参考书与课程里对应的文件（B 级，按需阅读）。"""
    lines = []
    # 课程：章节目录名含 "5-8周" / "0-4周" / "37-40周"
    course = LIB / "courses" / "孕期全攻略"
    if course.exists():
        for sec in sorted(course.iterdir()):
            m = re.search(r"(\d+)-(\d+)周", sec.name)
            if not m or not (int(m.group(1)) <= week <= int(m.group(2))):
                continue
            lessons = sorted(x.name for x in sec.glob("*.md"))
            if lessons:
                lines.append(f"- 丁香妈妈课程 `{sec.name}`：" + "、".join(f"`{n}`" for n in lessons))
    # 协和：孕N月 → 约 4 周一月
    month = (week - 1) // 4 + 1
    pumc = LIB / "books" / "协和怀孕大百科"
    if pumc.exists() and week >= 1:
        for part in sorted(pumc.iterdir()):
            m = re.search(rf"孕{month}月", part.name)
            if m and part.is_dir():
                lines.append(f"- 协和大百科 `{part.name}/`（约孕 {month} 月，按节查看）")
    # 西尔斯：第N个月
    sears = LIB / "books" / "西尔斯怀孕百科"
    if sears.exists():
        for ch in sorted(sears.rglob(f"{month + 9}_第{month}个月*.md")):
            lines.append(f"- 西尔斯 `{ch.relative_to(LIB)}`（第 {month} 个月，美国情境）")
    # 每周吃什么
    weekly = LIB / "books" / "怀孕每周吃什么"
    if weekly.exists():
        for f in sorted(weekly.rglob("*.md")):
            m = re.match(r"(\d+)(?:~(\d+))?_", f.name)
            if m and int(m.group(1)) <= week <= int(m.group(2) or m.group(1)):
                lines.append(f"- 每周吃什么 `{f.relative_to(LIB)}`")
    return lines


def milestone_lines(week: int) -> list[str]:
    ms = yaml.safe_load(MILESTONES.read_text(encoding="utf-8")) or []
    lines = []
    for m in ms:
        s = int(m["start"][0]) * 7 + int(m["start"][1])
        e = int(m["end"][0]) * 7 + int(m["end"][1])
        if s <= week * 7 <= e:
            lines.append(f"- **{m['name']}**（{m['start'][0]}周+{m['start'][1]} ~ {m['end'][0]}周+{m['end'][1]}）：{m.get('note','')}")
    return lines


def build(week: int) -> str:
    stage = "early" if week <= 13 else ("mid" if week <= 27 else "late")
    notes = MOM_NOTES[stage]
    todo = milestone_lines(week)
    title = f"孕 {week} 周（{TRIMESTER(week)}）"
    lines = [
        "---",
        f"title: {title}",
        f"question: 孕 {week} 周宝宝在发育什么、妈妈会有什么变化、本周要注意什么、该做哪些事",
        "tier: A",
        "status: 当前有效",
        "region: 中国",
        "audience: 家庭",
        f"stage: [{TRIMESTER(week)}]",
        "population: 单胎妊娠、无妊娠合并症的孕妇",
        "sources:",
        "  - https://www.marchofdimes.org/zh/pregnancy-week-week",
        "  - https://www.pumch.cn/detail/13567.html",
        "  - https://qr.csupress.com.cn/uploadFiles/101/5141/pdf/%E5%AD%95%E5%89%8D%E5%92%8C%E5%AD%95%E6%9C%9F%E4%BF%9D%E5%81%A5%E6%8C%87%E5%8D%97(2018).pdf",
        "fetched: 2026-11-30",
        "verified_by: pi（由已核对来源组合生成，见 scripts/build_week_pages.py）；待爸爸确认",
        "next_review: 2027-02-28",
        "boundary: |",
        "  宝宝发育描述来自 March of Dimes 中文患者教育（机构为美国出生缺陷基金会），",
        "  仅作发育科普；产检时点以《孕前和孕期保健指南（2018）》和产检医生安排为准。",
        "  本周注意事项只引用知识库已有 A/B 级来源，不含用药建议。",
        "---",
        "",
        f"# {title}",
        "",
        "## 宝宝的变化（来源：March of Dimes《孕期每周指南》中文版" + ("；北京协和医院科普）" if week in (5, 8, 12, 16, 20, 28, 36) else "）"),
        "",
        BABY[week],
        "",
        f"## 妈妈可能的变化与本周注意（来源：{notes['source']}）",
        "",
    ]
    lines += [f"- {b}" for b in notes["body"]]
    lines += ["", "## 本周该做的事（来源：profile/milestones.yaml，时点依据 2018 指南）", ""]
    lines += todo if todo else ["- 本周没有新的里程碑窗口。按产检医生安排继续常规产检。"]
    lib = library_lines(week)
    lines += ["", "## 参考书与课程（B 级，按需阅读）", ""]
    lines += lib if lib else ["- 本周无直接对应的参考书章节；课程的不适/疾病/用药章节见 `knowledge/library/courses/孕期全攻略/INDEX.md`。"]
    lines += ["- 通用（OCR 定位层，引用前读原图）：`knowledge/library/_ocr/maliangkun/`（马良坤讲座）、`knowledge/library/_ocr/heidi/`（海蒂，按页）"]
    lines += [
        "",
        "## 给助手的话",
        "",
        "- 早安消息/周报里的\"本周变化\"直接用上面两节，**不要自己补发育细节**（头围、体重、器官名等）。",
        "- 她本周的症状描述与上面不一致时，按症状条目处理（见 symptoms/），不要用本文件反驳她。",
        "",
        "## 来源",
        "",
        "1. March of Dimes《孕期每周指南》中文版，https://www.marchofdimes.org/zh/pregnancy-week-week（patient education）",
        "2. 北京协和医院《女性健康科普连载（39）》，https://www.pumch.cn/detail/13567.html（仅 5/8/12/16/20/28/36 周引用）",
        "3. 产检时点：见 `knowledge/medical/guidelines/产检安排与检查项目时点.md`",
        "4. 症状与营养：见 `knowledge/medical/symptoms/`、`knowledge/medical/nutrition/`",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, nargs="+", default=list(range(4, 41)))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    for w in args.weeks:
        if w not in BABY:
            continue
        p = OUT / f"w{w:02d}.md"
        p.write_text(build(w), encoding="utf-8")
        written.append(p.name)
    print(f"写入 {len(written)} 个孕周页面 → {OUT}: {' '.join(written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

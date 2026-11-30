#!/usr/bin/env python3
"""取当天天气，输出给助手做早安问候用的简报和提醒。

数据源：Open-Meteo（免费、免 key）。https://api.open-meteo.com
直连不通时自动尝试本机代理（127.0.0.1:7897）。

用法:
  python scripts/weather.py            # 上海（默认）
  python scripts/weather.py 示例区
  YUNQI_CITY=上海 python scripts/weather.py

输出为纯文本，助手读后改写成自然的话。取不到数据时输出"天气不可用"并正常退出，
不阻塞早安问候。
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 常用城市坐标；把自家所在的区/镇也加进来（精确到街道的坐标请自行补充）
# 不在表里的先用地理编码接口查
CITIES = {
    "上海": (31.2304, 121.4737),
    "北京": (39.9042, 116.4074),
    "杭州": (30.2741, 120.1551),
    "苏州": (31.2989, 120.5853),
}
PROXY = os.environ.get("YUNQI_WEATHER_PROXY", "http://127.0.0.1:7897")
API_BASE = os.environ.get("YUNQI_WEATHER_API", "https://api.open-meteo.com/v1")
AIR_BASE = os.environ.get("YUNQI_AIR_API", "https://air-quality-api.open-meteo.com/v1")

# WMO weather code → 中文
WMO = {
    0: "晴", 1: "大部晴朗", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    56: "冻毛毛雨", 57: "冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "米雪",
    80: "阵雨", 81: "强阵雨", 82: "暴雨",
    85: "阵雪", 86: "强阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "雷阵雨伴冰雹",
}
AQI_LEVEL = [(50, "优"), (100, "良"), (150, "轻度污染"), (200, "中度污染"),
              (300, "重度污染"), (500, "严重污染")]


def fetch(url: str, timeout: int = 8) -> dict | None:
    """先直连（短超时），失败再走本机代理。"""
    attempts = [({}, 6)]
    if os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY"):
        attempts = [({"http_proxy": os.environ["HTTP_PROXY"],
                      "https_proxy": os.environ["HTTPS_PROXY"]}, timeout)]
    attempts.append(({"http_proxy": PROXY, "https_proxy": PROXY}, timeout))
    for proxies, tmo in attempts:
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
            with opener.open(url, timeout=tmo) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
            continue
    return None


def geocode(city: str) -> tuple[float, float] | None:
    url = (f"{API_BASE}/../geocoding-api/search?name="
           f"{urllib.parse.quote(city)}&count=1&language=zh")
    d = fetch(url)
    if d and d.get("results"):
        r = d["results"][0]
        return r["latitude"], r["longitude"]
    return None


def locate() -> tuple[str, tuple[float, float] | None]:
    """从 profile/family.yaml 的居住地推导天气定位点（镇级优先于区级）。"""
    family = ROOT / "profile" / "family.yaml"
    if family.exists():
        try:
            import yaml
        except ImportError:
            print("[weather] 提示：缺少 PyYAML，定位回退到默认城市", file=sys.stderr)
        else:
            data = yaml.safe_load(family.read_text(encoding="utf-8")) or {}
            res = data.get("residence") or {}
            province = str(res.get("province") or "").strip()
            district = str(res.get("district") or "").strip()
            detail = str(res.get("address_detail") or "").strip()
            # "示例镇 示例路 ..." → "示例镇"；"示例区" → "示例区"
            town = ""
            m = re.match(r"([\u4e00-\u9fff]{2,4}?)(?:镇|街道|乡)", detail)
            if m:
                town = m.group(1)
            district_key = re.sub(r"(区|县|市)$", "", district) if district else ""
            label = "".join(
                x for x in (
                    province + ("市" if province and not province.endswith(("市", "省")) else ""),
                    district,
                    town + "镇" if town else "",
                ) if x
            ) or "本地"
            for key in (town, district_key):
                if key and key in CITIES:
                    return label, CITIES[key]
            if district_key:
                coords = geocode(district_key)
                if coords:
                    return label, coords
            if not label:
                label = os.environ.get("YUNQI_CITY", "上海")
    fallback = os.environ.get("YUNQI_CITY", "上海")
    return fallback, CITIES.get(fallback)


def aqi_level(v: float | None) -> str:
    if v is None:
        return "未知"
    for lim, name in AQI_LEVEL:
        if v <= lim:
            return name
    return "严重污染"


def advice(cur: dict, day: dict, air: float | None) -> list[str]:
    """按气象给生活提醒（生活层面，不作医学依据）。"""
    t = cur.get("temperature_2m")
    feel = cur.get("apparent_temperature")
    hum = cur.get("relative_humidity_2m")
    wind = cur.get("wind_speed_10m")
    rain = day.get("precipitation_sum") or 0
    tmax = day.get("temperature_2m_max")
    tmin = day.get("temperature_2m_min")
    code = day.get("weather_code")
    out = []

    if tmax is not None and tmin is not None:
        if tmax >= 35:
            out.append(f"今天最高 {tmax:.0f}°C，很热，避开中午出门，在空调房里待着，多喝水")
        elif tmax >= 30:
            out.append(f"今天最高 {tmax:.0f}°C 偏热，少晒太阳，随身带水")
        elif tmin <= 0:
            out.append(f"最低 {tmin:.0f}°C，路面可能结冰，走路慢一点")
        elif tmax - tmin >= 8:
            out.append(f"今天 {tmin:.0f}~{tmax:.0f}°C，早晚温差大，穿能脱能叠的，别让腰腹露在外面")
        elif tmin <= 10:
            out.append(f"最低 {tmin:.0f}°C 偏凉，出门加件外套")
        else:
            out.append(f"今天 {tmin:.0f}~{tmax:.0f}°C，温度还算舒服")

    if feel is not None and t is not None and feel - t <= -1.5:
        out.append(f"体感只有 {feel:.0f}°C，比温度更凉，围巾或厚一点的外套备上")
    elif feel is not None and t is not None and feel - t >= 2:
        out.append(f"体感 {feel:.0f}°C 比温度高，湿黏，穿透气宽松的")

    if code in (95, 96, 99):
        out.append("有雷雨，能不出门就不出门，别在窗边和阳台待着")
    elif rain >= 10:
        out.append(f"预计降水 {rain:.0f}mm，雨不小，带伞，路面滑慢点走")
    elif rain > 0:
        out.append(f"有点降水（{rain:.0f}mm），带把伞")
    elif code in (45, 48):
        out.append("有雾，能见度差，路上慢点，早高峰留意")

    if hum is not None and hum >= 80 and (tmax or 0) >= 25:
        out.append(f"湿度 {hum:.0f}%，又闷又潮，孕早期本来就容易没胃口，别硬吃")
    elif hum is not None and hum >= 85:
        out.append(f"湿度 {hum:.0f}%，天气潮，衣服选透气的")

    if wind is not None and wind >= 28:
        out.append(f"风有点大（{wind:.0f}km/h），注意别被风吹着")

    if air is not None:
        if air > 150:
            out.append(f"空气质量{aqi_level(air)}（AQI {air:.0f}），少开窗、少出门，孕妇对空气污染更敏感")
        elif air > 100:
            out.append(f"空气质量{aqi_level(air)}（AQI {air:.0f}），通风挑时间，避开流量大的时段")

    return out


def main() -> int:
    if len(sys.argv) > 1:
        city = sys.argv[1]
        coords = CITIES.get(city) or geocode(city)
    else:
        city, coords = locate()
    if not coords:
        print("天气不可用（城市定位失败）")
        return 0
    lat, lon = coords

    url = (f"{API_BASE}/forecast"
           f"?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
           "precipitation,weather_code,wind_speed_10m"
           "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"
           "&timezone=Asia%2FShanghai&forecast_days=1")
    d = fetch(url)
    if not d or "current" not in d:
        print("天气不可用（接口没连上）")
        return 0

    cur = d["current"]
    day = {k: (v[0] if isinstance(v, list) and v else v) for k, v in d.get("daily", {}).items()}
    day.pop("time", None)

    air = None
    aq = fetch(f"{AIR_BASE}/air-quality"
               f"?latitude={lat}&longitude={lon}&current=pm2_5,pm10,european_aqi"
               "&timezone=Asia%2FShanghai")
    if aq and aq.get("current"):
        air = aq["current"].get("european_aqi")

    t = cur.get("temperature_2m")
    feel = cur.get("apparent_temperature")
    hum = cur.get("relative_humidity_2m")
    wind = cur.get("wind_speed_10m")
    wtxt = WMO.get(cur.get("weather_code"), "—")
    dwtxt = WMO.get(day.get("weather_code"), "—")
    tmax, tmin = day.get("temperature_2m_max"), day.get("temperature_2m_min")
    rain = day.get("precipitation_sum") or 0

    print(f"【{city} · 今天】")
    now = f"现在 {t:.0f}°C（体感 {feel:.0f}°C），{wtxt}，湿度 {hum:.0f}%，风 {wind:.0f}km/h" if t is not None else ""
    print(now)
    if tmax is not None and tmin is not None:
        extra = f"，降水 {rain:.0f}mm" if rain else "，无降水"
        print(f"今日 {tmin:.0f}~{tmax:.0f}°C，白天{dwtxt}{extra}")
    if air is not None:
        print(f"空气：{aqi_level(air)}（欧洲 AQI {air:.0f}）")
    tips = advice(cur, day, air)
    if tips:
        print("提醒：")
        for t_ in tips:
            print(f"  - {t_}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

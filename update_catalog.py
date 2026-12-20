#!/usr/bin/env python3
"""محدّث الكتالوج التلقائي — يشتغل على السيرفر، لا على التلفاز.

يجلب آخر الفيديوهات من قنوات يوتيوب الرسمية (RSS) ويضيف الحلقات الجديدة
داخل مسلسلاتها في catalog.json، ثم يرفع رقم الإصدار. التطبيق يجلب
catalog.json عند كل فتح فيرى الجديد وحده، مثل OscarTV.

التشغيل اليدوي:      python3 update_catalog.py
التشغيل التلقائي:    أضفه إلى cron كل ساعة، أو GitHub Actions (انظر README).
فحص فقط دون شبكة:    python3 update_catalog.py --check
"""
import json, re, sys, urllib.request, urllib.parse
from pathlib import Path

HERE = Path(__file__).parent
CATALOG = HERE / "catalog.json"

# قناة رسمية -> (معرّف المسلسل في الكتالوج, كلمات مفتاحية في العنوان)
# channel_id معروف، أو @handle يُحلّ تلقائياً مرة واحدة ويُحفظ في channels.json
SOURCES = [
    ("UCuQKih3Ac3NABADQKQdeV6A", "beyblade-x-ar", ["بي بليد", "Beyblade X", "BEYBLADE X"]),
    ("UCuQKih3Ac3NABADQKQdeV6A", "adventure-palace-ar", ["قصر المغامرات"]),
    ("UCuQKih3Ac3NABADQKQdeV6A", "oomka-ar", ["أومكا", "Oomka"]),
    ("UCuQKih3Ac3NABADQKQdeV6A", "honey-hills-ar", ["تلال العسل", "Honey Hills"]),
    ("@pokemonofficielfr", "pokemon-fr", ["Pokémon", "Pokemon"]),
    ("@peppapigfrancaisofficielle", "peppa-fr", ["Peppa"]),
    ("@OfficialPokémonTV", "pokemon-en", ["POKÉMON", "Pokémon", "Pokemon"]),
    ("UCktgoAFaL39_rYfiMZiD9jw", "beyblade-en", ["BEYBLADE", "Beyblade"]),
]

def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "ignore")

def resolve_channel(handle):
    if handle.startswith("UC") and len(handle) > 20:
        return handle
    cache_file = HERE / "channels.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    if handle in cache:
        return cache[handle]
    html = http_get("https://www.youtube.com/" + urllib.parse.quote(handle, safe="@"))
    m = re.search(r'"channelId":"(UC[0-9A-Za-z_-]{20,})"', html)
    if not m:
        return ""
    cache[handle] = m.group(1)
    cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    return m.group(1)

def feed_entries(channel_id):
    xml = http_get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
    out = []
    for vid, title in re.findall(
        r"<yt:videoId>([0-9A-Za-z_-]{6,})</yt:videoId>\s*<yt:channelId>[^<]*</yt:channelId>\s*<title>([^<]*)</title>",
        xml, re.S):
        title = (title.replace("&amp;", "&").replace("&quot;", '"')
                      .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">").strip())
        if "#shorts" in title.lower():
            continue
        out.append((vid, title))
    return out

def main():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    series = {s["id"]: s for s in catalog["series"]}
    if "--check" in sys.argv:
        total = sum(len(s["episodes"]) for s in catalog["series"])
        print(f"catalog OK: version={catalog.get('version')} series={len(catalog['series'])} episodes={total}")
        return
    added = 0
    seen_channels = {}
    for channel, series_id, keywords in SOURCES:
        if series_id not in series:
            continue
        try:
            if channel not in seen_channels:
                cid = resolve_channel(channel)
                seen_channels[channel] = feed_entries(cid) if cid else []
            entries = seen_channels[channel]
        except Exception as e:
            print(f"skip {channel}: {e}")
            continue
        s = series[series_id]
        have = {e["url"].split("v=")[-1] for e in s["episodes"]}
        for vid, title in reversed(entries):  # الأقدم أولاً حتى يبقى الترتيب
            if vid in have:
                continue
            if not any(k.lower() in title.lower() for k in keywords):
                continue
            n = max([e["n"] for e in s["episodes"]], default=0) + 1
            s["episodes"].append({
                "n": n, "title": title, "duration": "جديد",
                "type": "youtube",
                "url": f"https://www.youtube.com/watch?v={vid}",
            })
            have.add(vid)
            added += 1
            print(f"+ {s['title']}: {title}")
    if added:
        catalog["version"] = catalog.get("version", 1) + 1
        CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"added {added} episodes, catalog version {catalog['version']}")
    else:
        print("no new episodes")

if __name__ == "__main__":
    main()

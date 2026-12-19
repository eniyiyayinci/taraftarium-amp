#!/usr/bin/env python3
"""
Taraftarium24 Otomatik Giriş Linki, Maç Programı ve Sitemap Güncelleyici
- giris-linki.txt içindeki tek satırlık adresi okuyup tüm HTML sayfalarındaki
  data-giris="true" butonlarına otomatik uygular.
- BBC Sport ücretsiz public fikstür API'sinden günün maçlarını çeker.
- Tüm HTML'lerdeki JSON-LD dateModified ve sitemap.xml lastmod tarihlerini günceller.
"""

import argparse
import datetime
import html
import json
import re
import urllib.request
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
TR_TZ = datetime.timezone(datetime.timedelta(hours=3))

LEAGUE_MAP = [
    ("Turkish Süper Lig", "Trendyol Süper Lig", 1),
    ("UEFA Champions League", "UEFA Şampiyonlar Ligi", 2),
    ("UEFA Europa League", "UEFA Avrupa Ligi", 3),
    ("UEFA Conference League", "UEFA Konferans Ligi", 4),
    ("Premier League", "Premier League", 5),
    ("Spanish La Liga", "La Liga", 6),
    ("Italian Serie A", "Serie A", 7),
    ("German Bundesliga", "Bundesliga", 8),
    ("French Ligue 1", "Ligue 1", 9),
]


def read_watch_url(override=None):
    if override:
        return override.strip()
    link_file = REPO_DIR / "giris-linki.txt"
    if link_file.exists():
        for line in link_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("http://") or line.startswith("https://"):
                return line
    return "https://taraftarium1095.xyz/"


def fetch_matches(limit=None):
    today_iso = datetime.datetime.now(TR_TZ).date().isoformat()
    url = (
        "https://web-cdn.api.bbci.co.uk/wc-poll-data/container/sport-data-scores-fixtures"
        f"?selectedEndDate={today_iso}&selectedStartDate={today_iso}&todayDate={today_iso}"
        "&urn=urn%3Abbc%3Asportsdata%3Afootball%3Atournament-collection%3Acollated&useSdApi=false"
    )
    matches = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"[UYARI] Maç verisi alınamadı: {exc}")
        return []

    for group in data.get("eventGroups", []):
        label = group.get("displayLabel", "")
        matched = None
        for eng, tr_name, prio in LEAGUE_MAP:
            if label.lower() == eng.lower():
                matched = (tr_name, prio)
                break
        if not matched:
            continue

        tr_league, prio = matched
        for sg in group.get("secondaryGroups", []):
            for ev in sg.get("events", []):
                home = (ev.get("home") or {}).get("fullName", "").strip()
                away = (ev.get("away") or {}).get("fullName", "").strip()
                iso_ts = (ev.get("date") or {}).get("iso", "")
                if not home or not away or not iso_ts:
                    continue
                try:
                    dt = datetime.datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(TR_TZ)
                except ValueError:
                    continue
                matches.append((prio, dt, tr_league, f"{home} - {away}"))

    matches.sort(key=lambda x: (x[0], x[1], x[3]))
    selected = matches if limit is None else matches[:limit]
    return [(dt, league, name) for _, dt, league, name in selected]


def render_schedule_html(matches, watch_url):
    rows = []
    for dt, league, name in matches:
        time_label = dt.strftime("%d.%m %H:%M")
        rows.append(
            f'          <div class="schedule-row">\n'
            f'            <span class="schedule-time">{html.escape(time_label)}</span>\n'
            f'            <span class="schedule-league">{html.escape(league)}</span>\n'
            f'            <span class="schedule-match">{html.escape(name)}</span>\n'
            f'            <a href="{html.escape(watch_url)}" class="schedule-btn" target="_blank" rel="noopener noreferrer" data-giris="true">Canlı İzle</a>\n'
            f'          </div>'
        )
    return (
        '        <!-- MAC_PROGRAMI_BASLA -->\n'
        '        <div class="schedule-list">\n'
        + "\n".join(rows)
        + '\n        </div>\n'
        '        <!-- MAC_PROGRAMI_BITIS -->'
    )


def replace_giris_links(text, watch_url):
    def _repl(match):
        tag = match.group(0)
        return re.sub(r'href="[^"]+"', f'href="{watch_url}"', tag, count=1)
    return re.sub(r'<a\b[^>]*\bdata-giris="true"[^>]*>', _repl, text)


def update_repo(watch_url=None):
    today = datetime.datetime.now(TR_TZ).date().isoformat()
    watch_url = read_watch_url(watch_url)
    idx_path = REPO_DIR / "index.html"

    # 1. Maç programını çek ve güncelle
    matches = fetch_matches()
    if matches and idx_path.exists():
        block = render_schedule_html(matches, watch_url)
        pattern = re.compile(r'[ \t]*<!-- MAC_PROGRAMI_BASLA -->.*?<!-- MAC_PROGRAMI_BITIS -->', re.S)
        content = idx_path.read_text(encoding="utf-8")
        new_content, count = pattern.subn(block, content)
        if count:
            idx_path.write_text(new_content, encoding="utf-8")
            print(f"[OK] {len(matches)} maç güncellendi")
        else:
            print("[UYARI] index.html içinde MAC_PROGRAMI işaretçisi bulunamadı")
    else:
        print("[UYARI] Bugün için listelenecek maç bulunamadı")

    # 2. Tüm HTML sayfalarındaki data-giris="true" linklerini ve dateModified tarihini güncelle
    updated_pages = 0
    for html_file in REPO_DIR.rglob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        text = replace_giris_links(text, watch_url)
        text = re.sub(r'"dateModified":\s*"\d{4}-\d{2}-\d{2}"', f'"dateModified": "{today}"', text)
        html_file.write_text(text, encoding="utf-8")
        updated_pages += 1
    print(f"[OK] {updated_pages} sayfada giriş linki ({watch_url}) ve tarih ({today}) güncellendi")

    # 3. sitemap.xml lastmod güncelle
    sm = REPO_DIR / "sitemap.xml"
    if sm.exists():
        sm_text = sm.read_text(encoding="utf-8")
        sm_text = re.sub(r'<lastmod>\d{4}-\d{2}-\d{2}</lastmod>', f'<lastmod>{today}</lastmod>', sm_text)
        sm.write_text(sm_text, encoding="utf-8")
        print(f"[OK] sitemap.xml lastmod={today}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Taraftarium24 otomatik güncelleyici")
    parser.add_argument("--giris-linki", help="giris-linki.txt yerine kullanılacak yeni link")
    args = parser.parse_args()
    update_repo(watch_url=args.giris_linki)

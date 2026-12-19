#!/usr/bin/env python3
"""
Taraftarium24 Otomatik Giriş Linki, Maç Programı ve Sitemap Güncelleyici
- giris-linki.txt içindeki tek satırlık adresi okuyup tüm HTML sayfalarındaki
  data-giris="true" butonlarına otomatik uygular.
- Ücretsiz ESPN public scoreboard API'den günün maçlarını çeker.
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

LEAGUES = [
    ("Trendyol Süper Lig", "https://site.api.espn.com/apis/site/v2/sports/soccer/tur.1/scoreboard"),
    ("UEFA Şampiyonlar Ligi", "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard"),
    ("UEFA Avrupa Ligi", "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.europa/scoreboard"),
    ("Premier League", "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard"),
    ("La Liga", "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard"),
    ("Serie A", "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard"),
    ("Bundesliga", "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/scoreboard"),
    ("NBA", "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"),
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


def fetch_matches(limit=10):
    tr_tz = datetime.timezone(datetime.timedelta(hours=3))
    matches = []
    for league_name, url in LEAGUES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for ev in data.get("events", [])[:3]:
                name = ev.get("name", "")
                date_str = ev.get("date", "")
                if not name or not date_str:
                    continue
                if " at " in name:
                    away, home = name.split(" at ", 1)
                    name = f"{home.strip()} - {away.strip()}"
                else:
                    name = re.sub(r"\s+vs\.?\s+", " - ", name)
                dt = datetime.datetime.fromisoformat(date_str.replace("Z", "+00:00")).astimezone(tr_tz)
                matches.append((dt, league_name, name))
        except Exception:
            continue
    matches.sort(key=lambda x: x[0])
    return matches[:limit]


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
    today = datetime.date.today().isoformat()
    watch_url = read_watch_url(watch_url)
    idx_path = REPO_DIR / "index.html"

    # 1. Maç programını çek ve güncelle
    matches = fetch_matches(limit=10)
    if matches and idx_path.exists():
        block = render_schedule_html(matches, watch_url)
        pattern = re.compile(r'        <!-- MAC_PROGRAMI_BASLA -->.*?<!-- MAC_PROGRAMI_BITIS -->', re.S)
        content = idx_path.read_text(encoding="utf-8")
        new_content, count = pattern.subn(block, content)
        if count:
            idx_path.write_text(new_content, encoding="utf-8")
            print(f"[OK] {len(matches)} maç güncellendi")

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

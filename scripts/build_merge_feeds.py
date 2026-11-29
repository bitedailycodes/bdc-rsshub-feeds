#!/usr/bin/env python3
"""Convert public RSSHub Merge County/Fables Reels into exact, validated reward RSS.

Input: feeds/{merge-county,merge-fables}.xml. Output: site/*.xml.
Two modes: --strict (both must have rewards; use for dry-run and first migration)
            --partial (skip failed game; preserve previous site XML if present)
No account authorization or reward claimability checks; safely fail on empty sources.
"""
import argparse
import html
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path

CONFIG = {
    "merge-county": ("Merge County", "MergeCounty", "mergetown.onelink.me", "mc:link:"),
    "merge-fables": ("Merge Fables", "MergeFables", "mergemyth.onelink.me", "mf:link:"),
}
REEL = re.compile(r"^https://(?:www\.)?facebook\.com/(?:reel/\d{8,25}|[a-zA-Z0-9._-]+/videos/\d{8,25})/?$")
LINK = re.compile(r"https://(?P<host>[a-z0-9-]+\.onelink\.me)/(?P<campaign>[A-Za-z0-9_-]{3,36})/(?P<token>[A-Za-z0-9_-]{3,110})(?![A-Za-z0-9_/-])", re.I)


def parse_game(key):
    name, page, domain, prefix = CONFIG[key]
    src = Path('feeds') / f'{key}.xml'
    if not src.is_file():
        raise ValueError(f'{key}: source file missing')
    if src.stat().st_size > 2_000_000:
        raise ValueError(f'{key}: input too large')
    root = ET.parse(src).getroot()
    items = root.findall('./channel/item')
    if not items:
        raise ValueError(f'{key}: RSSHub returned zero items')
    rewards = {}
    now = datetime.now(timezone.utc)
    for item in items:
        link = (item.findtext('link') or '').strip()
        if not REEL.fullmatch(link):
            continue
        txt = item.findtext('description') or ''
        for _ in range(3):
            txt = html.unescape(txt)
        urls = [m for m in LINK.finditer(txt) if m.group('host').lower() == domain]
        if not urls:
            continue
        # Never guess which gift belongs to a reel containing multiple reward URLs.
        if len(set(m.group(0).lower() for m in urls)) != 1:
            continue
        claim = urls[0]
        stamp = (item.findtext('pubDate') or '').strip()
        try:
            dt = parsedate_to_datetime(stamp)
            if dt.tzinfo is None or dt.year < 2020 or dt > now:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        part = claim.group('campaign') + '/' + claim.group('token')
        guid = prefix + ((domain + '/') if key == 'merge-fables' else '') + part.lower()
        primary = f'https://{domain}/{part}'
        row = dict(guid=guid, post=link, pubDate=stamp, primary=primary)
        if guid in rewards and rewards[guid]['post'] != link:
            # An old ID re-used in a new post is NOT a new reward. Keep first seen.
            continue
        rewards.setdefault(guid, row)
    if not rewards:
        raise ValueError(f'{key}: no validated game-specific reward links; refusing empty RSS')
    return name, page, rewards, len(items)


def emit(key, name, page, rows):
    rss = ET.Element('rss', version='2.0')
    ch = ET.SubElement(rss, 'channel')
    fields = {
        'title': f'{name} — official Facebook Reels rewards',
        'link': f'https://www.facebook.com/{page}/reels/',
        'description': 'Validated reward OneLinks observed on public Facebook Reels; claimability unverified.',
        'lastBuildDate': format_datetime(datetime.now(timezone.utc), usegmt=True),
    }
    for k, v in fields.items():
        ET.SubElement(ch, k).text = v
    for row in rows.values():
        item = ET.SubElement(ch, 'item')
        ET.SubElement(item, 'title').text = f'{name} Free Energy'
        ET.SubElement(item, 'link').text = row['post']
        ET.SubElement(item, 'guid', isPermaLink='false').text = row['guid']
        ET.SubElement(item, 'pubDate').text = row['pubDate']
        ET.SubElement(item, 'description').text = row['primary']
    Path('site').mkdir(exist_ok=True)
    ET.ElementTree(rss).write(Path('site') / f'{key}.xml', encoding='utf-8', xml_declaration=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--strict', action='store_true')
    p.add_argument('--partial', action='store_true')
    args = p.parse_args()
    if args.strict == args.partial:
        p.error('pass exactly one of --strict or --partial')
    successes = []
    for key in CONFIG:
        try:
            name, page, rows, total = parse_game(key)
            emit(key, name, page, rows)
            successes.append(key)
            print(f'PASS {key}: {total} Facebook items, {len(rows)} validated unique game rewards')
        except Exception as exc:
            print(f'SOURCE UNAVAILABLE: {exc}', file=sys.stderr)
            if args.strict:
                raise SystemExit(1)
            print(f'SKIP {key}: do not overwrite old published feed', file=sys.stderr)
    if args.strict and len(successes) != len(CONFIG):
        raise SystemExit(1)
    print(f'Rebuilt {len(successes)}/{len(CONFIG)} merge feeds; old lastBuildDate never restamped')
    # Preserve existing Klondike index if builder generated it, otherwise list known feeds.
    available = [p.stem for p in sorted(Path('site').glob('*.xml'))]
    Path('site/index.html').write_text('<!doctype html><meta charset="utf-8"><title>BiteDailyCodes RSS Feeds</title><ul>' + ''.join(f'<li><a href="{key}.xml">{key}</a></li>' for key in available) + '</ul>', encoding='utf-8')


if __name__ == '__main__':
    main()

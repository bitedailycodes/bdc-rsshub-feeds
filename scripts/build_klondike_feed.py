#!/usr/bin/env python3
"""Extract Klondike reward links from RSSHub Facebook Reels RSS; no social login."""
import html
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCE = Path(sys.argv[1] if len(sys.argv) > 1 else 'reels.xml')
DEST = Path('site/klondike.xml')
MAIN = re.compile(r'https://klonegift\.onelink\.me/KjKv/([A-Za-z0-9]+)')
ALT = re.compile(r'https://l\.vizor-games\.com/([A-Za-z0-9]+)')
REEL = re.compile(r'^https://(?:www\.)?facebook\.com/reel/\d+/?$')

root = ET.parse(SOURCE).getroot()
items = root.findall('./channel/item')
if not items:
    raise SystemExit('BLOCKED: zero RSSHub reels; keep previous GitHub Pages feed')

rewards = {}
for item in items:
    post = (item.findtext('link') or '').strip()
    if not REEL.fullmatch(post):
        continue
    # RSSHub renders HTML-escaped links inside description. Unescape repeatedly.
    desc = item.findtext('description') or ''
    for _ in range(3):
        desc = html.unescape(desc)
    primary = MAIN.search(desc)
    if not primary:
        continue
    token = primary.group(1)
    pub_date = (item.findtext('pubDate') or '').strip()
    if not pub_date:
        continue
    alternative = ALT.search(desc)
    rewards.setdefault(token, dict(token=token, date=pub_date, post=post,
                                   main=f'https://klonegift.onelink.me/KjKv/{token}',
                                   alt=alternative.group(0) if alternative else ''))

if not rewards:
    raise SystemExit('BLOCKED: no validated Klondike gifts; keep previous published feed')

rss = ET.Element('rss', version='2.0')
channel = ET.SubElement(rss, 'channel')
for tag, value in [('title', 'Klondike Adventures — official Facebook Reels rewards'),
                   ('link', 'https://www.facebook.com/KlondikeAdventuresGame/reels/'),
                   ('description', 'Validated gift URLs observed in official Facebook Reels; claimability unverified.')]:
    ET.SubElement(channel, tag).text = value

for reward in rewards.values():
    node = ET.SubElement(channel, 'item')
    ET.SubElement(node, 'title').text = 'Klondike Adventures Bonus Gift'
    ET.SubElement(node, 'link').text = reward['post']
    ET.SubElement(node, 'guid', isPermaLink='false').text = f"kd:gift:kjkv/{reward['token']}"
    ET.SubElement(node, 'pubDate').text = reward['date']
    # Plain text URLs: easy for existing parsers to extract; no media embeds.
    ET.SubElement(node, 'description').text = '\n'.join(x for x in [reward['main'], reward['alt']] if x)

DEST.parent.mkdir(parents=True, exist_ok=True)
ET.ElementTree(rss).write(DEST, encoding='utf-8', xml_declaration=True)
Path('site/index.html').write_text('<!doctype html><html><body><h1>BiteDailyCodes RSS feeds</h1><p><a href="klondike.xml">Klondike Adventures gift feed</a></p></body></html>', encoding='utf-8')
print(f'VALIDATED: {len(items)} reels; {len(rewards)} unique gifts; {sum(bool(r["alt"]) for r in rewards.values())} paired alternatives')
print('NOTE: RSS dates are source-provided; in-game claimability not tested')

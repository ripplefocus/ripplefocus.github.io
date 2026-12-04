#!/usr/bin/env python3
"""Whole-site consistency check to run after every release.

Checks against version.json:
  * every 64 hex digit string on a page, in llms*.txt or README is a known value
    (APK sha256, IPA sha256, or the signing certificate sha256 in llms-full.txt)
  * abbreviated checksums like 4bb98d68...f54871e match the current APK
  * APK size labels near the current size (for example 11.40 MB) equal the current size
  * the current version string appears in llms.txt and README
  * titles and descriptions: no version numbers, titles <= 65 chars (en) or 40 (zh),
    descriptions <= 165 chars (en) or 110 (zh)
  * sitemap lastmod and page update dates are current (runs update_dates.py --check)
Exit code 1 when anything is wrong. Usage: python3 _tools/check_site.py
"""
import glob
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
problems = []
ver = json.load(open(os.path.join(ROOT, 'version.json'), encoding='utf-8'))
apk, ipa = ver['sha256'], ver['ipaSha256']
mib = '%.2f' % (ver['apkSizeBytes'] / 2 ** 20)
known = {apk, ipa}
CERT = 'cdd6dc8607ac787b0ba29cbce1f77a41d03e2519aa56659376d9070f241006a1'
known.add(CERT)

files = [p for p in glob.glob(os.path.join(ROOT, '**', '*'), recursive=True)
         if os.path.isfile(p) and p.endswith(('.html', '.txt', '.md', '.json', '.xml'))
         and '/.git/' not in p]
for p in files:
    rel = os.path.relpath(p, ROOT)
    if rel == 'version.json':
        continue
    t = open(p, encoding='utf-8', errors='ignore').read()
    for h in set(re.findall(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])', t)):
        if h not in known:
            problems.append('%s: unknown 64 hex value %s...' % (rel, h[:8]))
    for pre, suf in set(re.findall(r'(?<![0-9a-f])([0-9a-f]{8})\.\.\.([0-9a-f]{6,7})(?![0-9a-f])', t)):
        if not (apk.startswith(pre) and apk.endswith(suf)) and not (ipa.startswith(pre) and ipa.endswith(suf)):
            problems.append('%s: abbreviated checksum %s...%s matches nothing' % (rel, pre, suf))
    for size in set(re.findall(r'(\d+\.\d+) ?MB', t)):
        if abs(float(size) - float(mib)) < 1.0 and size != mib:
            problems.append('%s: size label %s MB, current APK is %s MB' % (rel, size, mib))

for rel in ('llms.txt', 'README.md'):
    t = open(os.path.join(ROOT, rel), encoding='utf-8').read()
    if ver['version'] not in t:
        problems.append('%s: current version %s not mentioned' % (rel, ver['version']))

for p in glob.glob(os.path.join(ROOT, '**', 'index.html'), recursive=True):
    rel = os.path.relpath(p, ROOT)
    if '/.git/' in p or rel.startswith('_tools'):
        continue
    h = open(p, encoding='utf-8').read()
    lang = re.search(r'<html[^>]*lang="([^"]*)"', h).group(1)
    t = html.unescape(re.search(r'<title>(.*?)</title>', h, re.S).group(1))
    d = html.unescape(re.search(r'name="description" content="(.*?)"', h, re.S).group(1))
    tl, dl = (65, 165) if lang == 'en' else (40, 110)
    if re.search(r'\bv?0\.1\.\d+', t + d):
        problems.append('%s: version number in title or description' % rel)
    if len(t) > tl:
        problems.append('%s: title %d chars' % (rel, len(t)))
    if len(d) > dl:
        problems.append('%s: description %d chars' % (rel, len(d)))

r = subprocess.run([sys.executable, os.path.join(ROOT, '_tools', 'update_dates.py'), '--check'], capture_output=True, text=True)
if r.returncode != 0:
    problems.append('update dates is stale, run: python3 _tools/update_dates.py')

for p in problems:
    print(p)
print('%d problem(s)' % len(problems))
sys.exit(1 if problems else 0)

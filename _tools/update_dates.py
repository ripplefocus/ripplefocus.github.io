#!/usr/bin/env python3
"""Keep page update dates honest.

For every page (<dir>/index.html) this script
  1. puts a visible "Last updated" line before <footer>,
  2. sets schema.org dateModified in the page's JSON-LD,
  3. rewrites <lastmod> in sitemap.xml.

The date of a file is the day it last changed:
  * if the file differs from HEAD (ignoring the date lines this script writes),
    the date is today, so run it after editing pages and before committing;
  * otherwise it is the date of the last commit that touched the file, skipping
    commits whose message contains [lastmod-skip] (used for site-wide
    maintenance such as the title and description rewrite).

Usage (from anywhere):
  python3 _tools/update_dates.py            # write changes
  python3 _tools/update_dates.py --check    # report only, exit 1 if anything would change
  python3 _tools/update_dates.py --asof-head  # ignore uncommitted edits, use git history only
"""
import datetime
import glob
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BASE = 'https://ripplefocus.github.io'
ARGS = set(sys.argv[1:])
CHECK = '--check' in ARGS
ASOF_HEAD = '--asof-head' in ARGS
TODAY = datetime.date.today().isoformat()

LABEL = {'en': 'Last updated: ', 'zh-CN': '最后更新：', 'zh-Hant': '最後更新：'}
VIS_RE = re.compile(r'<!--updated-->.*?<!--/updated-->\n?', re.S)
LD_RE = re.compile(r'<!--ld-date-->.*?<!--/ld-date-->\n?', re.S)
DM_RE = re.compile(r'("dateModified"\s*:\s*")[^"]*(")')


def git(*args):
    return subprocess.run(['git', '-C', ROOT] + list(args), capture_output=True, text=True).stdout


def normalize(text):
    text = VIS_RE.sub('', text)
    text = LD_RE.sub('', text)
    return DM_RE.sub(r'\1X\2', text)


def head_text(rel):
    r = subprocess.run(['git', '-C', ROOT, 'show', 'HEAD:' + rel], capture_output=True)
    return r.stdout.decode('utf-8', 'ignore') if r.returncode == 0 else None


_cache = {}


def date_for(rel):
    if rel in _cache:
        return _cache[rel]
    full = os.path.join(ROOT, rel)
    result = None
    if not ASOF_HEAD:
        old = head_text(rel)
        try:
            cur = open(full, encoding='utf-8').read()
        except UnicodeDecodeError:
            cur = None
        if old is None or cur is None or normalize(cur) != normalize(old):
            result = TODAY
    if result is None:
        d = git('log', '-1', '--format=%cs', '--grep=\\[lastmod-skip\\]', '--invert-grep', '--', rel).strip()
        result = d or TODAY
    _cache[rel] = result
    return result


def update_page(rel):
    full = os.path.join(ROOT, rel)
    src = open(full, encoding='utf-8').read()
    date = date_for(rel)
    h = VIS_RE.sub('', src)
    h = LD_RE.sub('', h)
    lang = (re.search(r'<html[^>]*lang="([^"]*)"', h) or [None, 'en'])[1]
    label = LABEL.get(lang, LABEL['en'])
    # visible line
    line = ('<!--updated--><p class="page-updated" style="text-align:center;font-size:13px;'
            'color:#8C99AD;margin:18px 0 0">%s<time datetime="%s">%s</time></p><!--/updated-->\n'
            % (label, date, date))
    if '<footer' not in h:
        raise SystemExit('no <footer> in ' + rel)
    h = h.replace('<footer', line + '<footer', 1)
    # structured data
    if DM_RE.search(h):
        h = DM_RE.sub(lambda m: m.group(1) + date + m.group(2), h)
    else:
        canon = re.search(r'<link\s+rel="canonical"\s+href="([^"]*)"', h).group(1)
        title = html.unescape(re.search(r'<title>(.*?)</title>', h, re.S).group(1))
        data = {"@context": "https://schema.org", "@type": "WebPage", "@id": canon + "#webpage",
                "url": canon, "name": title, "inLanguage": lang, "dateModified": date}
        block = '<!--ld-date--><script type="application/ld+json">%s</script><!--/ld-date-->\n' % json.dumps(data, ensure_ascii=False)
        h = h.replace('</head>', block + '</head>', 1)
    return src, h


def loc_to_rel(loc):
    p = loc[len(BASE):] if loc.startswith(BASE) else None
    if p is None:
        return None
    if p.endswith('/'):
        p += 'index.html'
    return p.lstrip('/')


def update_sitemap():
    path = os.path.join(ROOT, 'sitemap.xml')
    src = open(path, encoding='utf-8').read()

    def fix(m):
        block = m.group(0)
        loc = re.search(r'<loc>(.*?)</loc>', block).group(1)
        rel = loc_to_rel(loc)
        if not rel or not os.path.exists(os.path.join(ROOT, rel)):
            return block
        d = date_for(rel)
        if '<lastmod>' in block:
            return re.sub(r'<lastmod>.*?</lastmod>', '<lastmod>%s</lastmod>' % d, block)
        return block.replace('</loc>', '</loc>\n    <lastmod>%s</lastmod>' % d, 1)

    return src, re.sub(r'<url>.*?</url>', fix, src, flags=re.S)


def main():
    changed = []
    pages = sorted(glob.glob(os.path.join(ROOT, '**', 'index.html'), recursive=True))
    pages = [os.path.relpath(p, ROOT) for p in pages if '/.git/' not in p and '/_tools/' not in p]
    for rel in pages:
        old, new = update_page(rel)
        if old != new:
            changed.append(rel)
            if not CHECK:
                open(os.path.join(ROOT, rel), 'w', encoding='utf-8').write(new)
    old, new = update_sitemap()
    if old != new:
        changed.append('sitemap.xml')
        if not CHECK:
            open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(new)
    print('%s %d file(s)' % ('would change' if CHECK else 'updated', len(changed)))
    if CHECK and changed:
        for c in changed[:20]:
            print('  ' + c)
        sys.exit(1)


if __name__ == '__main__':
    main()

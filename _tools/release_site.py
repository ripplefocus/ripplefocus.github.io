#!/usr/bin/env python3
"""Site update for a new Android release of Ripple.

Only the places that mean "the latest Android version" are moved to the new
version. Version numbers that say when a feature came out, what a version
changed, or what a version was checked against stay as they are.

How it decides:
  * _tools/latest_spots.json lists every place that means "latest". Each place
    is stored as file + the text around the version number (digits masked).
  * History entries (FAQ "改了什么 / What changed", llms "New in", "came out on",
    "在 ... 发布") are never touched. A new entry is added for the new version.
  * Any other mention of the old version is not changed. It is listed so a
    person can decide. With --accept-new, a new mention that has no "added /
    since / tested" style wording is treated as latest and saved to the list.

Usage (run from the site repo root, see _tools/RELEASE.md):
  python3 _tools/release_site.py --version 0.1.39 --code 74 \
      --date 2026-12-10 --notes /path/notes-0.1.39.json \
      --release-json /path/rel-0.1.39.json --apk /path/ripple-v0.1.39.apk \
      --sha <sha256> [--accept-new] [--dry-run]
  python3 _tools/release_site.py --init-spots     # rebuild the list from the current site
"""
import argparse, glob, html, json, os, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPOTS = ROOT / '_tools' / 'latest_spots.json'
EXT = ('.html', '.txt', '.md', '.xml')
CTX = 20
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December']
# wording that marks a version as "when something came out / was tested"
PINNED_WORDS = re.compile(
    r'加了|新增|新加|增加了|加入|起|开始|改成|改为|修复|修了|修好|这一版|本版|测过|测试|验证|真机|模拟器|'
    r'及以上|及更早|核对|发布|[Aa]dd(s|ed)|[Ss]ince|[Ff]rom v|[Nn]ew in|[Tt]ested|[Ee]mulator|[Ff]ix(es|ed)|'
    r'[Ii]ntroduc|or later|or newer|and later|earlier|checked|released|came out')


def text_files():
    out = []
    for f in glob.glob(str(ROOT / '**' / '*'), recursive=True):
        rel = os.path.relpath(f, ROOT)
        if os.path.isfile(f) and rel.endswith(EXT) and not rel.startswith(('dl/', '_tools/', '.git/')):
            out.append(rel)
    return sorted(out)


def mask(t):
    return re.sub(r'\d', '#', t)


def key(rel, s, a, b):
    return rel + '\x1f' + mask(s[max(0, a - CTX):a]) + '\x1f' + mask(s[b:b + CTX])


def is_history(s, a, b, v):
    w = s[max(0, a - 40):b + 40]
    ev = re.escape(v)
    return bool(re.search(
        rf'v{ev} 改了什么|What changed in Android v{ev}|New in Android v{ev}|Android v{ev} came out on|'
        rf'安卓 v{ev} 在 \d{{4}} 年 \d+ 月 \d+ 日发布|releases/tag/v{ev}\b(?!\?ref)', w))


def occurrences(s, v):
    return [(m.start(), m.end()) for m in re.finditer(r'(?<![\d.])' + re.escape(v) + r'(?![\d])', s)]


def init_spots(v):
    keys = set()
    for rel in text_files():
        if rel == 'version.json':
            continue
        s = (ROOT / rel).read_text(encoding='utf-8')
        for a, b in occurrences(s, v):
            if not is_history(s, a, b, v):
                keys.add(key(rel, s, a, b))
    SPOTS.write_text(json.dumps(sorted(keys), ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
    print(f'{len(keys)} latest spots saved for v{v}')


def sentence(s, a, b):
    """The sentence around a mention, cut at 。！？ <> quotes and line breaks."""
    stop = '。！？<>"\n'
    i = a
    while i > 0 and s[i - 1] not in stop and a - i < 300:
        i -= 1
    j = b
    while j < len(s) and s[j] not in stop and j - b < 300 and not (s[j] == '.' and s[j + 1:j + 2] in (' ', '')):
        j += 1
    return s[i:j]


def zh_date(iso):
    y, m, d = iso.split('-'); return f'{int(y)} 年 {int(m)} 月 {int(d)} 日'


def en_date(iso):
    y, m, d = iso.split('-'); return f'{MONTHS[int(m) - 1]} {int(d)}, {y}'


def J(t):
    return json.dumps(t, ensure_ascii=False)[1:-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version'); ap.add_argument('--code', type=int); ap.add_argument('--date')
    ap.add_argument('--notes'); ap.add_argument('--release-json'); ap.add_argument('--apk'); ap.add_argument('--sha')
    ap.add_argument('--accept-new', action='store_true'); ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--init-spots', action='store_true')
    a = ap.parse_args()
    old = json.loads((ROOT / 'version.json').read_text(encoding='utf-8'))
    OLD, OLD_CODE, OLD_SIZE, OLD_SHA = old['version'], old['versionCode'], old['apkSizeBytes'], old['sha256']
    if a.init_spots:
        return init_spots(OLD)
    for k in ('version', 'code', 'date', 'notes', 'sha'):
        if getattr(a, k) is None:
            sys.exit(f'missing --{k}')
    NEW, CODE, ISO = a.version, a.code, a.date
    SIZE = Path(a.apk).stat().st_size if a.apk else int(json.loads(Path(a.release_json).read_text())['assets'][0]['size'])
    N = json.loads(Path(a.notes).read_text(encoding='utf-8'))
    # notes json: zh (FAQ answer body), en (FAQ answer body), zh_home, en_home (one line each), llms_full (one line)
    ZH_Q, EN_Q = f'安卓 v{NEW} 改了什么？', f'What changed in Android v{NEW}?'
    ZH_A = (f'安卓 v{NEW} 在 {zh_date(ISO)}发布。' + N['zh'] +
            '这次只更新安卓，iPhone 版仍是 v0.1.5。签名证书没有变，已经装了旧版的可以在「设置 › 关于 › 检查更新」里直接升级。')
    EN_A = (f'Android v{NEW} came out on {en_date(ISO)}. ' + N['en'] +
            ' This update is Android only; the iPhone app is still v0.1.5. The signing certificate is unchanged, so older installs can update from Settings › About › Check for updates.')
    ZH_HOME = f'安卓 v{NEW}：' + N['zh_home'] + 'iPhone 可下载版仍为 v0.1.5。'
    EN_HOME = f'Android v{NEW}: ' + N['en_home'] + ' The iPhone download stays at v0.1.5.'
    FULL = f'- **New in Android v{NEW}** ({ISO}): ' + N['llms_full'] + ' Android only, iPhone stays v0.1.5.\n'
    for t in (ZH_A, EN_A, ZH_HOME, EN_HOME, FULL):
        if '—' in t or '"' in t:
            sys.exit('notes must not contain em dashes or straight double quotes: ' + t[:60])

    spots = set(json.loads(SPOTS.read_text(encoding='utf-8')))
    mb_old, mb_new = f'{OLD_SIZE / 1048576:.2f} MB', f'{SIZE / 1048576:.2f} MB'
    report_left, report_new, changed = [], [], []
    for rel in text_files():
        p = ROOT / rel
        s = p.read_text(encoding='utf-8'); o = s
        if rel == 'version.json':
            continue
        hits = []
        for x, y in occurrences(s, OLD):
            if is_history(s, x, y, OLD):
                continue
            k = key(rel, s, x, y)
            if k in spots:
                hits.append((x, y))
            else:
                w = s[max(0, x - 60):y + 60]
                if a.accept_new and not PINNED_WORDS.search(sentence(s, x, y)):
                    hits.append((x, y)); spots.add(k); report_new.append((rel, w.replace('\n', ' ')))
                else:
                    report_left.append((rel, w.replace('\n', ' ')))
        for x, y in sorted(hits, reverse=True):
            s = s[:x] + NEW + s[y:]
        ev = re.escape(NEW)
        s = s.replace(OLD_SHA, a.sha).replace(f'{OLD_SHA[:8]}...{OLD_SHA[-7:]}', f'{a.sha[:8]}...{a.sha[-7:]}').replace(f'{OLD_SIZE:,}', f'{SIZE:,}').replace(str(OLD_SIZE), str(SIZE)).replace(mb_old, mb_new)
        s = re.sub(rf'ripple-{ev}\+\d+\.apk', f'ripple-{NEW}+{CODE}.apk', s)
        s = re.sub(rf'v{ev}（\d{{4}}-\d\d-\d\d）', f'v{NEW}（{ISO}）', s)
        s = re.sub(rf'v{ev} \(\d{{4}}-\d\d-\d\d\)', f'v{NEW} ({ISO})', s)
        s = re.sub(rf'v{ev}（\d{{4}} 年 \d+ 月 \d+ 日）', f'v{NEW}（{zh_date(ISO)}）', s)
        s = re.sub(rf'v{ev}，\d{{4}} 年 \d+ 月 \d+ 日发布', f'v{NEW}，{zh_date(ISO)}发布', s)
        s = re.sub(rf'v{ev} \((?:{"|".join(MONTHS)}) \d+, \d{{4}}\)', f'v{NEW} ({en_date(ISO)})', s)
        s = re.sub(rf'v{ev}, released on (?:{"|".join(MONTHS)}) \d+, \d{{4}}', f'v{NEW}, released on {en_date(ISO)}', s)
        s = re.sub(rf'(v{ev} · [\d.]+ MB · )\d{{4}}-\d\d-\d\d 更新', rf'\g<1>{ISO} 更新', s)
        s = re.sub(rf'(v{ev} · [\d.]+ MB · )Updated \d{{4}}-\d\d-\d\d', rf'\g<1>Updated {ISO}', s)
        s = re.sub(rf'`v{ev}` \(`versionCode: \d+`, updated \d{{4}}-\d\d-\d\d\)', f'`v{NEW}` (`versionCode: {CODE}`, updated {ISO})', s)
        s = re.sub(r'("softwareVersion": "' + ev + r'", "datePublished": ")\d{4}-\d\d-\d\d', rf'\g<1>{ISO}', s)
        # new history entries
        if rel == 'faq/index.html':
            q = f'{{"@type": "Question", "name": "安卓 v{OLD} 改了什么？"'
            assert s.count(q) == 1, rel
            s = s.replace(q, '{"@type": "Question", "name": "%s", "acceptedAnswer": {"@type": "Answer", "text": "%s"}}, ' % (ZH_Q, J(ZH_A)) + q)
            h = f'<details><summary>安卓 v{OLD} 改了什么？</summary>'
            assert s.count(h) == 1, rel
            s = s.replace(h, f'<details><summary>{ZH_Q}</summary><p>{html.escape(ZH_A, quote=False)}</p></details>' + h)
        if rel == 'en/faq/index.html':
            q = f'{{"@type": "Question", "name": "What changed in Android v{OLD}?"'
            assert s.count(q) == 1, rel
            s = s.replace(q, '{"@type": "Question", "name": "%s", "acceptedAnswer": {"@type": "Answer", "text": "%s"}}, ' % (EN_Q, J(EN_A)) + q)
            h = f'<details><summary>What changed in Android v{OLD}?</summary>'
            assert s.count(h) == 1, rel
            s = s.replace(h, f'<details><summary>{EN_Q}</summary><p>{html.escape(EN_A, quote=False)}</p></details>' + h)
        if rel == 'llms.txt':
            for qq, block in ((f'- **Q: What changed in Android v{OLD}?**', f'- **Q: {EN_Q}**\n  A: {EN_A}\n'),
                              (f'- **问：安卓 v{OLD} 改了什么？**', f'- **问：{ZH_Q}**\n  答：{ZH_A}\n')):
                assert s.count(qq) == 1, (rel, qq)
                s = s.replace(qq, block + qq)
        if rel == 'llms-full.txt':
            m = f'- **New in Android v{OLD}**'
            assert s.count(m) == 1, rel
            s = s.replace(m, FULL + m)
        if rel == 'index.html':
            s, n1 = re.subn(r'("releaseNotes": ")安卓 v[\d.]+：(?:[^"\\]|\\.)*', lambda m: m.group(1) + J(ZH_HOME), s)
            s, n2 = re.subn(r'(font-size:14px">)安卓 v[\d.]+：[^<]*', lambda m: m.group(1) + html.escape(ZH_HOME, quote=False), s)
            assert n1 == 1 and n2 == 1, (rel, n1, n2)
        if rel == 'en/index.html':
            s, n1 = re.subn(r'("releaseNotes": ")Android v[\d.]+: (?:[^"\\]|\\.)*', lambda m: m.group(1) + J(EN_HOME), s)
            s, n2 = re.subn(r'(font-size:14px">)Android v[\d.]+: [^<]*', lambda m: m.group(1) + html.escape(EN_HOME, quote=False), s)
            assert n1 == 1 and n2 == 1, (rel, n1, n2)
        if s.count('—') > o.count('—'):
            sys.exit(f'em dash introduced in {rel}')
        if s != o:
            changed.append(rel)
            if not a.dry_run:
                p.write_text(s, encoding='utf-8')
    if not a.dry_run:
        if a.apk:
            for name in (f'ripple-v{NEW}.apk', f'ripple-{NEW}+{CODE}.apk', 'ripple-latest.apk'):
                shutil.copy2(a.apk, ROOT / 'dl' / name)
        if a.release_json:
            out = dict(json.loads(Path(a.release_json).read_text(encoding='utf-8')))
            out.update({'version': NEW, 'versionCode': CODE, 'apkSizeBytes': SIZE, 'sha256': a.sha,
                        'downloadUrl': f'https://ripplefocus.github.io/dl/ripple-v{NEW}.apk',
                        'mirrors': [f'https://ripplefocus.github.io/dl/ripple-v{NEW}.apk',
                                    f'https://gh-proxy.com/https://github.com/ripplefocus/ripplefocus.github.io/releases/download/v{NEW}/ripple-v{NEW}.apk',
                                    f'https://github.com/ripplefocus/ripplefocus.github.io/releases/download/v{NEW}/ripple-v{NEW}.apk',
                                    f'https://github.com/tumingke0/ripple/releases/download/v{NEW}/ripple-v{NEW}.apk']})
            for k in ('iosVersion', 'iosDownloadUrl', 'ipaSha256', 'ipaSizeBytes', 'iosMirrors'):
                if k in old:
                    out[k] = old[k]
            (ROOT / 'version.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        SPOTS.write_text(json.dumps(sorted(spots), ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
    print(f'v{OLD} -> v{NEW}: {len(changed)} files {"would change" if a.dry_run else "changed"}')
    if report_new:
        print(f'\n{len(report_new)} new mentions treated as latest (--accept-new):')
        for r, w in report_new:
            print(f'  {r}: {w}')
    if report_left:
        print(f'\n{len(report_left)} mentions of v{OLD} left unchanged. Check each one: if it means the latest version, '
              f'change it by hand (or rerun with --accept-new); if it says when something came out, leave it.')
        for r, w in report_left:
            print(f'  {r}: {w}')


if __name__ == '__main__':
    main()

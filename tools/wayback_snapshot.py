"""Save an archived cvta.us homepage (HTML + stylesheets + images) from the Wayback Machine,
so it can be screenshotted or viewed offline.

    python tools/wayback_snapshot.py 20160215210255 out/2016
    python tools/wayback_snapshot.py 20201027172040 out/2020 --extra-css https://.../style.css

Scripts are removed (archived JS is usually broken), lazy-loaded images are made eager and
Elementor's "invisible until animated" content is forced visible.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = "Mozilla/5.0 (compatible; cvta-docs-snapshot/1.0)"
WB = "https://web.archive.org/web/{ts}id_/{url}"
CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", re.I)
CSS_IMPORT_RE = re.compile(r"@import\s+(['\"])([^'\"]+)\1", re.I)


def fetch(url: str, ts: str, tries: int = 5, direct: bool = False) -> bytes | None:
    target = url if direct or url.startswith("https://web.archive.org/") else WB.format(ts=ts, url=url)
    for i in range(tries):
        try:
            req = urllib.request.Request(target, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":  # the archive sometimes serves gzip regardless
                data = gzip.decompress(data)
            return data
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 410):
                return None
        except Exception:
            pass
        time.sleep(5 * (i + 1))
    return None


class Snapshot:
    def __init__(self, ts: str, out: Path, site: str):
        self.ts, self.out, self.site = ts, out, site
        self.assets = out / "assets"
        self.assets.mkdir(parents=True, exist_ok=True)
        self.saved: dict[str, str | None] = {}

    def local_name(self, url: str, default_ext: str) -> str:
        path = urllib.parse.urlparse(url).path
        ext = Path(path).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext or ""):
            ext = default_ext
        return hashlib.sha1(url.encode()).hexdigest()[:16] + ext

    def save(self, url: str, kind: str, direct: bool = False) -> str | None:
        """Download url into assets/, returning its path relative to assets/."""
        if url in self.saved:
            return self.saved[url]
        self.saved[url] = None
        data = fetch(url, self.ts, direct=direct)
        if data is None:
            print(f"  missing: {url}", file=sys.stderr)
            return None
        name = self.local_name(url, ".css" if kind == "css" else ".bin")
        if kind == "css":
            text = data.decode("utf-8", "replace")
            text = self.rewrite_css(text, url, prefix="")
            (self.assets / name).write_text(text, encoding="utf-8")
        else:
            (self.assets / name).write_bytes(data)
        self.saved[url] = name
        return name

    def rewrite_css(self, css: str, base: str, prefix: str) -> str:
        def imp(m):
            u = urllib.parse.urljoin(base, m.group(2))
            n = self.save(u, "css")
            return f'@import "{prefix}{n}"' if n else m.group(0)

        css = CSS_IMPORT_RE.sub(imp, css)
        urls = {m.group(2) for m in CSS_URL_RE.finditer(css) if not m.group(2).startswith("data:")}
        resolved = {u: urllib.parse.urljoin(base, u) for u in urls}
        with ThreadPoolExecutor(3) as ex:
            names = dict(zip(resolved, ex.map(lambda u: self.save(u, "bin"), resolved.values())))

        def rep(m):
            n = names.get(m.group(2))
            return f'url("{prefix}{n}")' if n else m.group(0)

        return CSS_URL_RE.sub(rep, css)

    def run(self, extra_css: list[str]) -> Path:
        html = None
        for scheme in ("https://", "http://"):
            data = fetch(f"{scheme}{self.site}/", self.ts)
            if data:
                html = data.decode("utf-8", "replace")
                base = f"{scheme}{self.site}/"
                break
        if html is None:
            raise SystemExit("could not fetch the archived homepage")
        m = re.search(r"<base\s+href=[\"']([^\"']+)", html, re.I)
        if m:
            base = urllib.parse.urljoin(base, m.group(1))
            html = re.sub(r"<base\s[^>]*>", "", html, flags=re.I)

        # drop scripts
        html = re.sub(r"<script\b.*?</script\s*>", "", html, flags=re.I | re.S)
        html = re.sub(r"<script\b[^>]*/>", "", html, flags=re.I)

        # stylesheets
        def link(m):
            tag = m.group(0)
            if not re.search(r"rel=[\"']?[^\"'>]*stylesheet", tag, re.I):
                return tag
            h = re.search(r"href=([\"'])(.*?)\1", tag, re.I)
            if not h:
                return tag
            n = self.save(urllib.parse.urljoin(base, h.group(2).replace("&amp;", "&")), "css")
            return tag.replace(h.group(0), f'href="assets/{n}"') if n else ""

        html = re.sub(r"<link\b[^>]*>", link, html, flags=re.I)

        # lazy images: promote data-src / data-lazy-src
        html = re.sub(r"\s(?:data-lazy-src|data-src)=([\"'])(.*?)\1", r" src=\1\2\1", html, flags=re.I)
        html = re.sub(r"\s(?:data-lazy-srcset|data-srcset)=([\"'])(.*?)\1", r" srcset=\1\2\1", html, flags=re.I)
        html = re.sub(r"\ssrcset=([\"']).*?\1", "", html, flags=re.I)

        # images
        srcs = set(re.findall(r"<img\b[^>]*?\ssrc=[\"']([^\"']+)", html, re.I))
        srcs = {s for s in srcs if not s.startswith("data:")}
        resolved = {s: urllib.parse.urljoin(base, s.replace("&amp;", "&")) for s in srcs}
        with ThreadPoolExecutor(3) as ex:
            names = dict(zip(resolved, ex.map(lambda u: self.save(u, "bin"), resolved.values())))
        for s, n in names.items():
            if n:
                html = html.replace(f'src="{s}"', f'src="assets/{n}"').replace(f"src='{s}'", f"src='assets/{n}'")

        # inline <style> blocks and style="" attributes
        html = re.sub(
            r"(<style\b[^>]*>)(.*?)(</style>)",
            lambda m: m.group(1) + self.rewrite_css(m.group(2), base, "assets/") + m.group(3),
            html,
            flags=re.I | re.S,
        )
        html = re.sub(
            r"(\sstyle=)([\"'])(.*?)\2",
            lambda m: m.group(1) + m.group(2) + self.rewrite_css(m.group(3), base, "assets/") + m.group(2),
            html,
            flags=re.I | re.S,
        )

        fixes = [
            ".elementor-invisible{visibility:visible!important;opacity:1!important}",
            ".animated,.wow{visibility:visible!important;animation:none!important}",
        ]
        extra = "".join(
            f'<link rel="stylesheet" href="assets/{n}">' for n in (self.save(u, "css", direct=True) for u in extra_css) if n
        )
        inject = extra + "<style>" + "".join(fixes) + "</style>"
        html = re.sub(r"</head>", inject + "</head>", html, count=1, flags=re.I) if re.search(r"</head>", html, re.I) else inject + html

        out = self.out / "index.html"
        out.write_text(html, encoding="utf-8")
        ok = sum(1 for v in self.saved.values() if v)
        print(f"{self.ts}: saved {ok}/{len(self.saved)} assets -> {out}")
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timestamp")
    ap.add_argument("out")
    ap.add_argument("--site", default="cvta.us")
    ap.add_argument("--extra-css", action="append", default=[], help="extra stylesheet URL (fetched directly)")
    a = ap.parse_args()
    Snapshot(a.timestamp, Path(a.out), a.site).run(a.extra_css)


if __name__ == "__main__":
    main()

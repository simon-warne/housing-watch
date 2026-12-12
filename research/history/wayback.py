"""Polite Wayback Machine helpers for the history research (not part of the watcher).

cdx:   python research/history/wayback.py cdx <url> <out.tsv> [matchType]
fetch: python research/history/wayback.py fetch <list.tsv> <outdir> [grep]

The list is CDX rows "timestamp<TAB>original<TAB>digest". One request per PAUSE
seconds, raw bytes (`id_`), resumable (existing files are skipped), identical
digests downloaded once.
"""

import hashlib
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "housing-watch-history-research/0.1 (personal research; polite, 1 req/3s)"
PAUSE = 3.0


def get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):  # permanent: the archive has no such capture
                raise RuntimeError(f"{url}: {e}") from e
            err = e
            time.sleep(PAUSE * (4 * (i + 1)))
            continue
        except Exception as e:  # noqa: BLE001 - retry timeouts and the like
            err = e
            time.sleep(PAUSE * (4 * (i + 1)))
    raise RuntimeError(f"{url}: {err}")


def cdx(url: str, out: str, match: str = "prefix") -> None:
    q = urllib.parse.urlencode(
        {
            "url": url,
            "matchType": match,
            "output": "json",
            "fl": "timestamp,original,digest,statuscode,mimetype",
            "filter": "statuscode:200",
            "limit": "500000",
        }
    )
    rows = json.loads(get("https://web.archive.org/cdx/search/cdx?" + q) or b"[]")
    with open(out, "w") as f:
        for ts, orig, dig, *_ in rows[1:]:
            f.write(f"{ts}\t{orig}\t{dig}\n")
    print(f"{url}: {max(len(rows) - 1, 0)} rows -> {out}")


def name(ts: str, orig: str) -> str:
    return f"{ts}_{hashlib.sha1(orig.encode()).hexdigest()[:10]}"


def fetch(listfile: str, outdir: str, grep: str = "") -> None:
    out = pathlib.Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    rows = [ln.rstrip("\n").split("\t") for ln in open(listfile) if ln.strip()]
    rows = [r for r in rows if grep in r[1]]
    seen: set[str] = set()
    done = skipped = failed = 0
    index = open(out / "index.tsv", "a")
    for ts, orig, dig in rows:
        if dig in seen:
            skipped += 1
            continue
        seen.add(dig)
        fn = out / name(ts, orig)
        if fn.exists():
            continue
        t0 = time.monotonic()
        try:
            body = get(f"https://web.archive.org/web/{ts}id_/{orig}")
        except RuntimeError as e:
            failed += 1
            print("FAIL", e, flush=True)
            time.sleep(PAUSE)
            continue
        fn.write_bytes(body)
        index.write(f"{fn.name}\t{ts}\t{orig}\t{dig}\n")
        index.flush()
        done += 1
        if done % 25 == 0:
            print(f"{done} fetched, {skipped} dup, {failed} failed", flush=True)
        time.sleep(max(0.0, PAUSE - (time.monotonic() - t0)))  # >= PAUSE between starts
    print(f"DONE {listfile}: {done} fetched, {skipped} dup, {failed} failed", flush=True)


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    {"cdx": cdx, "fetch": fetch}[cmd](*args)

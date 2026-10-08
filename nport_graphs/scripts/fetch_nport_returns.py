"""
Download only the tables needed for monthly fund returns from past SEC N-PORT quarterly data sets.

Each quarterly zip is ~0.5 GB, but we only need SUBMISSION.tsv, FUND_REPORTED_INFO.tsv and
MONTHLY_TOTAL_RETURN.tsv (a few MB). SEC's server supports HTTP range requests, so this reads the zip's
directory and those three members directly, without downloading the whole archive.

    python scripts/fetch_nport_returns.py --quarters 2024q1 2024q2 ... 2026q1 --out data/nport_history
"""

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/{q}_nport.zip"
TABLES = ["SUBMISSION.tsv", "FUND_REPORTED_INFO.tsv", "MONTHLY_TOTAL_RETURN.tsv"]
USER_AGENT = "etf-graphs-research-script admin@example.com"   # SEC asks scripts to identify themselves


class HttpRangeFile(io.RawIOBase):
    """Read-only, seekable file over HTTP using Range requests (enough for zipfile)."""

    def __init__(self, url, block=1 << 20):
        self.url, self.block, self.pos = url, block, 0
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req) as r:
            self.size = int(r.headers["Content-Length"])
        self.buf_start, self.buf = 0, b""

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def _fetch(self, start, end):
        req = urllib.request.Request(self.url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end - 1}"})
        with urllib.request.urlopen(req) as r:
            return r.read()

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        lo, hi = self.pos, self.pos + n
        if not (self.buf_start <= lo and hi <= self.buf_start + len(self.buf)):
            self.buf_start = lo
            self.buf = self._fetch(lo, min(self.size, max(hi, lo + self.block)))
        out = self.buf[lo - self.buf_start: hi - self.buf_start]
        self.pos += len(out)
        return out


def fetch_quarter(q, out_root):
    dest = Path(out_root) / f"{q}_nport"
    if all((dest / t).exists() for t in TABLES):
        print(f"{q}: already present")
        return
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(HttpRangeFile(URL.format(q=q))) as z:
        members = {Path(n).name.upper(): n for n in z.namelist()}
        for t in TABLES:
            name = members.get(t.upper())
            if name is None:
                print(f"{q}: {t} not in archive")
                continue
            (dest / t).write_bytes(z.read(name))
    print(f"{q}: saved {', '.join(TABLES)} to {dest}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--quarters", nargs="+", required=True, help="e.g. 2024q1 2024q2 ...")
    p.add_argument("--out", default="data/nport_history")
    args = p.parse_args()
    for q in args.quarters:
        fetch_quarter(q, args.out)


if __name__ == "__main__":
    main()

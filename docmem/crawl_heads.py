"""Add priority crawl roots or retry failed sources in the shared frontier."""

import argparse
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit, urlunsplit

from . import store
from .crawl_queue import CrawlQueue


import os


def _configured_host(env_var: str) -> str:
    raw = os.environ.get(env_var, "").strip()
    return (urlsplit(raw).hostname or "").lower() if raw else ""


def source_key(url: str):
    u = urlsplit(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"not an HTTP source URL: {url!r}")
    host = u.hostname.lower()
    conf_host = _configured_host("DOCMEM_CONFLUENCE_URL")
    pol_host = _configured_host("DOCMEM_POLARION_URL")
    parts = u.path.split("/")
    is_conf = (conf_host and host == conf_host) or (
        len(parts) >= 5 and parts[1] == "spaces" and parts[3] == "pages" and parts[4].isdigit()
    )
    if is_conf:
        if len(parts) < 5 or parts[1] != "spaces" or parts[3] != "pages" or not parts[4].isdigit():
            raise ValueError(f"expected a Confluence page URL: {url!r}")
        return (f"confluence:{host}:{parts[4]}", "confluence", url.strip())
    is_pol = (pol_host and host == pol_host) or u.path.startswith("/polarion")
    if is_pol:
        # The fragment is part of a Polarion resource's identity, not a page anchor.
        fragment = quote(unquote(u.fragment), safe="/?:=&")
        normalized = urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path, u.query, fragment))
        return ("bridge:" + normalized, "bridge", normalized)
    if u.scheme == 'http' and host in ('127.0.0.1', 'localhost') and u.port == 8000:
        titles = parse_qs(u.query).get('title', [])
        if u.path == '/w/index.php' and len(titles) == 1 and titles[0].startswith('File:'):
            return ('bridge-title:' + titles[0], 'bridge', titles[0])
    raise ValueError(f"unsupported crawl root: {url!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="docmem crawl-heads", description=__doc__)
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--file", type=Path, help="one Confluence or Polarion URL per line")
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--revisit-all", action="store_true")
    a = ap.parse_args(argv)
    if not (a.file or a.retry_failed or a.revisit_all):
        ap.error("provide --file, --retry-failed or --revisit-all")
    sources = []
    if a.file:
        sources = [source_key(line) for line in a.file.read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.lstrip().startswith("#")]
    store.configure(a.db, create=True)
    queue = CrawlQueue(store.kb_())
    if a.revisit_all:
        queue.revisit_all()
    if a.retry_failed:
        queue.retry_failed()
    if sources:
        queue.add_heads(sources)
    rows = queue.rows()
    print(f"crawl frontier: {sum(r['status'] == 'pending' for r in rows)} pending, "
          f"{sum(r['status'] == 'failed' for r in rows)} failed, "
          f"{sum(r['status'] == 'done' for r in rows)} done")


if __name__ == "__main__":
    main()

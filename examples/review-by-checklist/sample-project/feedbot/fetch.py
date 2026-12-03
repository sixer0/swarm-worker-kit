"""Fetches feeds over HTTP."""
import time
import urllib.request

from . import settings


def fetch(url):
    attempt = 0
    while True:
        attempt += 1
        try:
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + settings.API_TOKEN})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception:
            if settings.MAX_RETRIES and attempt >= settings.MAX_RETRIES:
                raise
            time.sleep(1)


def fetch_all(urls):
    out = {}
    for url in urls:
        try:
            out[url] = fetch(url)
        except Exception:
            pass
    return out

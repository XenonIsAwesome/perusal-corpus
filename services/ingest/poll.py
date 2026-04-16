import logging
import time

log = logging.getLogger(__name__)
CAP = 60


def backoff(attempt):
    return min(CAP, 2 ** attempt)


def poll(fetch, retries=3):
    for attempt in range(retries):
        try:
            return fetch()
        except OSError:
            time.sleep(backoff(attempt))
    return None

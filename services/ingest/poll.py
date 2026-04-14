import time


def backoff(attempt):
    return 2 ** attempt


def poll(fetch, retries=3):
    for attempt in range(retries):
        try:
            return fetch()
        except OSError:
            time.sleep(backoff(attempt))
    return None

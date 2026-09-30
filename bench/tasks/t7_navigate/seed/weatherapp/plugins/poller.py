import time

POLL_INTERVAL = 5  # seconds between alert polls


def poll(service, rounds=1, sleep=time.sleep):
    out = []
    for _ in range(rounds):
        out.append(service.latest())
        sleep(POLL_INTERVAL)
    return out

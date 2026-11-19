"""Transparent tmux terminal wrapper: notify on input and keep a liveness lease, without transmitting keys."""
import argparse
import json
import os
import pty
import signal
import threading
import time
import urllib.request


class Activity:
    def __init__(self, agent, rid, url=None, interval=20, cooldown=2):
        self.agent, self.rid = agent, rid
        self.url = (url or os.environ.get("FUJION_ACTIVITY_URL", "http://127.0.0.1:8090")).rstrip("/")
        self.interval, self.cooldown = interval, cooldown
        self.stop = threading.Event()
        self.input = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def notify(self, event):
        # Deliberately send no input text, key names, screen contents or project files.
        body = json.dumps({"agent": self.agent, "rid": self.rid, "event": event}).encode()
        req = urllib.request.Request(self.url + "/admin/activity", body, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=1) as r:
                r.read()
        except Exception:
            pass                     # Typing must still work if the Dispatcher is down.

    def run(self):
        next_alive, next_input = 0, 0
        while not self.stop.is_set():
            now = time.monotonic()
            if self.input.is_set() and now >= next_input:
                self.input.clear()
                self.notify("typing")
                next_input = time.monotonic() + self.cooldown
                next_alive = time.monotonic() + self.interval
            elif now >= next_alive:
                self.notify("alive")
                next_alive = time.monotonic() + self.interval
            self.stop.wait(0.1)


def relay(argv, activity):
    master = [None]
    old_resize = signal.getsignal(signal.SIGWINCH)

    def resize(*_):
        if master[0] is not None:
            try:
                import termios
                termios.tcsetwinsize(master[0], termios.tcgetwinsize(0))
            except (OSError, ValueError):
                pass

    def read_master(fd):
        if master[0] is None:
            master[0] = fd
            resize()
        return os.read(fd, 65536)

    def read_input(fd):
        data = os.read(fd, 65536)
        if data:
            activity.input.set()     # No network calls on the input path.
        return data

    signal.signal(signal.SIGWINCH, resize)
    activity.thread.start()
    try:
        return os.waitstatus_to_exitcode(pty.spawn(argv, master_read=read_master, stdin_read=read_input))
    finally:
        activity.stop.set()
        activity.thread.join(timeout=1.2)
        activity.notify("closed")
        signal.signal(signal.SIGWINCH, old_resize)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("agent")
    p.add_argument("rid")
    p.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not cmd:
        p.error("a terminal command is required")
    return relay(cmd, Activity(args.agent, args.rid))


if __name__ == "__main__":
    raise SystemExit(main())

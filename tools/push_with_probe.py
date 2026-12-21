#!/usr/bin/env python3
"""Push current branch with spaced retries for flaky network.

用法: python tools/push_with_probe.py [git push extra args...]
用法后等价于: git push <args...> 失败则按 1/2/4/8s 间隔重试，最多 6 次。
"""
import sys
import time


def run(cmd, timeout=120):
    import subprocess
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def push_with_retries(args):
    r = None
    for attempt in range(1, 7):
        r = run(["git", "push", *args], timeout=180)
        if r.returncode == 0:
            tail = (r.stdout + r.stderr).strip()
            if tail:
                print(tail.splitlines()[-1])
            print(f"push ok (attempt {attempt})")
            return 0
        tail = (r.stdout + r.stderr).strip()
        if tail:
            print(f"attempt {attempt} failed: {tail.splitlines()[-1]}")
        time.sleep(min(2 ** attempt, 16))
    print("push failed after 6 attempts", file=sys.stderr)
    if r is not None:
        print(r.stdout, r.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(push_with_retries(sys.argv[1:]))

"""Did the computer crash, or did it lose power? Reads the systemd journal and the smartd logs.

  python3 tool.py                read this Linux computer (needs permission to read the system journal)
  python3 tool.py --file X.json  read a saved report made with --save

It only reads. Created and owned by Shoukhin."""
import argparse, datetime, glob, json, subprocess, sys
from pathlib import Path
import core


def journal(*args):
    done = subprocess.run(["journalctl", "--no-pager", "-q", *args], capture_output=True, text=True, errors="replace", timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:300] or "journalctl failed")
    return done.stdout


def collect(limit, pattern):
    boots = json.loads(journal("--list-boots", "-o", "json"))[-limit:]
    rows = []
    for b in boots:
        tail = "" if b is boots[-1] else journal("-b", b["boot_id"], "-n", "60", "-o", "cat")
        rows.append({"first": b["first_entry"] / 1e6, "last": b["last_entry"] / 1e6, "ending": "running" if b is boots[-1] else core.ending(tail)})
    zone = datetime.datetime.now().astimezone().tzinfo
    logs = {}
    for name in sorted(glob.glob(pattern)):
        log = core.attribute_log(Path(name).read_text(encoding="utf-8", errors="replace"), zone)
        if log:
            logs[f"disk {len(logs) + 1}"] = log[-20000:]  # serial numbers stay out of the report
    return {"boots": rows, "logs": logs}


def show(items, total):
    for i in items:
        if i["verdict"] == "planned":
            continue
        t = datetime.datetime.fromtimestamp(i["stopped"]).strftime("%Y-%m-%d %H:%M:%S")
        print(f"{t}  off for {i['gap_seconds']} s  {i['verdict'].replace('_', ' ')}")
    print("\nRestarts:", total["restarts"], "|", ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in sorted(total["counts"].items())) or "none")
    print(total["advice"])


def main(argv=None):
    p = argparse.ArgumentParser(description="Tell a crash from a power loss")
    p.add_argument("--file", type=Path, help="use saved input instead of this computer")
    p.add_argument("--save", type=Path, help="save the collected input")
    p.add_argument("--boots", type=int, default=60, help="how many boots to look at")
    p.add_argument("--attrlog", default="/var/lib/smartmontools/attrlog.*.csv")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        data = json.loads(a.file.read_text(encoding="utf-8")) if a.file else collect(max(2, a.boots), a.attrlog)
        if a.save:
            a.save.write_text(json.dumps(data), encoding="utf-8")
        boots = sorted(data["boots"], key=lambda b: b["first"])
        items = core.diagnose(boots, {k: sorted(map(tuple, v)) for k, v in data["logs"].items()})
        total = core.summary(items)
    except FileNotFoundError as e:
        print("not found:", e.filename, file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as e:
        print("could not read the logs:", e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({**total, "items": items}, indent=2))
    else:
        show(items, total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

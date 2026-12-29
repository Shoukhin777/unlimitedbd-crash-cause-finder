"""Decide, for each unexpected restart, whether the power was cut. Pure functions without input or output."""
import datetime, re

CLEAN = re.compile(r"Journal stopped|Reached target .*(Power-?Off|Reboot|Shutdown|Halt)|System is (rebooting|powering down)|"
                   r"systemd-shutdown|Reached target (poweroff|reboot|shutdown|halt)\.target", re.I)
OFF = re.compile(r"Reached target .*Power-?Off|poweroff\.target|System is powering down", re.I)
POWER_CYCLES = 12


def attribute_log(text, zone):
    """smartd attribute log -> [(unix time, power cycle count)]. Lines without attribute 12 are left out."""
    out = []
    for line in text.splitlines():
        head, _, rest = line.partition(";")
        try:
            when = datetime.datetime.strptime(head.strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=zone).timestamp()
        except ValueError:
            continue
        fields = [x for x in re.split(r"[;\t]+", rest.strip()) if x]
        for ident, raw in zip(fields[0::3], fields[2::3]):
            if ident == str(POWER_CYCLES) and raw.isdigit():
                out.append((when, int(raw)))
    return sorted(out)


def ending(tail):
    """How a boot ended, from its last log lines: 'off', 'clean' or 'sudden'."""
    if OFF.search(tail):
        return "off"
    return "clean" if CLEAN.search(tail) else "sudden"


def around(log, before, after):
    """Last sample at or before `before`, and first sample at or after `after`."""
    old = [x for x in log if x[0] <= before]
    new = [x for x in log if x[0] >= after]
    return (old[-1], new[0]) if old and new else None


def diagnose(boots, logs):
    """boots: [{first, last, ending}] in time order. logs: {disk: [(time, count)]}.

    The disks count every time they get power. A freeze or reset keeps them powered, so the count
    stays the same. smartd samples only every 30 minutes, so restarts between two samples share one verdict."""
    out = []
    for n in range(len(boots) - 1):
        old, new = boots[n], boots[n + 1]
        item = {"stopped": old["last"], "started": new["first"], "ending": old["ending"], "gap_seconds": round(new["first"] - old["last"])}
        if old["ending"] == "sudden":
            votes = {}
            for disk, log in logs.items():
                pair = around(log, old["last"], new["first"])
                if not pair:
                    continue
                (t0, c0), (t1, c1) = pair
                between = [b for b, following in zip(boots, boots[1:]) if t0 <= b["last"] and following["first"] <= t1]
                sudden = sum(b["ending"] == "sudden" for b in between)
                planned_off = sum(b["ending"] == "off" for b in between)
                extra = c1 - c0
                if extra < 0:
                    continue
                if extra == 0:
                    votes[disk] = "kept_power"
                elif extra >= sudden + planned_off and not any(b["ending"] == "clean" for b in between):
                    votes[disk] = "lost_power"
                elif extra >= len(between):
                    votes[disk] = "lost_power"
                else:
                    votes[disk] = "mixed"
            kinds = set(votes.values())
            item["disks"] = votes
            item["verdict"] = ("no_disk_evidence" if not kinds else "power_lost" if kinds == {"lost_power"}
                               else "no_power_loss" if kinds == {"kept_power"} else "unclear")
        else:
            item["verdict"] = "planned"
        out.append(item)
    return out


ADVICE = {
    "power_lost": "Every disk lost power. Check the wall socket, power strip, cable, UPS and power supply before any software.",
    "no_power_loss": "The disks kept their power, so this was a freeze or a reset. Check the kernel log, memory, heat and graphics driver.",
    "unclear": "The disks disagree or several restarts fell between two samples. Compare single disks, or shorten the smartd interval.",
    "no_disk_evidence": "No disk samples around these restarts. Turn on the smartd attribute log and wait for the next one."}


def summary(items):
    count = {}
    for i in items:
        count[i["verdict"]] = count.get(i["verdict"], 0) + 1
    worst = max((k for k in count if k != "planned"), key=lambda k: count[k], default=None)
    return {"restarts": len(items), "counts": count, "advice": ADVICE[worst] if worst else "No sudden restart found."}

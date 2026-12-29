# Crash Cause Finder

Find out whether a Linux computer crashed or lost power, by comparing the system journal with the disks' own power counters.

**Created and owned by Shoukhin.** Python 3.10 or later, standard library only.

A computer restarts by itself, and the log simply stops. Was it a crash, or did the power fail? The answer decides whether you test memory or replace a cable.

Disks know. A SATA disk counts every time it receives power (SMART attribute 12). After a freeze or a reset the count is the same. After a power loss it is one higher, on every disk.

## Usage

    sudo python3 tool.py

Example output, from [example.json](example.json):

    2026-12-23 20:26:40  off for 180 s  power lost
    2026-12-24 16:26:40  off for 72 s  no power loss
    2026-12-26 18:26:40  off for 360 s  power lost

    Restarts: 4 | no power loss: 1, planned: 1, power lost: 2
    Every disk lost power. Check the wall socket, power strip, cable, UPS and power supply before any software.

(Times are shown in your own time zone.)

To look at it on another computer, save a report with `--save report.json` and open it with `--file report.json`. Disk serial numbers are left out.

## Turn on the disk log

Install `smartmontools`. Many distributions write `/var/lib/smartmontools/attrlog.*.csv` by default. If yours does not, start `smartd` with `--attributelog=/var/lib/smartmontools/attrlog.`. It takes a sample every 30 minutes, so you need one from before and one from after the restart.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| power lost | Every disk counted a new start |
| no power loss | No disk did: a freeze, a kernel crash or a reset |
| unclear | Disks disagree, or several restarts fell between two samples |
| no disk evidence | No samples around this restart |

## Limits

Needs a journal that is kept across restarts and SATA disks with the smartd attribute log. NVMe disks are not read. A hard press of the power button also looks like lost power.

**What it touches:** It only reads logs.

## Tests

    python -m unittest -v

The tests run on Linux and Windows with Python 3.10 and 3.13. They use made-up data and no outside service.

## License

MIT

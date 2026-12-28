"""Local Linux TCP metadata for the standalone map. No packets or payloads."""
from functools import lru_cache
from ipaddress import ip_address
import os
import re
import subprocess
import time


def parse_connections(output, uid):
    """Parse ss -HntieO. Include only established sockets owned by this user."""
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 5:
            continue
        stats = dict(part.split(":", 1) for part in fields[4:] if ":" in part)
        if stats.get("uid") != str(uid) or not stats.get("sk"):
            continue
        try:
            host, port = fields[3].rsplit(":", 1)
            peer = ip_address(host.strip("[]").split("%")[0])
            peer = getattr(peer, "ipv4_mapped", None) or peer
            if peer.is_loopback or peer.is_unspecified or peer.is_multicast:
                continue
            yield {
                "id": stats["sk"], "peer": str(peer), "port": int(port),
                **{k: int(stats[k]) for k in ("segs_in", "segs_out") if k in stats},
                "received": int(stats.get("bytes_received", 0)),
                "sent": int(stats.get("bytes_sent", 0)),
            }
        except ValueError:
            continue


@lru_cache(maxsize=2048)
def locate(database, peer):
    if not ip_address(peer).is_global or not database.is_file():
        return None
    try:
        result = subprocess.run(
            ["mmdblookup", "--file", str(database), "--ip", peer, "location"],
            capture_output=True, text=True, timeout=2, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    point = dict(re.findall(r'"(latitude|longitude)":\s+(-?[\d.]+)', result.stdout))
    if not {"latitude", "longitude"} <= point.keys():
        return None
    return {key: float(point[key]) for key in ("latitude", "longitude")}


def snapshot(database):
    output = subprocess.check_output(
        ["ss", "-HntieO", "state", "established"],
        text=True, stderr=subprocess.DEVNULL, timeout=4,
    )
    rows = list(parse_connections(output, os.getuid()))
    rows.sort(key=lambda row: row["received"] + row["sent"], reverse=True)
    visible = rows[:100]
    for row in visible:
        row["location"] = locate(database, row["peer"])
    return {"connections": visible, "total": len(rows), "time": time.time()}


def system_counters(root=None):
    """Namespace-wide Linux counters. Never use these for per-user inference."""
    from pathlib import Path
    root = Path("/proc/net") if root is None else root
    try:
        lines = (root / "snmp").read_text().splitlines()
        tables = {}
        for header, values in zip(lines[::2], lines[1::2]):
            fields, counts = header.split(), values.split()
            if fields[0] == counts[0] and fields[0] in ("Tcp:", "Udp:"):
                tables[fields[0]] = dict(zip(fields[1:], map(int, counts[1:]), strict=True))
        tcp, udp = tables["Tcp:"], tables["Udp:"]
        result = {name: tcp[name] for name in (
            "ActiveOpens", "PassiveOpens", "AttemptFails", "EstabResets",
            "OutRsts", "RetransSegs", "InSegs", "OutSegs",
        )}
        ipv6 = root / "snmp6"
        extra = dict(line.split() for line in ipv6.read_text().splitlines()) if ipv6.exists() else {}
        for key in ("InDatagrams", "OutDatagrams"):
            result[key] = udp[key] + int(extra.get("Udp6" + key, 0))
        return result
    except (OSError, ValueError, IndexError, KeyError):
        return None


def system_interval(current, prior, elapsed):
    if not current or not prior or not 1 <= elapsed <= 12 or current.keys() != prior.keys():
        return None
    changes = {key: value - prior[key] for key, value in current.items()}
    if any(value < 0 for value in changes.values()):
        return None
    return {"seconds": round(elapsed, 2), **changes}

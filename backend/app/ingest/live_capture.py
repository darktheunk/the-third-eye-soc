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

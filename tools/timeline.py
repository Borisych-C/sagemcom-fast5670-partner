#!/usr/bin/env python3
"""Read timestamped Sagemcom syslog on stdin and emit selected event labels."""

import datetime as dt
import re
import sys
from collections import Counter


def events(line):
    """Report only recognisable log signatures. Do not interpret internal interface flags as wire flags."""
    s = line.lower()
    wifi = re.search(
        r"\bwlctl -i (wl[0-9]) (ampdu|amsdu|mfp|wme_bss_disable) ([012])\b", s
    )
    if wifi:
        yield "Wi-Fi " + " ".join(wifi.groups())
    if "set modified" in s and "duidtimestamp" in s:
        yield "DUID timestamp setting updated"
    if "dhclient6_data" in s:
        if "parsereceivediapd(" in s and "new ipv6 iapd received" in s:
            yield "DHCPv6-PD response parsed"
        if "updatesystemprefix(" in s and "is renewed" in s:
            yield "DHCPv6-PD prefix renewed"
        if (
            "startdhcpclientbf(" in s
            and "cmd=" in s
            and re.search(r"dhclient\s+-6\s+-P\b", line)
        ):
            yield "DHCPv6-PD client launch requested"
    if (
        "oninterface6up(" in s
        and "create child prefix" in s
        and "on lan from prefix" in s
    ):
        yield "LAN child prefix created"
    if "interface-helper" in s and "rdisc flags" in s:
        # The comparative firmware prints zero for a missing lease and uses ff before the first RA.
        match = re.search(
            r"\bret\s+(-?\d+)\s+\(rdisc flags (?:0x)?([a-f0-9]{1,2})\)", s
        )
        if match:
            byte = int(match[2], 16)
            if match[1] != "0" or byte == 255:
                yield "Interface helper no confirmed RA"
            elif not byte:
                yield "Interface helper zero flags or missing RA"
            else:
                yield f"Interface helper rdisc flags 0x{byte:02x} M={byte >> 7} O={byte >> 6 & 1}"
    if "rdisc6" in s:
        if "timeout waiting for ra" in s:
            yield "WAN RA wait timed out"
        if re.search(r"\brdisc6\[\d+\]:\s*start\s*$", s):
            yield "rdisc6 process started"
        if "receive_ra(" in s and "ra received" in s:
            yield "WAN RA received"
        if "handler_ra(" in s:
            timer = re.search(r"\brouter lifetime\s+(\d{1,10})\b", s)
            if timer:
                yield "WAN RA router lifetime " + (
                    "zero" if int(timer[1]) == 0 else "nonzero"
                )
            if "default router address" in s:
                yield "WAN RA default router address logged"
            if "buffer options length=" in s:
                yield "WAN RA options logged"
        if "updatesystemprefix" in s and "is renewed" in s:
            yield "WAN RA prefix renewed"
        if "rdisc6-smu" in s:
            if re.search(r"\bcmd\s*=\s*<?(?:/usr/sbin/)?rdisc6\b", s):
                yield "RDISC6-SMU launch requested"
                if re.search(r"\s-r\s+0\b", s):
                    yield "RDISC6-SMU zero solicitation attempts"
            if "stop rdisc6 client" in s:
                yield "RDISC6-SMU stop requested"
            if "rdisc6 should run. restart it" in s:
                yield "RDISC6-SMU restart requested"
            lifetime = re.search(r"default router lifetime\s*=\s*(\d{1,10})\b", s)
            if lifetime:
                yield "RDISC6-SMU default router lifetime " + (
                    "zero" if int(lifetime[1]) == 0 else "nonzero"
                )
            if "default router address =" in s:
                value = s.partition("default router address =")[2].strip()
                if not value or value in ("(null)", "::", "null"):
                    yield "RDISC6-SMU default router address absent or unspecified"
                elif ":" in value:
                    yield "RDISC6-SMU default router address reported"
            match = re.search(
                r"(?:flags received\s*=\s*|ra received flags changed\s*0x[0-9a-f]+\s*=>\s*)0x([0-9a-f]{1,2})\b",
                s,
            )
            if match:
                byte = int(match[1], 16)
                if byte == 0 and re.search(r"flags changed\s*0xff\s*=>", s):
                    yield "RDISC6-SMU initial flags set to zero (possible timeout)"
                else:
                    yield f"RDISC6-SMU RA flags 0x{byte:02x} M={byte >> 7} O={byte >> 6 & 1}"
        if "router flags changed" in s:
            yield "rdisc6 flag change (old/new unclear)"
    if "handle_send_ra" in s:
        m = re.search(r"send router (\d+)\b", s)
        if m:
            yield "LAN advertised lifetime " + ("zero" if int(m[1]) == 0 else "nonzero")
    if re.search("osm[-_]wan|wan[-_]osm", s):
        if "still stopped by" in s and "dhclient6_data" in s:
            yield "DHCLIENT6_DATA still stopped by OSM_WAN"
        elif "stopped by" in s and "dhclient6_data" in s:
            yield "DHCLIENT6_DATA stopped by OSM_WAN"
        elif re.search(r"start statefull? dhcpv?6 client", s):
            yield "OSM_WAN stateful start requested"
        elif "start stateless dhcp" in s:
            yield "OSM_WAN stateless start requested"
        elif re.search("stop dhcpv?6 client", s):
            yield "OSM_WAN stop requested"
        elif "reconfigure ipv6 dhcp client" in s:
            yield "OSM_WAN DHCPv6 reconfiguration"
        elif "requester osm_wan" in s and "dhclient6_data" in s:
            yield "DHCLIENT6_DATA request from OSM_WAN"
        elif "no ra received" in s:
            yield "OSM_WAN no RA"
        elif "oninterface6" in s or "manage_ipv6_ifc_wan" in s:
            yield "OSM_WAN IPv6 interface event"
    if "dhcpc6-smu" in s and "client not started" in s:
        yield "DHCPv6 client not running"
    if "[database-listener]" not in s and re.search(
        r"dhcp[cv]?6|dhclient6|ia[_-]?pd|iaprefix|noprefixavail|nobinding|prefixdelegat",
        s,
    ):
        for token in (
            "NoPrefixAvail",
            "NoBinding",
            "Solicit",
            "Advertise",
            "Rebind",
            "IA_PD",
            "IAPREFIX",
            "PREFIXDELEGATION",
            "Reply",
        ):
            pattern = r"ia[_-]?pd" if token == "IA_PD" else token.lower()
            if re.search(r"\b" + pattern + r"\b", s):
                yield "log mentions " + token
    if re.search(r"pppd\[|pppoe|ppp_data|ipv6cp", s) and not re.search(
        "tr69|tr-069|xmo|stats", s
    ):
        if re.search(r"\b(up|connected|established|opened)\b", s):
            yield "PPP up marker"
        if re.search(r"\b(down|terminated|disconnected|closed|timeout)\b", s):
            yield "PPP down/error marker"


def digest(lines):
    counts, first, last = Counter(), {}, {}
    skipped = 0
    begin = end = None
    prev = None
    prev_pid = None
    for line in lines:
        try:
            t = dt.datetime.fromisoformat(line.split(maxsplit=1)[0])
        except (IndexError, ValueError, OverflowError):
            skipped += 1
            continue
        begin = begin or t
        end = t
        for event in events(line):
            if event == "WAN RA received":
                pid = re.search(r"\brdisc6\[(\d+)\]", line, re.IGNORECASE)
                if pid and prev_pid != pid[1]:
                    print(
                        t.isoformat(),
                        "First observed rdisc6 process"
                        if prev_pid is None
                        else "First WAN RA observed with a different rdisc6 PID",
                    )
                    prev_pid = pid[1]
            first.setdefault(event, t)
            last[event] = t
            counts[event] += 1
            if event.startswith("LAN advertised"):
                if prev == event:
                    continue
                prev = event
            elif event in ("WAN RA received", "WAN RA prefix renewed"):
                continue
            print(t.isoformat(), event)
    if skipped:
        print(
            f"Skipped {skipped} lines without a recognized timestamp", file=sys.stderr
        )
    if not begin:
        raise SystemExit("No timestamped log data")
    print("Period", begin.isoformat(), "to", end.isoformat())
    if not counts:
        print("No known signatures in this interval")
    for event in sorted(counts):
        print(event, counts[event], first[event].isoformat(), last[event].isoformat())


if __name__ == "__main__":
    sys.stdin.reconfigure(errors="replace")
    digest(sys.stdin)

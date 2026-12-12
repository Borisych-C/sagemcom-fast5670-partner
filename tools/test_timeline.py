"""Checks with synthetic messages, no live equipment."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parent
module = run_path(str(ROOT / "timeline.py"))
events = module["events"]


class DigestTests(unittest.TestCase):
    def test_boot_timeout_and_pd(self):
        cases = [
            ("Set modified : 'DUIDTimeStamp'", "DUID timestamp setting updated"),
            (
                "[RDISC6] handle_initial_rs_ra(627): timeout waiting for RA",
                "WAN RA wait timed out",
            ),
            (
                "[RDISC6-SMU] RA received flags changed 0xff=>0x00",
                "RDISC6-SMU initial flags set to zero (possible timeout)",
            ),
            (
                "DHCLIENT6_DATA StartDhcpClientBf(699): cmd=</usr/sbin/dhclient -6  -P -d>",
                "DHCPv6-PD client launch requested",
            ),
            (
                "DHCLIENT6_DATA ParseReceivedIAPD(449): new ipv6 IAPD received (1 prefixes)",
                "DHCPv6-PD response parsed",
            ),
            (
                "DHCLIENT6_DATA UpdateSystemPrefix(215): prefix is renewed",
                "DHCPv6-PD prefix renewed",
            ),
        ]
        for line, expected in cases:
            self.assertIn(expected, list(events(line)))
        self.assertFalse(any("M=" in event for event in events(cases[2][0])))

    def test_live_format(self):
        self.assertEqual(
            list(events("rdisc6[1234]: start")), ["rdisc6 process started"]
        )
        self.assertEqual(
            list(
                events(
                    "[RDISC6-SMU] StartRdiscBf(583): cmd=</usr/sbin/rdisc6 -i ppp0 -l veip0.1 -r 0 -w 4000>"
                )
            ),
            ["RDISC6-SMU launch requested", "RDISC6-SMU zero solicitation attempts"],
        )
        for s, e in [
            ("Router lifetime 180000", "router lifetime nonzero"),
            ("Default Router address 2001:db8::1", "default router address logged"),
            ("Buffer options length=32", "options logged"),
        ]:
            self.assertEqual(
                list(events("[RDISC6] handler_ra(434): " + s)), ["WAN RA " + e]
            )

    def test_interface_helper(self):
        for status, flags, expected in [
            (0, "ff", "no confirmed RA"),
            (0, "0", "zero flags or missing RA"),
            (1, "c0", "no confirmed RA"),
            (0, "40", "rdisc flags 0x40 M=0 O=1"),
        ]:
            line = f"[INTERFACE-HELPER]OSM_WAN rdisc6Handler(12): ret {status} (rdisc flags {flags})"
            self.assertEqual(list(events(line)), ["Interface helper " + expected])

    def test_rdisc6_diagnostics(self):
        for msg, event in [
            ("Default Router Lifetime = 0", "default router lifetime zero"),
            ("Default Router Lifetime = 60", "default router lifetime nonzero"),
            ("Default Router Address = 2001:db8::1", "default router address reported"),
            (
                "Default Router Address = ",
                "default router address absent or unspecified",
            ),
            ("cmd=</usr/sbin/rdisc6 -i wan -r 4>", "launch requested"),
            ("Stop rdisc6 Client", "stop requested"),
            ("RDISC6 should run. Restart it", "restart requested"),
        ]:
            self.assertEqual(
                list(events("[RDISC6-SMU]RDISC6_DATA " + msg)), ["RDISC6-SMU " + event]
            )
        self.assertEqual(
            list(events("[OSM_WAN] reconfigure ipv6 dhcp client (sentOptionLen=0)")),
            ["OSM_WAN DHCPv6 reconfiguration"],
        )
        self.assertEqual(
            list(
                events("[DHCPC6-SMU]DHCLIENT6_DATA SetConfMesg(123): requester OSM_WAN")
            ),
            ["DHCLIENT6_DATA request from OSM_WAN"],
        )

    def test_rdisc6_process_changes(self):
        lines = [
            f"2000-01-01T00:00:0{i}+00:00 rdisc6[{pid}]: [RDISC6] receive_ra(517): ra received"
            for i, pid in enumerate([1234, 1234, 4567, 4567])
        ]
        output = StringIO()
        with redirect_stdout(output):
            module["digest"](lines)
        self.assertEqual(output.getvalue().count("different rdisc6 PID"), 1)
        self.assertIn("WAN RA received 4", output.getvalue())
        self.assertNotIn("1234", output.getvalue())

    def test_incoming_flags(self):
        for val, m, o in [
            ("00", 0, 0),
            ("40", 0, 1),
            ("80", 1, 0),
            ("c0", 1, 1),
            ("48", 0, 1),
        ]:
            for msg in ("Flags received = ", "RA received flags changed 0xab=>"):
                self.assertEqual(
                    list(events("[RDISC6-SMU]RDISC6_DATA " + msg + "0x" + val)),
                    [f"RDISC6-SMU RA flags 0x{val} M={m} O={o}"],
                )

    def test_lan_and_uncertain(self):
        self.assertEqual(
            list(
                events(
                    "[RADV] handle_send_ra(778): send router 0 flags received = 0x40"
                )
            ),
            ["LAN advertised lifetime zero"],
        )
        self.assertEqual(
            list(events("rdisc6: router flags changed 0x40")),
            ["rdisc6 flag change (old/new unclear)"],
        )
        self.assertEqual(list(events("[RDISC6-SMU] flags received = 0x1234")), [])

    def test_wan(self):
        for msg, event in [
            ("start statefull DHCP6 Client", "stateful start requested"),
            ("start stateful DHCPv6 Client", "stateful start requested"),
            ("start stateless DHCP6 Client", "stateless start requested"),
            ("Stop DHCP6 Client", "stop requested"),
        ]:
            self.assertIn("OSM_WAN " + event, events("[OSM-WAN] " + msg))

    def test_pd(self):
        self.assertEqual(
            list(events("dhcp6: Solicit with IA-PD")),
            ["log mentions Solicit", "log mentions IA_PD"],
        )
        self.assertEqual(
            list(events("dhcp6: Reply NoPrefixAvail")),
            ["log mentions NoPrefixAvail", "log mentions Reply"],
        )
        self.assertEqual(
            list(
                events(
                    "[DATABASE-LISTENER]Device/DHCPv6/Clients/Client[DHCLIENT6_DATA] replyStartConf(528): reply"
                )
            ),
            [],
        )

    def test_wifi_and_private_input(self):
        output = StringIO()
        with redirect_stdout(output):
            module["digest"](
                [
                    "2000-01-01T00:00:00Z wlctl -i wl0 ampdu 1 private-text",
                    "2000-01-01T00:00:01Z [RDISC6] handler_ra(1): Default Router address 2001:db8::1",
                ]
            )
        self.assertIn("Wi-Fi wl0 ampdu 1", output.getvalue())
        for marker in ("private-text", "2001:db8::1"):
            self.assertNotIn(marker, output.getvalue())


if __name__ == "__main__":
    unittest.main()

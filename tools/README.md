# Reading the log without posting it

I used a syslog receiver on a wired host. The most helpful source was the full Debug stream, including rotated files. My IPv6-only filter missed some startup events. The data model on my build exposed `Device/DeviceInfo/Logging/LogLevel` and `Device/DeviceInfo/Logging/Syslog`. I used a private LAN receiver on UDP 514. I keep the receiver off the public Internet and restrict access to its logs.

**I treat Debug logs like configuration backups.** I found a nonempty value in a field related to management credentials. I don't know whether it was usable. This is why I haven't uploaded raw logs. I would limit retention and restore the previous logging level when finished.

## Offline filter

From the repository root, using Python 3.11 or newer and the standard library only, I run

```sh
python3 tools/timeline.py < tools/sample.txt
python3 -m unittest discover -s tools
```

The [sample](sample.txt) is synthetic. For a real investigation I concatenate files oldest first and pipe them into the same script. Each line must start with an ISO 8601 timestamp, including the date and time in one field. I use collector timestamps because the router clock can jump at boot.

The filter emits timestamps, predefined event labels, selected numeric flags and counts. It skips lines it can't date. Repeated LAN lifetime states and individual WAN RA events are condensed in the display and included in the counts. One message can match several labels. A mention of a protocol term doesn't prove a packet was sent. This is a pattern matcher for the log formats I've seen.

* `Wi-Fi wl0 ampdu 1` records a driver command. I still check throughput.
* `DHCLIENT6_DATA still stopped by OSM_WAN` led me to compare the [two startup sequences](../docs/ipv6.md).
* `DHCPv6-PD response parsed`, `LAN child prefix created` and `DHCPv6-PD prefix renewed` are distinct steps.

I review even filtered results before sharing them. Times and patterns of outages can reveal personal information. In my report I converted times to offsets.

## What I could export

My account could download a vendor log and an encrypted configuration backup. Two exports had the same size and an `AEAD 10` header but different content. I can't say which fields the encrypted part contains. The separate debug dump request returned `XMO_UNKNOWN_PATH_ERR`. On this build I couldn't distinguish a hidden object from a missing one just from that result.

I found a TR-069 management server reference. I didn't find a firmware image URL or an available command to export the running image. A write-only placeholder in the PPP password field didn't give me a password I could use on a different router. I wouldn't put that placeholder back into the configuration.

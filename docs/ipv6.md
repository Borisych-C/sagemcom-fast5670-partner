# My router had IPv6. Why didn't my devices?

My PPPoE session was up. IPv4 worked. The router showed two global IPv6 /64s on the WAN, and after reconnecting it showed three. Yet my laptop and two wired hosts had no IPv6 default route.

The useful clue was **where those prefixes came from**. The router listed `ROUTERADVERTISEMENT` for the WAN prefixes. I needed to see a delegated prefix for the home network as well.

## What I checked before touching the connection

| Check | During the failure | After recovery |
|---|---|---|
| PPP interface `PPP_DATA` | Connected, IPv6CP enabled | Connected |
| DHCPv6 client `DHCLIENT6_DATA` | `Enable=true`, `RequestPrefixes=true`, `Status=DISABLED`, no servers or received options | `Status=ENABLED`, IA_PD reply received |
| WAN `IP_DATA` | /64 prefixes learned through router advertisements (RA) | Also a /56 with origin `PREFIXDELEGATION` |
| LAN `IP_BR_LAN` | No global prefix | A child /64 within the delegated /56 |
| RA received by a wired client | Router lifetime zero, no Prefix Information option | A default route and a global address. The router logged a 300-second lifetime |

The client object I checked was `Device/DHCPv6/Clients/Client[Alias="DHCLIENT6_DATA"]`. Some individual properties were readable even when the parent collection wasn't. I left `RequestAddresses=false` alone. My question was whether the router had asked for a **prefix**.

I also looked at what a wired Linux client could actually use. These commands reveal addresses locally. I keep their output private.

```sh
ip -6 addr show scope global
ip -6 route show default
curl -6 --noproxy '*' --max-time 8 -sS -o /dev/null -w '%{http_code}\n' https://www.google.com/generate_204
```

I expected HTTP 204. That last test also needs DNS and TLS. My [wired monitor](../monitor/README.md) uses numeric IPv6 addresses to check TCP separately.

## The difference between two starts

The key debug message was `DHCLIENT6_DATA still stopped by OSM_WAN`. I could reproduce it by toggling the DHCPv6 Renew setting. I also temporarily changed `MaxRtrSolicitations` on `RDISC6_DATA` from 3 to 4 and back. That restarted router discovery but left the DHCPv6 client stopped. I restored the original values.

I then used the normal `restartConnection` operation on `PPP_DATA`. IPv4 returned in about five to six seconds. The discovery process started, a new WAN /64 appeared roughly 45 ms later, and the client still reported that OSM_WAN was holding it stopped. Over five minutes of checks I saw no IPv6 default route on the wired host.

About eight minutes after the reconnect I rebooted the router. IPv4 was unavailable for about 51 seconds. Here is the sequence that surprised me. I used receipt times on the log collector relative to the RA timeout, rounded to the nearest millisecond.

| Relative time | What my collector recorded |
|---:|---|
| −794 ms | DHCPv6 still stopped by OSM_WAN |
| 0 ms | Timeout waiting for a WAN router advertisement |
| +29 ms | Internal flags changed from 0xff to 0x00 |
| +49 ms | OSM_WAN requested a stateless DHCPv6 start |
| +107 ms | Client launch included `dhclient -6 -P` |
| +1,514 ms | DHCPv6 client parsed a reply with one delegated prefix |
| +1,606 ms | Router created the LAN /64 |
| +3,921 ms | First explicit incoming WAN RA message I saw after boot |
| +4,114 ms | Router advertised a nonzero lifetime on the LAN |

I initially suspected the ISP was sending the wrong RA flags. The successful boot also showed zero in the router's internal state, this time right after a timeout. **I can't infer the flags in an actual packet from that line.** Early boot logs can be lost, too.

I found one link between the two experiments. The timestamp in the active DHCPv6 client identifier (DUID-LLT) matched the previous PPPoE reconnect to the second. That shows something carried over. It doesn't tell me whether the ISP would have rejected a different identifier. I don't change the DUID manually.

My best hypothesis is that the order of events at startup matters. I have one successful recovery after earlier reboots had failed. I can't separate timing, cleared local state and the effects of the earlier PPPoE reconnect. I have no evidence that the ISP refused a request.

## What I would do next time

1. Save the [event timeline](../tools/README.md) before reconnecting. Check a second client and IPv4. If only one phone is affected, I'd troubleshoot that device first.
2. Check the client status, prefix origin, LAN child prefix and route. If there's already a delegated prefix, I'd examine LAN advertisements before changing PPP.
3. If the same stopped-client state returns and I can tolerate an interruption, I'd reconnect PPPoE once and check again. If IPv6 recovers I'd stop there. Otherwise I'd try one normal reboot. I wouldn't factory-reset a provisioned router without a way to restore service.
4. Check the child prefix, route and actual Internet access again. Wait for the first renewal. My ISP gave me a 1,200-second lifetime with T1 at 600 seconds and T2 at 960. I saw the same /56 renewed after ten minutes and counted 69 renewals over the first 11½ hours. A future PPPoE reconnect is a different test.
5. If it fails again, I'd give the ISP the time of the reconnect and ask whether their side saw a DHCPv6 Solicit containing IA_PD and what prefix or status code they returned. Absence of a line in a local log doesn't answer that question.

For interpreting the fields I used [RFC 4861 §4.2 on router advertisements](https://www.rfc-editor.org/rfc/rfc4861.html#section-4.2), [RFC 9915 §6.3 on prefix delegation](https://www.rfc-editor.org/rfc/rfc9915.html#section-6.3) and [§11.2 on DUID-LLT](https://www.rfc-editor.org/rfc/rfc9915.html#section-11.2).

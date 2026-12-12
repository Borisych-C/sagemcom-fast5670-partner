# How I got 377 Mbps out of a Sagemcom F@st 5670 that kept giving me 33

I tested the same iPhone against the same wired server twice. Through my AirPort I got **288 Mbps**. Through the 5 GHz radio on my Partner router I got **33 Mbps**. I restarted the radio and got 33 again.

The server was in my house. I could leave my Internet plan out of the investigation.

I eventually found a setting called `PacketAggregationEnable` in the router's local management API. Both radios reported `false`. I changed just that one setting on 5 GHz. With the channel still at 40 and the width still at 80 MHz, my next three downloads came in at **383, 374 and 377 Mbps**.

**My router** · Sagemcom F@st 5670 · Partner Israel · `5670PN-v1.06.0` · firmware `SGFx10000381`

## My measurements

| Access point | Before, Mbps | After, Mbps | What I could hold constant |
|---|---:|---:|---|
| Sagemcom 5 GHz | 33, 33 | 383, 374, 377 | Same channel and width, WMM already on |
| Sagemcom 2.4 GHz | 18, 18 | 54, 71, 75 | Same 20 MHz width, auto channel moved from 11 to 6 |
| AirPort reference | 288 | — | Same phone and wired server |

The median on 5 GHz went from 33 to 377 Mbps, about **11.4×**. I didn't switch aggregation back off for another run. On 2.4 GHz I can't separate the benefit of aggregation from the channel change. These are local HTTP downloads on one device.

## Four things I found

| Symptom | What I found | How I checked it |
|---|---|---|
| Wi-Fi looked healthy but downloads were slow | The driver was starting with `ampdu 0`. Enabling aggregation produced `ampdu 1` while `amsdu` stayed at 0. | [Wi-Fi settings, API examples and repeatable tests](docs/wifi.md) |
| My iPhone insisted the password was wrong | I reproduced the error by changing only Protected Management Frames (PMF) to required. I use optional on this setup. | [The password test and its trade-off](docs/wifi.md#the-iphone-password-test) |
| The DNS form gave me only two fields | I entered four IPv4 resolvers as a single list through XMO. My DHCP client received all four in order, even after a reboot. | [Four DNS servers through DHCP option 6](docs/dns.md) |
| The WAN had global IPv6 addresses but my home devices had no IPv6 route | The DHCPv6 client was enabled in configuration and still stopped at runtime. I watched it finally request a delegated prefix after a router advertisement timeout. | [What failed, what worked once and what I still don't know](docs/ipv6.md) |

I could make the Wi-Fi changes without rebooting the router. Applying a change can still disconnect wireless clients. I kept a separate way back into the admin page.

## Tools I use

* [Log timeline](tools/README.md) — a Python filter for selected Wi-Fi and IPv6 events. It works offline. Try it on the included synthetic example first.
* [IPv6 monitor for Home Assistant](monitor/README.md) — a Linux service that checks a LAN interface and publishes two MQTT entities. I wanted to distinguish a missing route, a failed Internet connection and a dead monitor.

Neither tool changes router settings. I've left out firmware images, account details, configuration backups and raw logs.

## Does this apply to your Sagemcom?

I have tested one model on one ISP build. The first things I'd compare on a related build are the available radio aliases, the current aggregation value and the driver messages. Different operators expose different parts of the management model.

I'd welcome [a comparison from another router](https://github.com/Borisych-C/sagemcom-fast5670-partner/issues/new?template=compare.md). A model, firmware build, band, channel width and a few local measurements are more useful to me than an Internet speed-test screenshot. Please keep identifiers, screenshots of the admin page and raw logs out of public issues.

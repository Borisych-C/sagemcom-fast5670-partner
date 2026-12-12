# The Wi-Fi settings I ended up keeping

I split the bands into two networks so I could choose which radio my phone used. I left channel selection and width on automatic. I started the speed tests with WPA2-Personal on both bands. Later I switched 5 GHz to mixed WPA2/WPA3 and kept WPA2 on 2.4 GHz.

| On my 5670 | 2.4 GHz | 5 GHz |
|---|---|---|
| Radio alias | `RADIO2G4` | `RADIO5G` |
| Driver interface | `wl1` | `wl0` |
| Access point UID | 1 | 2 |
| WMMEnable | true | true |
| PacketAggregationEnable | true | true |
| Security/MFPConfig | OPTIONAL | OPTIONAL |

The driver numbers run in the opposite order to the bands in my table. I would never pick a radio by number alone. Verify the SSID reference and the band on your own unit. Leave guest networks and mesh backhaul alone.

## How I found the setting

I looked at the requests my router's own admin page made to `/cgi/json-req`. This build uses the XMO management model. I could read the aggregation flag through XMO even though I couldn't find it in the normal Wi-Fi settings. Both `getValue` and `getDefaultValue` reported false on each radio.

The following are the paths I checked. Each starts at `Device/`.

| Setting | Example XMO path on my 5 GHz network |
|---|---|
| Wi-Fi band | `Device/WiFi/Radios/Radio[Alias="RADIO5G"]/OperatingFrequencyBand` |
| Aggregation | `Device/WiFi/Radios/Radio[Alias="RADIO5G"]/PacketAggregationEnable` |
| SSID reference | `Device/WiFi/AccessPoints/AccessPoint[@uid="2"]/SSIDReference` |
| WMM | `Device/WiFi/AccessPoints/AccessPoint[@uid="2"]/WMMEnable` |
| Authentication mode | `Device/WiFi/AccessPoints/AccessPoint[@uid="2"]/Security/ModeEnabled` |
| Protected Management Frames | `Device/WiFi/AccessPoints/AccessPoint[@uid="2"]/Security/MFPConfig` |

### Reading a value

I used an authenticated local API client for the measurements. I also checked the helper names in the web interface shipped with this build. Here is a short equivalent example for the developer console in an admin session on **your own router**. I have checked the helper signatures in the frontend source. I tested the underlying API calls separately. I haven't tested these exact console snippets in a live browser session. Read each line before using it. Stop if the methods, band or data types differ, or if your account is read-only.

```js
const radio = 'Device/WiFi/Radios/Radio[Alias="RADIO5G"]/'
const aggregation = radio + 'PacketAggregationEnable'
const band = $.xmo.getValuesTree(radio + 'OperatingFrequencyBand')
const before = $.xmo.getValuesTree(aggregation)
console.log({band, before})
```

I save the original values outside the browser because a radio restart might end the session. A missing path, an error or a null result isn't a Boolean false. If aggregation is already true I would look elsewhere first.

### The single change I tested on 5 GHz

I used a separate management connection and made sure WMM was already enabled. This example **writes one setting** and can interrupt Wi-Fi. Only use it after confirming that the selected alias is the intended 5 GHz radio and the value really is false.

```js
if (band === "5GHZ" && before === false && $.xmo.getValuesTree(aggregation) === false) {
  $.xmo.setValuesFlat({[aggregation]: true})
}
```

After the radio came back I checked the setting again in a fresh read. To undo that one change when the recorded original value was false, I would set the same field back to the Boolean `false`. I don't restore an entire configuration just to reverse one change.

The driver log gave me a second check. With WMM on I saw `wme_bss_disable 0`. With aggregation enabled I saw `ampdu 1` and `amsdu 0`. The UI counter for aggregated packets stayed at zero, so I relied on the driver messages and actual transfers. Those messages show what the firmware asked the driver to do. I didn't capture frames over the air.

The settings survived a later normal reboot. I verified them by reading them back. I didn't repeat the speed tests after that reboot.

## How I measured throughput

1. I used a wired machine on the same LAN to serve an uncached HTTP download and kept the iPhone in the same place. I selected the band explicitly.
2. In Safari I downloaded 8 MiB blocks sequentially. I finished the block in progress when the timer reached six seconds and used the actual elapsed time. Mbps = bytes received × 8 ÷ elapsed seconds ÷ 1,000,000.
3. I compared repeated runs, checking channel and width before and after the change. I also compared the same test through an AirPort.
4. I changed one radio first and left the other as a comparison. On 5 GHz the channel stayed put. On 2.4 GHz it moved. I'd record that even if the result looks great.

If you use a different benchmark, keep the same client, direction, server and test duration for both halves of your comparison.

## The iPhone password test

My first theory was that I had somehow set different passwords for WPA2 and WPA3. I could test that theory by leaving the passwords alone.

I found one `MFPConfig` per access point on this build. I didn't find separate PMF controls for WPA2 and WPA3 within the mixed network. The router uses **MFP** in the setting name and the feature is also called **PMF**, or Protected Management Frames.

* Initially the driver showed `mfp 2`. I changed both access points to `OPTIONAL` and saw `mfp 1`. My phone connected to 5 GHz. It connected to 2.4 GHz later, after I had also enabled WMM.
* To isolate the problem, I put both access points back on `REQUIRED` without changing either password or authentication mode. The driver reported `mfp 2` on both and the iPhone's incorrect-password message returned.
* I restored `OPTIONAL` and verified the setting and `mfp 1` on both radios. I didn't record a separate phone test after that final rollback.

This identified a trigger on my setup. I can't say which implementation was responsible. Optional PMF allows clients that don't negotiate protected management frames to join where the security mode permits it. I wouldn't relax a working network's protection just to copy my settings. When checking a connection, I look for successful authentication and an address lease. Association alone wasn't enough.

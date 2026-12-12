# Two DNS boxes in the GUI, four servers in the DHCP reply

I wanted my clients to receive more than two DNS server addresses. The standard IPv4 form on my Partner 5670 showed me two boxes. When I checked the setting behind the form, I found one list.

## The field that worked for me

```text
Device/DHCPv4/Server/Pools/Pool[Alias="DEFAULT_POOL"]/DNSServers
```

This is the list my router **hands to IPv4 clients on the main LAN**. The router's upstream DNS settings, the guest pool and IPv6 DNS are separate questions. I didn't change those as part of this test.

I used the local admin API with this field as the XPath. First I read it with `getValue` and saved the original string privately. I then supplied **one comma-separated string of four IPv4 addresses** as the value of a single `setValue` action.

Here is the shape of the action. All four addresses below are documentation placeholders and won't provide DNS service. Replace them with resolvers you trust and can reach before applying anything. A change here can affect every client that renews its lease.

```json
{
  "method": "setValue",
  "xpath": "Device/DHCPv4/Server/Pools/Pool[Alias=\"DEFAULT_POOL\"]/DNSServers",
  "parameters": {
    "value": "192.0.2.10,192.0.2.11,192.0.2.12,192.0.2.13"
  }
}
```

That's the action inside an authenticated request. The [Wi-Fi notes](wifi.md#reading-a-value) explain how I read a single path. In the same admin UI, I can check the number of entries locally without printing any of the addresses.

```js
const dnsPath = 'Device/DHCPv4/Server/Pools/Pool[Alias="DEFAULT_POOL"]/DNSServers'
const currentDNS = $.xmo.getValuesTree(dnsPath)
if (typeof currentDNS === 'string') {
  console.log(currentDNS.split(',').filter(item => item.trim()).length)
}
```

## How I checked it

1. I read the field back through the API. It contained the four addresses.
2. I sent a DHCPINFORM from a wired client and checked the router's reply. [DHCP option 6](https://www.rfc-editor.org/rfc/rfc2132.html#section-3.8) contained all four servers in the order I entered them.
3. After a subsequent router reboot I compared the saved field with a laptop's DHCP lease. The four addresses still matched in order.

On Linux with NetworkManager, this is the quick local check I use. It prints the actual addresses, so I keep the output private.

```sh
nmcli -f DHCP4.OPTION device show | grep domain_name_servers
```

I check the lease for the correct interface after it renews. To undo the change, I restore the exact original string to the same pool and verify the next lease. I'd also recheck the list after saving anything in the two-field form. I haven't tested whether that form preserves extra entries.

**Four worked on my build.** I haven't measured the maximum. Receiving four addresses doesn't tell me which ones a particular operating system will use or in what order. I test each resolver individually before putting it on the list.

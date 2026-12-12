# Monitoring IPv6 from the LAN

I wanted to know what a wired client could actually reach even when the router said IPv6 was enabled. I run this probe on Linux and use MQTT Discovery in Home Assistant. This version has English labels, generic MQTT topics and a configurable interface.

## What it measures

Every 30 seconds after the previous check, the probe looks for a global unicast address in 2000::/3 and an up, non-reject IPv6 default route on the selected Linux interface. It ignores tentative and DAD-failed addresses. It then tries a TCP connection on port 443 to one of two public IPv6 addresses, alternating between Cloudflare and Google. It binds the socket to the LAN device and tries the other endpoint if the first fails. Each attempt has a three-second timeout. A new negative result gets a second check after five seconds.

| Expected HA entity | Interpretation |
|---|---|
| `binary_sensor.wired_ipv6_internet` | A TCP connection succeeded through that interface |
| `sensor.wired_ipv6_lan` | Address and route, no address, no route, or neither |
| Both unavailable | Check the probe and MQTT before blaming IPv6 |

This is one host's view of the LAN. It doesn't inspect a DHCPv6 lease, test DNS or validate TLS. It assumes a conventional single-LAN routing setup. A blocked destination, firewall or policy routing can affect the result. A successful check contacts an external endpoint even in one-shot mode.

## Try it before installing

I use a recent stable Rust toolchain on Linux. From this directory, substitute your wired interface for `eth0`.

```sh
cargo test --locked
cargo build --release --locked
LAN_INTERFACE=eth0 ./target/release/ha-ipv6-monitor --check
```

Check mode prints the local booleans and separate TCP results for both targets. It doesn't publish anything. Look at the results directly. A completed check with a negative probe can still exit successfully.

For continuous operation this example assumes a **trusted local MQTT listener on loopback port 1883** that accepts this process without a password. The HA MQTT integration must use the same broker and the standard discovery prefix. Keep existing authentication and access controls. If your broker requires credentials, adapt the client configuration first. Don't open an anonymous network listener. Run only one copy per broker because the client ID, topics and discovery identifiers are fixed. Check for existing `wired/ipv6/` topics and device ID `wired_ipv6` before starting.

The sample systemd unit uses a dynamic user. For a fresh install, first check that these destination files don't already exist. Adjust the interface name before running the commands.

```sh
sudo install -m 0755 target/release/ha-ipv6-monitor /usr/local/bin/ha-ipv6-monitor
sudo install -m 0644 ha-ipv6-monitor.service /etc/systemd/system/ha-ipv6-monitor.service
printf '%s\n' 'LAN_INTERFACE=eth0' | sudo tee /etc/ha-ipv6-monitor.conf
sudo systemctl daemon-reload
sudo systemctl enable --now ha-ipv6-monitor.service
systemctl status ha-ipv6-monitor.service
```

I keep a small entities card near my other network diagnostics. Check the IDs in HA in case they acquired a suffix.

```yaml
type: entities
title: Home IPv6
show_header_toggle: false
entities:
  - entity: binary_sensor.wired_ipv6_internet
    name: Internet
  - entity: sensor.wired_ipv6_lan
    name: Address and route
```

On my main dashboard I show a warning only when the connectivity entity is off, with a separate warning for unknown or unavailable. I tested the latter by restarting just the monitor.

## Recovery and removal

The broker retains discovery configuration only. The probe sends non-retained measurements and an online indicator. A last will reports unexpected disconnects, and HA expires readings after 100 seconds without updates. The process reconnects after errors and rechecks on an HA online announcement. It doesn't log in to the router or restart anything.

To remove it, disable and stop the service, then clear only its two retained discovery messages. On the same loopback broker, with Mosquitto clients installed, I would use

```sh
sudo systemctl disable --now ha-ipv6-monitor.service
mosquitto_pub -h 127.0.0.1 -q 1 -r -n -t homeassistant/binary_sensor/wired_ipv6_internet/config
mosquitto_pub -h 127.0.0.1 -q 1 -r -n -t homeassistant/sensor/wired_ipv6_lan/config
```

Remove the card and the three files created by the install steps, then run `sudo systemctl daemon-reload`.

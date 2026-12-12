use rumqttc::{AsyncClient, Event, Incoming, LastWill, MqttOptions, QoS};
use serde_json::json;
use socket2::SockRef;
use std::{error::Error, fs, io, net::SocketAddr, time::Duration};
use tokio::{
    net::TcpSocket,
    time::{sleep, timeout},
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
#[cfg(test)]
const NIC: &str = "eth0";
#[cfg(not(test))]
fn interface() -> &'static str {
    static NAME: std::sync::LazyLock<String> =
        std::sync::LazyLock::new(|| std::env::var("LAN_INTERFACE").unwrap_or_default());
    &NAME
}
#[cfg(test)]
fn interface() -> &'static str {
    NIC
}
const INTERNET: &str = "wired/ipv6/internet";
const LAN: &str = "wired/ipv6/lan";
const AVAIL: &str = "wired/ipv6/availability";
const Q: QoS = QoS::AtLeastOnce;
const PERIOD: Duration = Duration::from_secs(30);
const TARGETS: [SocketAddr; 2] = [
    SocketAddr::new(
        std::net::IpAddr::V6(std::net::Ipv6Addr::new(
            0x2606, 0x4700, 0x4700, 0, 0, 0, 0, 0x1111,
        )),
        443,
    ),
    SocketAddr::new(
        std::net::IpAddr::V6(std::net::Ipv6Addr::new(
            0x2001, 0x4860, 0x4860, 0, 0, 0, 0, 0x8888,
        )),
        443,
    ),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Local {
    address: bool,
    route: bool,
}

impl Local {
    fn label(self) -> &'static str {
        match (self.address, self.route) {
            (true, true) => "Address and route",
            (true, false) => "No route",
            (false, true) => "No address",
            (false, false) => "No address or route",
        }
    }

    fn read() -> io::Result<Self> {
        fs::metadata(format!("/sys/class/net/{}", interface()))?;
        let addresses = fs::read_to_string("/proc/net/if_inet6")?;
        let routes = fs::read_to_string("/proc/net/ipv6_route")?;
        Ok(Self::parse(&addresses, &routes))
    }

    fn parse(addresses: &str, routes: &str) -> Self {
        // Only 2000::/3 on the home NIC. Exclude tentative and DAD-failed addresses.
        // Deprecated addresses may remain usable until their valid lifetime ends.
        let address = addresses.lines().any(|row| {
            let mut fields = row.split_ascii_whitespace();
            let Some(addr) = fields.next() else {
                return false;
            };
            addr.len() == 32
                && addr.starts_with(['2', '3'])
                && fields.nth(2) == Some("00")
                && fields
                    .next()
                    .and_then(|x| u32::from_str_radix(x, 16).ok())
                    .is_some_and(|x| x & 0x48 == 0)
                && fields.next() == Some(interface())
        });
        let route = routes.lines().any(|row| {
            let mut fields = row.split_ascii_whitespace();
            fields.next() == Some("00000000000000000000000000000000")
                && fields.next() == Some("00")
                && fields
                    .nth(6)
                    .and_then(|x| u32::from_str_radix(x, 16).ok())
                    .is_some_and(|x| x & 0x201 == 1)
                && fields.next() == Some(interface())
        });
        Self { address, route }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Sample {
    local: Local,
    online: bool,
}

async fn reachable(target: SocketAddr) -> io::Result<bool> {
    let socket = TcpSocket::new_v6()?;
    SockRef::from(&socket).bind_device(Some(interface().as_bytes()))?;
    Ok(matches!(
        timeout(Duration::from_secs(3), socket.connect(target)).await,
        Ok(Ok(_))
    ))
}

async fn probe(first: usize) -> io::Result<Sample> {
    let local = Local::read()?;
    let online = local.address
        && local.route
        && (reachable(TARGETS[first]).await? || reachable(TARGETS[1 - first]).await?);
    Ok(Sample { local, online })
}

async fn confirmed(first: usize, previous: Option<Sample>) -> io::Result<Sample> {
    let current = probe(first).await?;
    if !current.online && previous != Some(current) {
        sleep(Duration::from_secs(5)).await;
        return probe(1 - first).await;
    }
    Ok(current)
}

async fn discovery(client: &AsyncClient) -> Result<()> {
    for (domain, key, topic, name) in [
        ("binary_sensor", "internet", INTERNET, "Internet"),
        ("sensor", "lan", LAN, "LAN"),
    ] {
        let id = format!("wired_ipv6_{key}");
        let mut config = json!({
            "unique_id": id, "default_entity_id":format!("{domain}.{id}"),
            "name":name, "state_topic":topic, "availability_topic":AVAIL,
            "expire_after":100,"qos":1,
            "device":{"identifiers":["wired_ipv6"],"name":"Wired IPv6","model":"Linux TCP probe"}
        });
        if domain == "binary_sensor" {
            config["device_class"] = json!("connectivity");
        } else {
            config["icon"] = json!("mdi:lan");
        }
        client
            .publish(
                format!("homeassistant/{domain}/{id}/config"),
                Q,
                true,
                serde_json::to_vec(&config)?,
            )
            .await?;
    }
    Ok(())
}

async fn publish(client: &AsyncClient, sample: Sample) -> Result<()> {
    client.publish(LAN, Q, false, sample.local.label()).await?;
    client
        .publish(INTERNET, Q, false, if sample.online { "ON" } else { "OFF" })
        .await?;
    client.publish(AVAIL, Q, false, "online").await?;
    Ok(())
}

async fn monitor(client: &AsyncClient, refresh: &tokio::sync::Notify) -> Result<()> {
    client.subscribe("homeassistant/status", Q).await?;
    discovery(client).await?;
    // Allow HA to subscribe to the two new topics before sending non-retained samples.
    sleep(Duration::from_secs(2)).await;
    let mut previous = None;
    let mut first = 0;
    loop {
        let sample = confirmed(first, previous).await?;
        first = 1 - first;
        if previous != Some(sample) {
            eprintln!("IPv6: {sample:?}");
        }
        previous = Some(sample);
        publish(client, sample).await?;
        tokio::select! {
            _ = sleep(PERIOD) => (),
            _ = refresh.notified() => sleep(Duration::from_secs(2)).await,
        }
    }
}

async fn session() -> Result<()> {
    let mut options = MqttOptions::new("wired-ipv6-monitor", "127.0.0.1", 1883);
    options.set_keep_alive(Duration::from_secs(20));
    options.set_last_will(LastWill::new(AVAIL, "offline", Q, false));
    let (client, mut events) = AsyncClient::new(options, 16);
    let refresh = tokio::sync::Notify::new();
    let worker = monitor(&client, &refresh);
    tokio::pin!(worker);
    loop {
        tokio::select! {
            event = events.poll() => {
                if let Event::Incoming(Incoming::Publish(p)) = event?
                    && p.topic == "homeassistant/status" && p.payload == "online" {
                    refresh.notify_one();
                }
            }
            result = &mut worker => return result,
        }
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let name = interface();
    if name.is_empty()
        || name.len() > 15
        || name.starts_with('.')
        || !name
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"_.-".contains(&c))
    {
        return Err("Set LAN_INTERFACE to the name of your wired LAN interface".into());
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() > 1 || args.first().is_some_and(|a| a != "--check") {
        return Err("Usage: ha-ipv6-monitor [--check]".into());
    }
    if !args.is_empty() {
        println!("LAN {:?}", Local::read()?);
        for (i, target) in TARGETS.into_iter().enumerate() {
            println!("TCP6 {} {}", i + 1, reachable(target).await?);
        }
        return Ok(());
    }
    loop {
        if let Err(e) = session().await {
            eprintln!("Monitoring interrupted: {e}");
        }
        sleep(Duration::from_secs(10)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const ADDRESS: &str = "20010db8000000000000000000000001 02 40 00 00 eth0";
    const ROUTE: &str = "00000000000000000000000000000000 00 00000000000000000000000000000000 00 fe800000000000000000000000000001 00000400 00000000 00000000 00400003 eth0";
    #[test]
    fn all_lan_states() {
        assert_eq!(Local::parse(ADDRESS, ROUTE).label(), "Address and route");
        assert_eq!(Local::parse("", ROUTE).label(), "No address");
        assert_eq!(Local::parse(ADDRESS, "").label(), "No route");
        assert_eq!(Local::parse("", "").label(), "No address or route");
    }
    #[test]
    fn reject_vpn_local_and_tentative() {
        for addr in [
            ADDRESS.replace(NIC, "tun0"),
            ADDRESS.replace("2001", "fd00"),
            ADDRESS.replace("2001", "fe80"),
            ADDRESS.replace("00 eth", "40 eth"),
            ADDRESS.replace("00 eth", "08 eth"),
        ] {
            assert!(!Local::parse(&addr, ROUTE).address);
        }
    }
    #[test]
    fn reject_wrong_routes() {
        for route in [
            ROUTE.replace(NIC, "tun0"),
            ROUTE.replace("00400003", "00200200"),
            ROUTE.replacen(" 00 ", " 40 ", 1),
        ] {
            assert!(!Local::parse(ADDRESS, &route).route);
        }
    }
}

# hermes-swarm

Hermes plugin to connect independent hermes nodes as one network, allowing for cross-client communication and remote tool execution

> [!WARNING]
> ONLY RUN THIS ON A TRUSTED NETWORK; THERE IS NO AUTHENTICATION AND ANY CONNECTED HERMES INSTANCE CAN EXECUTE ARBITRARY COMMANDS ON CONNECTED NODES

## Why

I built this as a personal tool to orchestrate a swarm of hermes instances across multiple computers

My main issues were that existing methods had one of the following drawbacks:

- Setup time increased with a factorial factor such as connecting every machine to every other machine
- Remote tool execution is not supported
- Machines don't share their own peers to create a sort of mesh network

Instead, this one uses a centralized node (yes, this is not a mesh network but, hey, it atleast works)

## Requirements

This plugin requires that all of your machines share a common network

I personally did this by setting up an oracle server to act as a VPN with wireguard and give my devices an ip under 10.100.0.xxx
So my machines retain normal functionality but can tap into the swarmnet by going to 10.100.0.xxx

This just lets everything kind of act like it was on a LAN, the only drawback being you need some sort of server that has a public IP.

## How It Works

- Startup: Every node starts a HTTP server on 0.0.0.0:<port> (default 9957).
- Registration & Heartbeats: Non-host nodes POST their name, ip, and port to <host_url>/heartbeat immediately and every 15s in a background thread. The host stores entries in a table with a <ttl>s TTL (default 45).
- Peer Sync: Non-host nodes GET <host_url>/peers to refresh their local PeerTable.
- Remote Execution: Calling execute_remote_tool(peer_name, tool_name, args) looks up the peer and sends POST http://<peer.ip>:<peer.port>/execute.

## Setup

To set this up from this repo, download/clone it into `~/.hermes/plugins/hermes-swarm/` (or `$HERMES_HOME/plugins/hermes-swarm/`) on every machine, then enable it with `hermes plugins enable hermes-swarm` (or add `hermes-swarm` under `plugins.enabled` in `~/.hermes/config.yaml`) and restart Hermes.

1. On the central host node: set `host=true` in the plugin settings and configure `host_ip`, `port`, `node_name`, and `ip` as needed.
2. On each client node: leave `host=false` and set `host_ip` and `port` to reach the central host over your shared network.

```
hermes plugins enable hermes-swarm
```

USEFUL COMMANDS:

```
# Central host node
hermes config set --force plugins.entries.hermes-swarm.settings.host true
hermes config set --force plugins.entries.hermes-swarm.settings.host_ip 10.100.0.1
hermes config set --force plugins.entries.hermes-swarm.settings.port 9957
hermes config set --force plugins.entries.hermes-swarm.settings.ip 10.100.0.1

# Client node
hermes config set --force plugins.entries.hermes-swarm.settings.host false
hermes config set --force plugins.entries.hermes-swarm.settings.host_ip 10.100.0.1
hermes config set --force plugins.entries.hermes-swarm.settings.port 9957
hermes config set --force plugins.entries.hermes-swarm.settings.node_name ""
hermes config set --force plugins.entries.hermes-swarm.settings.ip ""

# Setup auth
hermes config set plugins.entries.hermes-swarm.settings.auth_token "YOURTOKENHERE"
```

DEFAULT VALUES:

- host=false
- host_ip=10.100.0.1
- port=9957
- node_name="" (calls socket.gethostname() if empty)
- ip="" (auto-detected, but can override)

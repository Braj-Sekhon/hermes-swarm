# Hermes Swarm

A plugin for the Hermes harness to connect independent hermes nodes as one network via a central node, allowing for cross-client communication and remote tool execution

> [!WARNING]
> AUTHENTICATION IS TURNED OFF BY DEFAULT! PLEASE CONFIGURE AN AUTH TOKEN TO AUTOMATICALLY TURN ON AUTHENTICATION
>
> ONLY RUN THIS ON A TRUSTED NETWORK; ANY CONNECTED HERMES INSTANCE CAN EXECUTE ARBITRARY COMMANDS ON OTHER NODES

## Why

I built this as a personal tool to orchestrate a swarm of hermes instances across multiple computers as I couldn't find suitable tools that met all my needs.

My main issues were that existing methods had one of the following drawbacks:

- Setup time increased with an exponential factor such as connecting every machine to every other machine (the standard way to connect other machines on Hermes)
- Remote tool execution is not supported
- Machines don't share their own peers to create a sort of mesh network

While this plugin isn't a mesh network, it uses a centralized node (which was far simpler to make), and it works to a point where I am satisfied.

## Requirements

This plugin requires that all of your machines share a common network or have public IPs.

I personally made them all share a common network by setting up an Oracle server to act as a VPN with wireguard and give my devices an ip under 10.100.0.0/24. So my machines retain normal functionality but can tap into the swarmnet by going to 10.100.0.0/24

This just lets everything kind of act like it was on a LAN, the only drawback being you need some sort of server that has a public IP or for all of your machines to be on a literal LAN.

On the other hand, you could configure everything to have public IPs and it'd work just fine.

## How It Works

- Startup: Every node starts a HTTP server on 0.0.0.0:<port> (default 9957).
- Registration & Heartbeats: Non-host nodes POST their name, ip, and port to <host_url>/heartbeat immediately and every 15s in a background thread. The host stores entries in a table with a <ttl>s TTL (default 45).
- Peer Sync: Non-host nodes GET <host_url>/peers to refresh their local PeerTable.
- Remote Execution: Calling execute_remote_tool(peer_name, tool_name, args) looks up the peer and sends POST http://<peer.ip>:<peer.port>/execute.

## Setup

To set this up from this repo, download/clone it into `~/.hermes/plugins/hermes-swarm/` (or `$HERMES_HOME/plugins/hermes-swarm/`) on every machine, then enable it with `hermes plugins enable hermes-swarm` (or add `hermes-swarm` under `plugins.enabled` in `~/.hermes/config.yaml`) and restart Hermes.

1. On ALL nodes, setup a shared auth token!
2. On the central host node: set `host=true` in the plugin settings and configure `host_ip`, `port`, `node_name`, and `ip` as needed.
3. On each client node: leave `host=false` and set `host_ip` and `port` to reach the central host over your shared network.

```
hermes plugins enable hermes-swarm
```

USEFUL COMMANDS:

```
# Setup auth
hermes config set plugins.entries.hermes-swarm.settings.auth_token "YOURTOKENHERE"

# Central host node
hermes config set plugins.entries.hermes-swarm.settings.host true
hermes config set plugins.entries.hermes-swarm.settings.host_ip 10.100.0.1
hermes config set plugins.entries.hermes-swarm.settings.port 9957

# Client node
hermes config set plugins.entries.hermes-swarm.settings.host false
hermes config set plugins.entries.hermes-swarm.settings.host_ip 10.100.0.1
hermes config set plugins.entries.hermes-swarm.settings.port 9957
hermes config set plugins.entries.hermes-swarm.settings.node_name ""
```

## (OPTIONAL) Supergateway MCP

This plugin has the ability to run a supergateway MCP (default port 9958) alongside the swarm http server. I wanted my machines to be able to have a single http endpoint for MCP that connects all their MCP services to it, and so I found [supergateway](https://github.com/supercorp-ai/supergateway) and built functionality around that.

By default, the config file is named server.json and is stored inside the plugin folder. If it doesn't exist and supergateway is enabled, an empty config will be created.

When agents grab the list of connected nodes, the various supergateway MCP urls will be present in said list. You can ask your agent to utilize the call_mcp tool to talk to the remote MCPs (this is recommended because the presence of an auth token will make supergateway run with that auth token as its API key).

## Avaliable Tools
- list_peers: Returns the list of connected peers, their names, IPs, and any MCP urls they expose via supergateway
- execute_remote_tool: Executes a tool on a peer
- post_chat: Writes a message to the shared chatboard on the net
- read_chat: Reads messages from the shared chatboard
- call_mcp: Calls functions on a connected peer's MCP
- prompt_peer: Sends a one-shot prompt to a connected peer

## DEFAULT VALUES:

Authentication

- auth_token = "" (AUTH DISABLED IF EMPTY)!

Basic Settings

- host = false
- host_ip = "10.100.0.1"
- port = 9957
- node_name = "" (calls socket.gethostname() if empty)
- ip = "" (auto-detected, but can override)

QOL

- stop_all_logs = false
- stop_annoying_logs = true
- auto_update = true

Supergateway

- enable_supergateway = false
- supergateway_port = 9958
- supergateway_config = "" (defaults to server.json inside the plugin directory)
- supergateway_command = "npx -y supergateway"

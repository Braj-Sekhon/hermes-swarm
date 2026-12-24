# hermes-swarm

Plugin that allows you to connect independent hermes nodes to a single central node that maintains a registry of the entire network and allows for cross-client communication and remote tool execution

> [!WARNING]
> Currently in progress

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

## Setup

DEFAULT VALUES:

- Swarm port is on 9957

# Distance Vector Routing Simulation

A Python simulation of distance vector routing protocol behaviour, 
inspired by RIPng (RFC 2080). Developed as part of CS3S661 Computer 
Networks at the University of South Wales.

## Overview

Four virtual routers communicate over UDP sockets, exchanging routing 
tables and applying the Bellman-Ford algorithm to build and maintain 
routing tables. The simulation demonstrates:

- Automatic network convergence
- Split horizon and poison reverse loop prevention
- Neighbour failure detection and automatic rerouting
- Network recovery when a failed router comes back online

## Network Topology
A
   / \
  1   1
 /     \
B---1---C
 \     /
  1   1
   \ /
    D
    ## How to Run

Start each router in a separate terminal window:
python router.py configs/router_a.json
python router.py configs/router_b.json
python router.py configs/router_c.json
python router.py configs/router_d.json
To simulate a router failure, press Ctrl+C in any terminal window. 
The remaining routers will detect the failure and reroute automatically.

## Requirements

- Python 3.x
- No external libraries required

## File Structure
distance_vector_sim/
├── router.py          # Main router simulation script
├── configs/           # Per-router configuration files
│   ├── router_a.json
│   ├── router_b.json
│   ├── router_c.json
│   └── router_d.json
└── logs/              # Auto-generated log files per router
## References

- Hedrick, C.L. (1988) Routing Information Protocol. RFC 1058
- Malkin, G. and Minnear, R.E. (1997) RIPng for IPv6. RFC 2080

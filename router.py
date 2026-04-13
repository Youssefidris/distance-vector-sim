import socket
import json
import time
import threading
import sys
import os
from datetime import datetime


class Router:
    def __init__(self, config_file):
        # Load config
        with open(config_file) as f:
            config = json.load(f)

        # Basic identity
        self.name = config["name"]
        self.port = config["port"]
        self.neighbours = config["neighbours"]

        # Routing table — destination: {"cost": x, "next_hop": y}
        self.routing_table = {}

        # Track when we last heard from each neighbour
        self.last_heard = {}

        # Track how many rounds have happened
        self.round = 0

        # Has the network converged?
        self.converged = False

        # Previous table — to detect changes
        self.previous_table = {}

        # Set up logging
        os.makedirs("logs", exist_ok=True)
        self.log_file = f"logs/router_{self.name.lower()}.log"

        # Set up UDP socket
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("localhost", self.port))
        self.sock.settimeout(1.0)

        # Build initial routing table
        self.initialise_table()

    def initialise_table(self):
        # I can reach myself at cost 0
        self.routing_table[self.name] = {
            "cost": 0,
            "next_hop": "self"
        }

        # I can reach each neighbour at their direct cost
        for neighbour, info in self.neighbours.items():
            self.routing_table[neighbour] = {
                "cost": info["cost"],
                "next_hop": neighbour
            }
            # Record when we last heard from them (now)
            self.last_heard[neighbour] = time.time()

        self.log(f"Router {self.name} started on port {self.port}")
        self.log(f"Initial routing table: {self.get_table_snapshot()}")

    def log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{timestamp}] {message}"
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(entry + "\n")

    def get_table_snapshot(self):
        return {
            dest: info["cost"]
            for dest, info in self.routing_table.items()
        }

    def print_table(self):
        os.system('cls' if os.name == 'nt' else 'clear')
        print(f"╔{'═'*40}╗")
        print(f"║  ROUTER {self.name} — Round {self.round:<20}  ║")
        print(f"╠{'═'*40}╣")
        print(f"║  {'Destination':<12} {'Cost':<8} {'Next Hop':<12}  ║")
        print(f"║  {'-'*12} {'-'*8} {'-'*12}  ║")

        for dest in sorted(self.routing_table.keys()):
            info = self.routing_table[dest]
            cost = info["cost"]
            next_hop = info["next_hop"]
            if cost >= 16:
                cost_str = "∞ (DEAD)"
            else:
                cost_str = str(cost)
            print(f"║  {dest:<12} {cost_str:<8} {next_hop:<12}  ║")

        print(f"╠{'═'*40}╣")

        # Show neighbour status
        neighbour_status = ""
        for n in self.neighbours:
            alive = time.time() - self.last_heard.get(n, 0) < 10
            neighbour_status += f"{n} {'✅' if alive else '❌'}  "
        print(f"║  Neighbours: {neighbour_status:<26}  ║")

        status = "✅ CONVERGED" if self.converged else "🔄 UPDATING..."
        print(f"║  Status: {status:<30}  ║")
        print(f"╚{'═'*40}╝")
    def send_updates(self):
        while True:
            for neighbour, info in self.neighbours.items():
                # Check if neighbour is alive
                neighbour_alive = time.time() - self.last_heard.get(neighbour, 0) < 10

                # Build table to send — split horizon applied here
                table_to_send = {}
                for dest, route in self.routing_table.items():
                    # Split horizon — dont advertise a route back to
                    # the neighbour we learned it from
                    if route["next_hop"] != neighbour:
                        table_to_send[dest] = route["cost"]

                # Poison reverse — if we learned route via this neighbour
                # tell them cost is 16 (unreachable) so they dont loop
                for dest, route in self.routing_table.items():
                    if route["next_hop"] == neighbour:
                        table_to_send[dest] = 16

                # Package the message
                message = {
                    "from": self.name,
                    "table": table_to_send
                }

                # Send via UDP
                try:
                    self.sock.sendto(
                        json.dumps(message).encode(),
                        ("localhost", info["port"])
                    )
                except Exception as e:
                    self.log(f"Failed to send to {neighbour}: {e}")

            time.sleep(2)
    def receive_updates(self):
        while True:
            try:
                # Wait for incoming message
                data, addr = self.sock.recvfrom(4096)
                message = json.loads(data.decode())

                sender = message["from"]
                received_table = message["table"]

                # Update last heard time for this neighbour
                if sender in self.last_heard:
                    self.last_heard[sender] = time.time()

                # If this neighbour was dead, log recovery
                if sender in self.routing_table:
                    if self.routing_table.get(sender, {}).get("cost", 16) >= 16:
                        self.log(f"✅ Neighbour {sender} has recovered!")

                # Apply Bellman Ford with received table
                self.bellman_ford(sender, received_table)

            except socket.timeout:
                # No message received — check for dead neighbours
                self.check_timeouts()
            except Exception as e:
                self.log(f"Receive error: {e}")
    def bellman_ford(self, sender, received_table):
        changed = False

        # Cost to reach the sender directly
        if sender not in self.neighbours:
            return
        cost_to_sender = self.neighbours[sender]["cost"]

        # Apply Bellman Ford equation for each destination in received table
        for dest, cost_via_sender in received_table.items():

            # Total cost = cost to reach sender + senders cost to destination
            new_cost = cost_to_sender + cost_via_sender

            # Enforce max hops — RIPng rule
            if new_cost > 16:
                new_cost = 16

            # If destination not in our table yet — add it
            if dest not in self.routing_table:
                if new_cost < 16:
                    self.routing_table[dest] = {
                        "cost": new_cost,
                        "next_hop": sender
                    }
                    self.log(f"New route to {dest}: cost {new_cost} via {sender}")
                    changed = True

            # If we found a cheaper route — update it
            elif new_cost < self.routing_table[dest]["cost"]:
                old_cost = self.routing_table[dest]["cost"]
                self.routing_table[dest] = {
                    "cost": new_cost,
                    "next_hop": sender
                }
                self.log(f"Updated route to {dest}: {old_cost} → {new_cost} via {sender}")
                changed = True

            # If this route got worse and we were using this sender — update it
            elif (new_cost > self.routing_table[dest]["cost"] and
                  self.routing_table[dest]["next_hop"] == sender):
                old_cost = self.routing_table[dest]["cost"]
                self.routing_table[dest] = {
                    "cost": new_cost,
                    "next_hop": sender
                }
                self.log(f"Route to {dest} worsened: {old_cost} → {new_cost} via {sender}")
                changed = True

        # Update convergence status
        if changed:
            self.converged = False
        
        return changed
    def check_timeouts(self):
        for neighbour in self.neighbours:
            time_since = time.time() - self.last_heard.get(neighbour, 0)

            # If no update received in 10 seconds — mark as dead
            if time_since > 10:
                if (self.routing_table.get(neighbour, {}).get("cost", 0) < 16):
                    self.log(f"⚠️  Neighbour {neighbour} timed out — marking DEAD")
                    print(f"\n⚠️  NEIGHBOUR {neighbour} TIMED OUT — REROUTING...\n")

                    # Mark neighbour as unreachable
                    self.routing_table[neighbour] = {
                        "cost": 16,
                        "next_hop": "UNREACHABLE"
                    }

                    # Remove all routes that went through this neighbour
                    for dest in self.routing_table:
                        if self.routing_table[dest]["next_hop"] == neighbour:
                            self.routing_table[dest] = {
                                "cost": 16,
                                "next_hop": "UNREACHABLE"
                            }
                            self.log(f"Route to {dest} via {neighbour} removed")

                    self.converged = False
    def run(self):
        self.log(f"Router {self.name} starting up...")
        print(f"\n🚀 Router {self.name} starting on port {self.port}")
        print(f"📋 Neighbours: {list(self.neighbours.keys())}")
        print(f"⏳ Waiting for network to converge...\n")

        # Start sending updates in background thread
        send_thread = threading.Thread(
            target=self.send_updates,
            daemon=True
        )
        send_thread.start()

        # Start receiving updates in background thread
        receive_thread = threading.Thread(
            target=self.receive_updates,
            daemon=True
        )
        receive_thread.start()

        # Main loop — print table every 2 seconds
        while True:
            time.sleep(2)
            self.round += 1

            # Take snapshot before and after to detect convergence
            current_snapshot = self.get_table_snapshot()

            if current_snapshot == self.previous_table:
                self.converged = True
                if self.round > 1:
                    self.log(f"✅ Network converged at round {self.round}")
            else:
                self.converged = False
                self.log(f"Round {self.round} — table updated")

            self.previous_table = current_snapshot.copy()
            self.print_table()
if __name__ == "__main__":
    # Check config file was provided
    if len(sys.argv) < 2:
        print("Usage: python router.py configs/router_x.json")
        sys.exit(1)

    config_file = sys.argv[1]

    # Check config file exists
    if not os.path.exists(config_file):
        print(f"Error: Config file '{config_file}' not found")
        sys.exit(1)

    # Create and run the router
    try:
        router = Router(config_file)
        router.run()
    except KeyboardInterrupt:
        print(f"\n🔴 Router shutting down...")
        sys.exit(0)
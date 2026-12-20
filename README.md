# The Watcher

**Which apps just started talking to the network?** Set a baseline, open an app, then see each new peer as it appears in your terminal.

Linux · Python 3.10+ · Standard library only · No sudo required

![The Watcher running in demo mode, with traffic rates, masked IPs and a first-contact event](docs/dashboard.svg)

*The preview uses synthetic traffic. The live dashboard starts empty and fills as your system reports activity.*

## Try it in 30 seconds

Run these from the repository directory in a UTF-8 terminal.

```sh
python3 the-watcher --demo
```

Press **3** for first contacts. Press **b** to take a fresh baseline. A simulated peer will appear within eight seconds at the default sampling speed. Press **q** to quit.

To monitor your session, run the same program without the demo flag.

```sh
python3 the-watcher
```

Press **b** before launching an app, then **3** to watch for changes. Use **/** to filter by process name. Press **r** to reveal numeric IPs, and press it again before sharing your screen.

## What you can see

| View | What it shows |
| --- | --- |
| **1 · Apps** | Processes grouped by Linux process name, number of visible PIDs, sockets, distinct peers and measured TCP rates. Select an app and press Enter to see its sockets. |
| **2 · Sockets** | Current-user TCP and connected UDP endpoints, including the remote port, protocol, PID and state. The selected row shows endpoint details. |
| **3 · First contact** | The most recent 256 new combinations of app, protocol, peer IP and remote port since the baseline. Reconnecting from a different local port does not trigger another alert. |
| **4 · History** | Up to 120 one-minute buckets of interface traffic, peak combined rate and first contacts. Closing the program clears the session. |

The top two rows show **all users' interface totals** inside your network namespace. Each sparkline scales independently over the last 120 available samples. Virtual adapters and VPNs can count some traffic twice. App rates cover only visible TCP sockets with two consecutive measurements. UDP traffic, unobserved short connections and transport overhead can all make these numbers differ.

## Controls

| Key | Action |
| --- | --- |
| 1–4, Tab, ← → | Switch views |
| ↑ ↓ or j k | Select a row |
| Enter / Esc | Inspect an app / return or clear a filter |
| / | Filter the table. Enter applies and Esc clears |
| s | Cycle through combined rate, download, upload and name |
| b | Reset the first-contact baseline to the current sockets |
| n | Toggle the terminal bell for new contacts |
| r | Reveal or mask IPs |
| ? / q | Help / quit |

A terminal of 100 × 24 or larger works best. Compact layouts start at 64 × 14. Use a true-color terminal or set `NO_COLOR=1`.

## Command line

```sh
# Include connections to other programs on this machine
./the-watcher --loopback

# Show the contact log and ring the terminal bell when new peers appear
./the-watcher --view contacts --bell

# Print one masked, human-readable socket table
./the-watcher --view sockets --once

# Capture a masked JSON sample over a two-second interval
./the-watcher --json --interval 2

# Build a portable Python executable using only the standard library
python3 -B -m tools.build
python3 dist/the-watcher.pyz --demo
```

Use `--help` for the full list. When input or output is redirected, the program defaults to a single text snapshot. JSON uses bytes per second and `null` for unavailable rates. The program displays IPs in plain text if you explicitly use `--reveal`.

## Privacy and limits

- The Watcher opens no internet connections, calls no DNS or geolocation service, and captures no packet payloads. It reads kernel metadata and keeps history in RAM.
- IPs are replaced with temporary labels such as `peer-003`. Process names, PIDs, interface names, ports and timing remain visible. Masking is a presentation feature. Review terminal output before sharing it.
- Your user ID limits the socket list. Missing permissions or a process exiting can leave an owner marked `unknown`. Linux can shorten process names. Several programs with the same name appear together.
- First contact means newly observed since the baseline. It does not identify which side opened the connection or determine whether a peer is trustworthy. An incoming TCP session can also appear.
- The monitor samples periodically. It can miss brief connections, unconnected UDP traffic and traffic outside its namespace. Loopback is excluded by default.
- If the kernel denies socket diagnostics, the program tries the Linux socket tables. A dash means unavailable or still sampling. Zero means a measured interval with no observed increase.

## Development

```sh
make check
```

The tests use Python's standard library. A C compiler and Linux development headers enable an extra check against the native kernel data layout. The integration test connects only to its own temporary loopback listener. CI requires that test to run.

Read [How it works](docs/how-it-works.md) for a worked example, source map and troubleshooting. See [Contributing](CONTRIBUTING.md) to propose a change.

[MIT license](LICENSE)

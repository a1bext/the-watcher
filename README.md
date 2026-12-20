<h1 align="center">THE WATCHER</h1>

<p align="center">
  <img src="docs/watcher.webp" width="270" alt="The Watcher owl">
</p>

<h2 align="center">A privacy-focused network monitor for Linux</h2>

<p align="center">
  <strong>Which app just connected to a new address? Which one is using your bandwidth?</strong><br>
  Masked IPs by default · Session-only history · No account · No sudo for everyday use
</p>

<p align="center">
  <a href="https://github.com/a1bext/the-watcher/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/a1bext/the-watcher?style=for-the-badge&amp;color=54e4bf&amp;labelColor=172536"></a>
  <a href="https://github.com/a1bext/the-watcher/actions/workflows/test.yml"><img alt="Linux tests" src="https://img.shields.io/github/actions/workflow/status/a1bext/the-watcher/test.yml?branch=main&amp;style=for-the-badge&amp;label=Linux%20tests&amp;labelColor=172536"></a>
  <a href="#install"><img alt="Python 3.10 or newer" src="https://img.shields.io/badge/Python-3.10%2B-90acff?style=for-the-badge&amp;labelColor=172536"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/License-MIT-54e4bf?style=for-the-badge&amp;labelColor=172536"></a>
</p>

<p align="center">
  <a href="#quick-start"><strong>Try the demo</strong></a> ·
  <a href="#fedora">Fedora RPM</a> ·
  <a href="#debian-and-ubuntu">Debian / Ubuntu</a> ·
  <a href="#portable-python-file">Portable Python</a> ·
  <a href="#sudo-and-system-wide-monitoring">Sudo</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#keyboard-shortcuts">Keys</a> ·
  <a href="docs/how-it-works.md">How it works</a>
</p>

<p align="center">
  <img src="docs/demo.gif" width="100%" alt="Set a baseline with b, press 3 to see two new masked peers, then press 5 and Enter to inspect Firefox traffic by minute.">
  <br><em>15-second demo with synthetic traffic.</em> · Still image in <a href="docs/dashboard.png">PNG</a> or <a href="docs/dashboard.svg">SVG</a>
</p>

## Quick start

Try it in a Linux terminal with Git and Python 3.10 or newer. The demo uses synthetic data and needs no sudo or system-wide install.

```sh
git clone https://github.com/a1bext/the-watcher.git
cd the-watcher
./the-watcher --demo
```

1. Press **b** to remember the current connections, then **3** to open **First contact**. Wait up to eight seconds for a new masked peer.
2. Press **5**, select an app and press **Enter** to see its TCP usage by minute.
3. Press **q** to quit. Run `./the-watcher` to watch your own apps.

**On your machine**, press **b**, open a website and press **3**. Use **/** to filter by browser name. If the browser reused an existing connection, there may be no new entry.

[Did you spot a new peer? Share first-run feedback](https://github.com/a1bext/the-watcher/issues/new?template=first-run.yml) with your distro and the first thing that helped or got in the way. No logs needed.

## Highlights

| View | Question it answers |
| --- | --- |
| **1 · Apps** | Which process is using the most TCP bandwidth right now? |
| **2 · Sockets** | Which peer, port, protocol and PID belong to a connection? |
| **3 · First contact** | Which combinations of app, protocol, remote address and port appeared after I set the baseline? |
| **4 · History** | When did traffic peak across my network interfaces? |
| **5 · Usage** | How many TCP bytes did each app transfer during this session, including apps that have closed? |

**New in v0.2** — per-app minute history, desktop notifications, offline country labels and an opt-in administrator view. [Read the release notes](docs/releases/v0.2.0.md).

In three 60-second runs of the synthetic demo, median CPU use was 0.47% of one core and median peak memory was 19.91 MiB. Live monitoring adds socket and process lookups. [See the measurements or run your own test](docs/benchmark.md).

## Install

Pick one installation method. The core monitor uses the Python standard library.

The commands for Fedora, Debian and Ubuntu use `curl` to show download progress and errors. Run them in an empty directory. Installation starts only after the package passes its checksum check.

For manual downloads, save [SHA256SUMS](https://github.com/a1bext/the-watcher/releases/download/v0.2.0/SHA256SUMS) alongside your file. Run `sha256sum --check --ignore-missing SHA256SUMS` in that directory and confirm your file reports **OK** before using it.

### Fedora

```sh
release=https://github.com/a1bext/the-watcher/releases/download/v0.2.0
pkg=the-watcher-0.2.0-1.noarch.rpm
curl -fL --progress-bar -O "$release/$pkg" &&
  curl -fsSL -O "$release/SHA256SUMS" &&
  awk -v pkg="$pkg" '$2 == pkg' SHA256SUMS | sha256sum --check - &&
  sudo dnf install "./$pkg" &&
  the-watcher --demo
```

[Download the Fedora RPM manually](https://github.com/a1bext/the-watcher/releases/download/v0.2.0/the-watcher-0.2.0-1.noarch.rpm)

### Debian and Ubuntu

```sh
release=https://github.com/a1bext/the-watcher/releases/download/v0.2.0
pkg=the-watcher_0.2.0-1_all.deb
curl -fL --progress-bar -O "$release/$pkg" &&
  curl -fsSL -O "$release/SHA256SUMS" &&
  awk -v pkg="$pkg" '$2 == pkg' SHA256SUMS | sha256sum --check - &&
  sudo apt install "./$pkg" &&
  the-watcher --demo
```

[Download the Debian package manually](https://github.com/a1bext/the-watcher/releases/download/v0.2.0/the-watcher_0.2.0-1_all.deb)

### Portable Python file

Download [the-watcher.pyz](https://github.com/a1bext/the-watcher/releases/download/v0.2.0/the-watcher.pyz). Run it directly without installing anything system-wide.

```sh
sha256sum --check --ignore-missing SHA256SUMS
python3 the-watcher.pyz --demo
python3 the-watcher.pyz
```

<details>
<summary><strong>Build from source and install for every user</strong></summary>

Run these commands from the cloned repository. The build runs as your normal user. The final install command puts a root-owned copy in `/usr/local/bin` and replaces any existing file at that path.

```sh
python3 -B -m tools.build
sudo install -Dm755 dist/the-watcher.pyz /usr/local/bin/the-watcher
the-watcher --version
```

The packaged executable uses `/usr/bin/python3`. Check that it is version 3.10 or newer. For a different interpreter, use the portable file directly.

</details>

## Sudo and system-wide monitoring

**Start without sudo** for your own apps. Administrators can add `--all-users` to inspect visible socket owners across accounts on a machine they manage. The dashboard marks this scope with **ALL** and appends the numeric UID to each app name. IP masking stays on.

After installing the RPM or DEB, run one of these commands.

```sh
# Watch all visible users in the current network namespace
sudo /usr/bin/the-watcher --all-users

# Include local services and show their connected sockets
sudo /usr/bin/the-watcher --all-users --loopback --view sockets

# Print one masked, machine-readable snapshot
sudo /usr/bin/the-watcher --all-users --json
```

For a manual installation, substitute `/usr/local/bin/the-watcher`. Use an installed, trusted copy for privileged monitoring. Running with sudo alone selects the root account. The broader view requires the explicit flag.

<details>
<summary><strong>Monitor a Docker container on your Linux host</strong></summary>

Use a running container you administer. Replace `my-container` with its name. This example uses the installed RPM or DEB and the host's `nsenter` tool.

```sh
pid=$(docker inspect --format '{{.State.Pid}}' my-container) &&
  [ "$pid" -gt 0 ] &&
  sudo nsenter --target "$pid" --net -- /usr/bin/the-watcher --all-users
```

Only the network namespace changes. A container sharing its network with other containers or the host will show shared traffic. This command assumes a local Docker engine and an account already authorized to inspect the container.

</details>

## Usage

Examples below use the installed command. In a source checkout, use `./the-watcher` instead.

```sh
# Compare session totals, including apps that have closed
the-watcher --view usage

# Start on First contact and ring the terminal bell for new peers
the-watcher --view contacts --bell

# Show TCP and connected UDP peers twice a second
the-watcher --view sockets --interval 0.5

# Print one table, then exit
the-watcher --once --view apps

# Print a masked JSON snapshot over a two-second interval
the-watcher --json --interval 2

# Show raw IPs in the terminal. Keep this view private.
the-watcher --view sockets --reveal
```

<details>
<summary><strong>Desktop alerts</strong></summary>

Install the optional `notify-send` utility if your desktop does not already include it. Choose the command for your distribution.

```sh
# Fedora
sudo dnf install libnotify

# Debian or Ubuntu
sudo apt install libnotify-bin
```

```sh
the-watcher --notify --view contacts
```

The desktop sees a count such as “3 new contacts”. Notifications contain no app names or IP addresses. Alerts are grouped to at most one message per ten seconds. Your desktop may retain notification history. This option requires an interactive, non-root desktop session.

</details>

<details>
<summary><strong>Offline country lookup</strong></summary>

Supply a local, headerless CSV or CSV.gz with three fields per row, in order — first IP, last IP, two-letter country code. IPv4 and IPv6 ranges are supported. The [DB-IP Country Lite CSV](https://db-ip.com/db/download/ip-to-country-lite) is one compatible source. Follow the database provider's attribution terms. No database is bundled or downloaded automatically.

```sh
the-watcher --view sockets --geoip ~/Downloads/countries.csv.gz
```

Labels are approximate. The country is shown next to the masked peer. A country code describes an address range and cannot establish a person's location.

</details>

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| **1–5** or **Tab** | Choose a view |
| **↑ ↓** or **j k** | Select a row |
| **Enter** | Inspect sockets in Apps or minute totals in Usage |
| **Esc** | Clear the search or return to the previous view |
| **/** | Search the current table |
| **s** | Sort Apps or Sockets by traffic, download, upload or name |
| **b** | Clear first contacts and use current peers as the new baseline |
| **n** | Toggle the terminal bell |
| **r** | Reveal or mask IPs |
| **?** or **q** | Open help or quit |

For the full option list, run `the-watcher --help`. For monochrome output, use `--no-color`. The compact dashboard fits 64 × 14 cells. A UTF-8 terminal at 100 × 24 or larger gives the clearest view.

## Privacy and accuracy

- The monitor reads Linux socket and interface metadata. It collects no packet payloads, sends no telemetry and makes no DNS requests. Session history stays in memory.
- Masking hides IP fields. Process names, UIDs in admin mode, PIDs, ports, interface names and optional country labels remain visible. Review snapshots before sharing.
- Interface totals cover all users in the network namespace. VPNs and virtual interfaces can count the same bytes twice. Per-app totals include only TCP sockets with counters in consecutive samples. UDP bytes and short-lived connections may be missing.
- A dash means no measurement is available. A zero means the sampled counter did not increase. A new peer can be an incoming connection. An alert alone says nothing about intent.

[How the counters work](docs/how-it-works.md) · [Report an issue](https://github.com/a1bext/the-watcher/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [MIT license](LICENSE)

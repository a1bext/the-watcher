# How The Watcher works

The dashboard answers two separate questions. How much traffic passed through the visible interfaces? Which connected sockets can the current user associate with an application?

## Trace one refresh

1. **Read interfaces.** In `watcher/linux.py`, `interfaces()` parses the first and ninth numeric fields after each interface name in `/proc/net/dev`. These are cumulative receive and transmit bytes. The program skips `lo` unless you pass `--loopback`.
2. **Read TCP counters.** `tcp_dump()` sends a read-only socket diagnostics request to the kernel for each IP family. It requests `INET_DIAG_INFO`. The decoder reads the TCP bytes received and acknowledged from the returned `tcp_info` structure. Addresses and ports use network byte order. The counters use the host's byte order. The test fixture in `tests/fixture.c` checks the decoder using actual Linux headers.
3. **Allow partial data.** On a failed TCP dump, that address family uses `/proc/net/tcp` or `tcp6` for the rest of the run. UDP uses `udp` and `udp6`. The program ignores sockets with no remote port and entries without an inode. Socket queue depths do not measure bandwidth, so the fallback leaves rates blank.
4. **Match sockets to processes.** A descriptor such as `/proc/123/fd/7` can point to `socket:[456]`. The inode 456 links the socket to PID 123. The Watcher reads `comm` for its short process name. It uses the lowest visible PID for a shared inode so one socket contributes at most once. The watcher does not read process arguments, environment variables or packet contents.
5. **Compare samples.** `watcher/model.py` tracks the socket cookie, inode and endpoints across ticks. Only a matching socket with counters in both samples gets a rate. New interfaces start at their current counters. Negative deltas after counter resets are clamped to zero.
6. **Draw the views.** `watcher/ui.py` produces a grid of colored text spans. `watcher/terminal.py` turns those spans into terminal controls. The repository preview renders the same layout as SVG using synthetic samples from `watcher/demo.py`.

## Work through the numbers

Suppose a TCP socket reports 2,048 received bytes in the first sample and 8,192 two seconds later. The rate is (8,192 − 2,048) / 2 = 3,072 bytes per second, or 3 KiB/s. Two such sockets owned by the same app add up to 6 KiB/s. A third socket that just appeared contributes nothing until its next sample. The upload estimate uses acknowledged TCP bytes, so it can lag behind a send.

The interval comes from a monotonic clock. Wall time is used only for labels and minute buckets. Every interval is counted in the minute in which it ends. Peak means the largest combined download and upload rate sampled in that bucket.

## What triggers an alert?

The first sample silently seeds the baseline. A later sample counts a contact when its combination of user ID, short app name, protocol, remote IP and remote port is absent from the remembered set. The local port and PID are intentionally excluded. A browser can open several connections to the same peer without producing duplicate alerts.

Pressing **b** clears the event list and uses the currently visible sockets as the new baseline. Old minute counts remain in History. The session keeps at most 8,192 recently observed contact keys and 8,192 temporary IP labels. Evicted peers may appear as new if observed again. A newly discovered owner can also change a key.

## Verify a local change

- Run `python3 -B -m unittest discover -s tests -v` after editing the code.
- Run `WATCHER_REQUIRE_LIVE=1 make check` on a regular Linux host to require the real loopback transfer.
- Run `python3 -B -m tools.preview` after editing the interface. Inspect `docs/dashboard.svg` before committing.
- For a first contribution, add a sort option for the number of distinct peers. Start in `Dashboard.entries()` and test an app with both TCP and UDP connections.

## Troubleshooting

| Symptom | Explanation and next step |
| --- | --- |
| Empty Apps view | There may be no sustained connected sockets for your user. Try the demo, then use `--loopback` for local services. |
| TCP rates unavailable | A restricted environment can deny kernel socket diagnostics. Try a normal host terminal. No privilege escalation is required by the application. |
| Download graph moves while all apps are idle | Interface counters include other users, UDP and virtual interfaces. A short transfer can also finish between samples. |
| Wrong-looking alignment | Use a UTF-8 monospace terminal, widen the window and try `--no-color`. |
| Bell is silent | Check that terminal bells are enabled. The first sample is deliberately quiet. |

## Linux references

- [Kernel interface statistics](https://docs.kernel.org/networking/statistics.html)
- [Socket diagnostics](https://man7.org/linux/man-pages/man7/sock_diag.7.html)
- [Socket descriptors and inodes](https://man7.org/linux/man-pages/man5/proc_pid_fd.5.html)
- [TCP fallback tables](https://docs.kernel.org/networking/proc_net_tcp.html)
- [Linux TCP UAPI header](https://github.com/torvalds/linux/blob/master/include/uapi/linux/tcp.h)

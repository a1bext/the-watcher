# What does the demo cost to run?

The interactive demo used a median **0.47% of one CPU core** and **19.91 MiB peak resident memory** across three runs. These measurements cover the dashboard and synthetic traffic. Live monitoring also has to look up sockets and processes, so its cost depends on your machine and workload.

| Run | Elapsed | CPU time as a share of one core | Peak RSS |
| --- | ---: | ---: | ---: |
| 1 | 60.10 s | 0.413% | 20.02 MiB |
| 2 | 60.04 s | 0.467% | 19.91 MiB |
| 3 | 60.06 s | 0.492% | 19.87 MiB |

Tested with The Watcher v0.2.0 in a sandbox on Fedora Linux 45, Python 3.15.0 and Linux `7.2.11-300.fc45.x86_64`. Each run started a fresh process on the Apps view in a 100 × 24 pseudo-terminal with one-second updates.

## Repeat the test

From the repository root, run the following as your normal user.

```sh
python3 -B tools/benchmark.py
```

To measure your own workload, run this while using your usual apps. The live test reads local network metadata. The harness discards terminal output and prints only environment information and resource measurements.

```sh
python3 -B tools/benchmark.py --live --seconds 60 --runs 3
```

The [harness](../tools/benchmark.py) sends **q** at the end of each run. It divides the child process's user and system CPU time by wall time, including startup and shutdown. Peak RSS is the Linux high-water mark from `wait4`, converted from KiB to MiB. The figures exclude the parent harness and any graphical terminal renderer.

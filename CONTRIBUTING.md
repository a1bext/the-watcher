# Contributing to The Watcher

To reproduce the dashboard without sharing live traffic, run `python3 the-watcher --demo`. For a quick bug report, include the Python version, Linux distribution, terminal size, keys you pressed and what you expected to see. Replace private details with fictional data.

## Propose a change

1. Create a branch for one change.
2. Add a small test that demonstrates the behavior. Use documentation addresses such as `192.0.2.10` or `2001:db8::1`.
3. Run `make check`. If the terminal layout changed, run `make preview` and inspect the generated image.
4. In the pull request, describe the problem, the fix, which tests ran and any limitations.

The monitor must continue to work offline. Keep demo data synthetic, preserve masked output by default and avoid collecting process arguments, environment variables or packet contents. Changes to visible data should include a masking test. For questions about the architecture, start with [How it works](docs/how-it-works.md).

# Verification report

The latest recorded Windows regression passed 52 tests on Python 3.12 and 3.14. The Windows HTTPS preview and browser workflows passed. The controlled Linux namespace run verified DHCP, forwarding, shaping, throttling, upload quota blocking and session termination, with measured rates in [TESTING.md](TESTING.md#acceptance-checks).

The operator subsequently reported passing manual multi-VM DHCP, forwarding, shaping, quota, session, Student A/B and browser checks. The prior setup session separately recorded HTTP 200 for Student B's external HTTPS request and the Windows admin endpoint. No additional measurements were supplied with the manual report.

Earlier namespace testing encountered guest soft lockups and an iperf crash. Calendar rollover, detailed reverse quota measurements, full outage recovery and other unmeasured negative cases remain open. See the [test matrix](TESTING.md) for exact scope and [audit summary](docs/PROJECT_AUDIT.md) for fixes. No new tests were run for the documentation update.

The current [public screenshot gallery](README.md#screenshots) includes the owner-supplied student directory and Student B plan details, alongside the previously recorded live traffic charts. The captures illustrate the working interface and are not additional controlled acceptance measurements.

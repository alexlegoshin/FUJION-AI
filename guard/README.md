# Watchdog socket policy

Updated at the user's request on 2026-11-22:

- **85 C:** immediately arm socket relief, warn, close the listed stress processes and set the WSL relief flag. There is no socket-warning escalation after 20 seconds.
- **90 C after socket relief is armed:** immediately schedule shutdown, without another three-sample qualification.
- **95 C without prior relief:** also schedule shutdown immediately, retaining the cancellable 15-second shutdown window to tolerate a sudden bad reading.
- During either socket-triggered countdown, cancel shutdown **only below 85 C**. A drop to 85 or 89 C does not cancel it. Socket checks target five-second spacing (initial reading, +5, +10 seconds); normal polling can detect cooling earlier. Actual scheduling depends on Windows and sensor responsiveness.

The existing shutdown delay is 15 seconds, not an additional validation interval followed by another delay. Socket relief resets when the socket cools below 85 C. Sudden critical readings also initiate relief. Quick socket incident archives omit potentially blocking external diagnostics so the countdown's sensor checks can continue.

Tctl, GPU and +12 V thresholds and their escalation rules are retained. A confirmed independent emergency prevents socket cooling from cancelling that shutdown. In particular, the user's voltage settings remain 11.0 V warning / 10.65 V shutdown.

`tests/test_socket_policy.ps1` loads selected functions with side effects stubbed and simulation enabled. It checks 16 scenarios without entering the watchdog loop, reading sensors, running replay/live tests or issuing actual shutdown commands.

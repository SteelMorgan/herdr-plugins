# herdr-capacity-guard (Herdr App)

App instance of `../../plugins/herdr-capacity-guard`. The retry state machine
(capacity / compact-stream / DSH turn error), cooldowns, prompt-hash
suppression, composer exclusion and attention semantics are unchanged — see
the TUI README and tests.

Adapted transport:
- `agent.list` → `hc ls --json` (TUI-shaped records; `pane_id` is the terminal
  address, local `t7` or remote `dev/t3`);
- `pane.read` → `hc read <t> --lines 240`;
- `agent.prompt` + Docker mirror fallback → one `hc send <t> "Продолжить"`
  (remote machines are native addresses; no mirror route exists in the App);
- socket `events.subscribe` → `hc events --json` (snapshot + created/status/
  finished); output matching is replaced by the existing 5 s idle scan plus
  status-event inspection;
- attention labels/notifications → `herdr.guard` terminal label +
  `attention.json` in the state dir; the herdr-plugins mod renders the labels
  and posts toasts (click focuses the agent);
- fcntl//proc/SIGTERM → cross-platform FileLock, pid check and stop file.

Run on ONE central machine: `python bin/guard.py start|stop|status|kick`. State:
`~/.local/state/herdr-app/herdr-agent-guard/` (override
`HERDR_PLUGIN_STATE_DIR`). The mod's startup hook starts it automatically.

## Bounded reconnect + manual kick

Every reconnect spawns `hc`, and on a managed machine that becomes an SSH login
plus a `herdr-core connect` on the far side; while the machine was out, an
unbounded 1→30 s loop turned into a storm of lingering connects. The event
stream now tries **5 times with growing delays (5, 15, 30, 60, 120 s)** and then
**suspends**: it stops calling `hc` entirely (the idle scan and machine probes
pause too) and waits for a manual kick.

- `guard.py kick` (or the plugin's **Kick** action) resumes it as soon as the
  core/machine is reachable again;
- `guard.py status` reports `connection.json` — `connected`, `reconnecting`
  (attempt N) or `suspended` with the reason;
- the attempt counter resets after a connection that lasted ≥ 60 s.

## Per-machine circuit breaker

The event stream can stay alive while one machine is dead: `hc read dev/t3ck`
then answers `dev didn't answer within 3 s` on every scan, and each such call
spawns a fresh SSH login + `herdr-core connect` on the far side (that is how
188 connects accumulated during the 2026-12-01 outage). Now **5 consecutive
failed calls to the same machine pause that machine**: its calls fail fast
without starting `hc`, the state lands in `connection.json` (`suspended`,
reason `… hc failures for machine dev; manual kick required`), and one
`guard.py kick` clears the counters and resumes. Other machines and local
terminals keep working.
# Native sandbox repair and task networking

The user approved fixing the sandbox and replacing blanket network denial with task-level authorization. Ordinary exercises stay offline; API/HTTP exercises can opt in; newly launched Work tasks allow networking by default and can opt out. A task's saved network grant applies throughout that run. File access remains limited to the interpreter/system prerequisites and the isolated task directory; original source changes still require acceptance.

## Verified cause and selected implementation

The installed Codex CLI is 0.162.0-alpha.2. `unelevated` rejects split read restrictions. A native MXC experiment succeeds on this Windows host with permitted scratch read/write, denied outside read/write, and denied offline networking. App Server and command environment filters must both preserve non-secret Windows platform directory variables; otherwise MXC cannot locate its platform directory.

Use explicit MXC on Windows by default. Make the implementation configurable to `mxc` or `elevated`; never automatically provision Windows users/firewall rules, retry a failed command with broader privileges, or fall back to unrestricted execution. Elevated provisioning is only relevant if a different machine lacks MXC. Docker/WSL migration is outside this repair.

PowerShell's selected runtime directory also needs read-only access because Codex bundles it outside System32. Under split read isolation, resolving a task path through a protected project parent fails; use a process-local PSDrive rooted directly at the task instead of allowing reads on that parent. Native probes cover both Python and PowerShell, and a separate native check verifies that a read-only task cannot write even inside its own directory.

## API and persistence

Store an immutable `network_enabled` Boolean in ExecutionRun.input_data, avoiding a new database column. Exercise submission defaults to false; Work launch defaults to true. Preserve existing file permission levels 0/1 and enforce the separate network capability independently. Legacy runs without a network field remain offline. A permission request can use the saved network grant but cannot grant new external file roots or escape the sandbox.

Independent review identified that allowing localhost networking also exposes the unsandboxed application API. Protect every management API with a separate random browser capability stored outside task roots, delivered only through a private local launch document and cleared URL fragment. Public pages must not issue it. Keep the existing run-scoped model Gateway credential separate; neither a forged local Origin nor an active model credential may authorize material imports, settings, project reads or source acceptance. The live online probe and real exercise must verify this boundary.

## Readiness and tests

Probe offline and online profiles separately, retain per-profile results, and include the sandbox implementation and policy version in the readiness fingerprint. Offline success enables ordinary exercise execution. Online success additionally requires the same file boundaries, connection to a temporary localhost listener, and a small HTTPS request without credentials. Online failures must not disable a proven offline profile. Missing, stale, or changed probes block the affected profile.

Verify Python exercises through the real Worker and native command/exec, including both passing and failing code, timeout/cancellation, and networking opt-in. Verify a real coding task in a temporary imported project, review its diff/test evidence, and confirm that the source remains untouched until acceptance. Test authorization/persistence regressions, browser controls, and production build. Keep diagnostic artifacts under ignored data/.

References: [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox), [permission profiles](https://learn.chatgpt.com/docs/permissions).

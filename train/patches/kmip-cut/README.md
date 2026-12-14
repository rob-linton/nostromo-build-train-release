# kmip-cut: the S19 KMIP tests in the cut's whole-test set and the twice-daily rows (STAGED; waits for the server)

> **Observer YES, 14 Dec 2026 ~18:21Z, in a smaller form (relayed by the XO):** a Cosmian KMS binary runs as the builder user
> under a `systemd --user` unit, with no root and no container runtime. Its certificates are self-generated in a 0700
> folder (no SSM) and it listens on loopback only. The preflight prints `COULD-NOT-LOOK` and exits non-zero when the server
> is down, and that grades RED. `T:kmip-interop` is REQUIRED in the cut's set and the scheduled set, and a missing step
> grades RED, before the RC. worker_b first; the script reads the host from its environment, so it moves to node_d if the
> Captain moves the rows. Lane 10's PR body says which form it took; the step follows it, so `KMIP_INTEROP_PKI` may be
> that local folder, not SSM. Where the text below says SSM or container, this form replaces it.

Plan item S19.7, ordered by the XO on 14 Dec 2026 (observer 05:12 AEDT, directive 3). The S19 KMIP tests print `OPT-IN` on our
hosts, so no cut has ever run them. Lane 10 is standing up a Cosmian KMS container on node_a, due Fri 18 Dec. This is the
same shape as the chat-suite change (A130): a named step, its environment, and a missing or `OPT-IN` step graded RED. It
installs first, then the diff goes to the observer.

## The tests

- `backend/crates/sample_project-crypto/tests/pr_2026_12_14_s19_1_kmip_interop_tests.rs` (on main);
- `.../pr_2026_12_15_s19_6a_kmip_cosmian_switch_tests.rs` (#86730, open against integration);
- and the S19 KMIP test files still to come. The step finds them by the name pattern `pr_*_s19_*kmip*`, so a new file joins
  with no train change.

They opt in through `prereq::opt_in` (sample_project-api-verify/src/prereq.rs:71). It needs two settings:

- `KMIP_INTEROP_ADDR`: the server as `host:port`;
- `KMIP_INTEROP_PKI`: a folder holding `ca.pem`, `sampleci-kmip.pem`/`.key`, `intruder.pem`/`.key`, `rogue.pem`/`.key` and
  `rogue-ca.pem`. The server's certificate must name `localhost`.

When either is unset, the test prints `OPT-IN: <test> <var> is not set ...` on stderr and returns. Graders count that line as
NOT RUN, never as a pass.

## The step

The label is `T:kmip-interop`. It is added to the cut's whole-test row (`crall`) and to the twice-daily rows for main and int
(the same place as `crsched`/`crschedi`). It runs one cargo invocation with one `--test <name>` for each file matching
`backend/crates/sample_project-crypto/tests/pr_*_s19_*kmip*.rs` at that commit. A commit with no such file makes the step
print `KMIP-NONE` and pass; main before the first file is the only such case.

Its environment:

- `KMIP_INTEROP_ADDR=127.0.0.1:5696`. **Changed 14 Dec (lane 10 via the XO):** worker_b has no route to node_a (route table
  rtb-00000000 is local plus the internet gateway only). So Cosmian KMS 5.30.0 runs as a container ON each test host, on
  loopback, started by `scripts/kmip-test-server/start.sh` (lane 10's PR to main). Lane 6 runs that script on the hosts
  below after the PR merges.
- `KMIP_INTEROP_PKI=<a 0700 folder made at the start of the step>`. Its files are fetched from SSM under
  `/nottracked/sampleci-kmip-test-pki/` by `/nonexistent/review/credential-helper-disabled get ... --out <file>` at mode 0600. They are never put on a command line, never
  printed, and removed when the step ends (trap).
- On loopback, the server certificate's `localhost` name matches, with no forward.

Hosts: the cut's `crall` and every `crsched*` row ran on **worker_b** only over the 3 days to 14 Dec (state.db `host`). A
container on worker_b is new software on a build host, so it goes by the machine route (an XO minute and the observer's
YES), not install-first. **node_d-buildnode_a** joins only if the whole-suite rows move there (the Captain's choice between split
and loop, still open). worker_a runs no train rows. Several rows on one host share one server, so each test must use its
own key names; check that in lane 10's tests before install.

## Grading (RED, never a pass)

- A finished row with no `T:kmip-interop` step: RED `MISSING-STEP` (the A130 required-step rule, with this label added for
  these row kinds).
- A `T:kmip-interop` step whose output has any `OPT-IN:` line: RED `OPT-IN-NOT-RUN`.
- A step with `test result: ok. 0 passed`: RED `RAN-0-TESTS`.
- A preflight that prints `COULD-NOT-LOOK` or exits non-zero (the server is down): RED `COULD-NOT-LOOK`, never a skip.

## When

Install the day lane 10's server is up AND the PKI files are in SSM AND one probe from worker_b reaches the server. The
probe is a `cargo test` of the S19.1 file with the environment set, run as a one-off row tagged as evidence. Before that,
the step would only turn every cut and twice-daily run RED for a missing server.

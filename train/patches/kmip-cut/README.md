# kmip-cut: the S19 KMIP tests in the cut's whole-test set and the twice-daily rows (STAGED; waits for the server)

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

- `KMIP_INTEROP_ADDR=<lane 10's node_a host:port>`.
- `KMIP_INTEROP_PKI=<a 0700 folder made at the start of the step>`. Its files are fetched from SSM under `/nottracked/`
  (names from lane 10) by `/nonexistent/review/credential-helper-disabled get ... --out <file>` at mode 0600. They are never put on a command line, never
  printed, and removed when the step ends (trap).
- The server's certificate names `localhost`, so the step reaches node_a through an SSH local forward or a TLS
  server-name override. Lane 10 says which. Not verified: whether worker_b (AWS) can reach node_a's port at all. That is
  the first thing to check when the server is up.

## Grading (RED, never a pass)

- A finished row with no `T:kmip-interop` step: RED `MISSING-STEP` (the A130 required-step rule, with this label added for
  these row kinds).
- A `T:kmip-interop` step whose output has any `OPT-IN:` line: RED `OPT-IN-NOT-RUN`.
- A step with `test result: ok. 0 passed`: RED `RAN-0-TESTS`.

## When

Install the day lane 10's server is up AND the PKI files are in SSM AND one probe from worker_b reaches the server. The
probe is a `cargo test` of the S19.1 file with the environment set, run as a one-off row tagged as evidence. Before that,
the step would only turn every cut and twice-daily run RED for a missing server.

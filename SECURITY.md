# Data handling and operational boundaries

The [offline walkthrough](sandbox/WALKTHROUGH.md) uses fictional workers and changes. Keep examples and test inputs synthetic. The test runner's access checks can catch unintended operations but do not provide operating-system isolation.

The restored source in `train/`, `lanes/`, `live/` and the historical examples under `docs/` contains code originally written to operate infrastructure. Shell scripts can run commands, change branches, use Git credentials or an SSH agent, start services, contact external APIs and modify workspaces. Treat operational scripts and deployment instructions as source for review. Never source them in a shell that has access to production accounts, agents, repositories or secrets.

Private settings have been replaced or omitted. Host labels and historical change identifiers are examples. An empty setting does not guarantee that a program cannot use an ambient default. No private credential service, key store, worker inventory or real build target is supplied.

Keep captures, host inventories, credentials, runner state, environment files and operational records outside this repository. Security fixes target the current main branch. The live entry points identified in the [README](README.md) require an explicit opt-in. The opt-in covers only those commands. Historical scripts and imported library code may still use ambient credentials.

## Report a security issue

Use **Security → Report a vulnerability** on GitHub when it is available. Otherwise contact Rob Linton privately. If you need a private channel, ask for one without describing the issue in public.

Include the revision, affected component and a minimal example using synthetic data. Keep credentials, personal data, captures and private logs out of public issues. Revoke any exposed credential at its issuer.

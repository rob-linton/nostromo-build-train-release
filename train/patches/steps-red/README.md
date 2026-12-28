# STEPS-RED: a row's red steps are named above its closing line

**Why.** A row of steps closes with `DETACHED-END rc=0` on purpose, also when one of its steps is red: the signer judges each step by
itself, and a red step must not take the credit of the green ones. A person who reads the last line takes it for green.

**What.** One line for people, directly above the closing line: `STEPS-RED=1 of 1: clippy-workspace (code 101)`, or `STEPS-RED=0 of 14`.
It counts the steps that wrote their own end. A row without steps gets no line.

**What it does not do.** The closing line stays the last one, and its code stays the row's code. No script reads the new line. It holds
no `rc=`, so no reader that looks for red codes can take it for one. If the counting fails or takes over 20 seconds, the row
closes as before, without the line.

**Where.** `rr/detached-rr.py` (`steps_red`, and one place where the closing line is written). It acts on rows started after the
installation; rows that run already are not touched.

**Proof.** `proof.sh <old> <new>` runs the real closing part of both on seven made-up rows and compares.

Observer's yes to the line: 28 December 2026 (XO). The draft goes to the observer before it is installed; the optimiser reads.

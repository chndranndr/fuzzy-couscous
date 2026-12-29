# Empty Node project guide

## Task workflow

For a change to a command, run it from the caller's working directory and check the observable result. A passing JSON parser test does not establish that the referenced command works. If cleanup is touched, use a temporary copy and verify that a user-owned file remains untouched. Keep required checks in place; report exactly which path was exercised.

The [local map](../AGENTS.md) gives the command for this fixture. The [manifest](../.harness/manifest.json) records what is actually installed.

This directory defines the high-level concepts, business logic, and architecture of this project using markdown. It is managed by [lat.md](https://www.npmjs.com/package/lat.md) — a tool that anchors source code to these definitions. Install the `lat` command with `npm i -g lat.md` and run `lat --help`.

- [[plan]] — Temporary build plan: goal, background facts, design so far, and the ordered steps. Start here until it is deleted.
- [[project]] — Packaging, licence, development environment and how the package's own tests are run.
- [[adapter]] — The entry point: how a loop factory becomes test classes, the group registry, and the rules for expected failures and skips.
- [[versions]] — What differs between Python versions, where that data is kept, and which versions are verified.
- [[self-tests]] — What the package's own test suite verifies, as test specifications.

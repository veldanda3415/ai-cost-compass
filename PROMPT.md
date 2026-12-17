# The build prompt

Clone the repo, open it in Claude Code, and paste everything inside the box below as one message.

```bash
git clone https://github.com/veldanda3415/ai-cost-compass.git
cd ai-cost-compass
claude
```

---

```text
You are building ai-cost-compass in this repository. Implement everything in TASKS.md except the web page, working task by task until every task from T01 to T30 is done or honestly marked blocked.

Before you write any code:
1. Read CLAUDE.md, docs/ARCHITECTURE.md, docs/CONTRACT.md, docs/COST_MODEL.md and TASKS.md in full.
2. Create a branch named build/first-release and do all work there.

Then, for each task T01 to T30 in order:
1. Check its dependencies are done. If one is blocked, skip only what truly depends on it and continue with the rest.
2. Set the task's Status to "in progress" in the TASKS.md status table.
3. Implement exactly what the task's Goal, Files and Details say.
4. Run every command under its "Done when". Fix the code until they all pass. Never weaken, skip or delete a test to make a check pass.
5. Run `make check` so earlier tasks still pass.
6. Set the Status to "done" (or "blocked" with the reason in Notes), and commit with a message that starts with the task id, for example "T05: resolver".

Hard rules (also in CLAUDE.md):
- Never invent a price. Real rates stay null with a TODO until a human verifies them. Tests use tests/fixtures/test_snapshot.json, whose fake rates are labelled TEST ONLY.
- Do not build any UI: no web/ folder, no HTML, CSS or JavaScript pages. The /estimate, /compare, /options, /catalog and /healthz HTTP routes are backend and are in scope.
- Deploy nothing and spend nothing: no gcloud deploys, no Agent Engine deploys, no PyPI publishing, no making the repository public. Write the scripts with --dry-run and stop there.
- No network calls at run time. Only src/ai_cost_compass/pricing/catalog.py may use the network, and only from the build script.
- Before using the MCP Python SDK or google-adk, check the installed version's docs for the current class and function names. The MCP server must support protocol revision 2026-07-28 (stateless, no protocol sessions, no initialize handshake). Pin what you use.
- Money is Decimal. The ADK agent never does arithmetic.
- Keep core modules cloud-generic; Google Cloud specifics live under providers/gcp and rates/gcp.
- Do not do the human steps H1 to H7.

If something in the docs is ambiguous, choose the simplest option that keeps every listed check passing, write the choice in docs/BUILD_REPORT.md under "Decisions made during the build", and keep going. Stop and ask me only if a step would need money, credentials, or a change to what TASKS.md says is in scope.

When T30 is done, push the branch and open a pull request into main titled "First release build (T01 to T30)". The pull request body lists each task with done or blocked, the test count, what could not be checked in your environment, and the human steps H1 to H7 that remain. Then give me a short summary of the same.
```

---

## Running it in parts

If you prefer to run one phase at a time, use the same prompt and replace "from T01 to T30" with a range, for example "from T01 to T06". Each task's "Done when" checks are what you or a reviewer run to confirm it.

# ai-cost-compass

Know what an AI agent, and the data platform around it, will cost per month before you build it.

ai-cost-compass returns a **low, likely and high** monthly range, broken down into five blocks (AI models, knowledge and RAG, data and analytics, compute and runtime, networking and operations), with every line traced to a list price, its source page and the date it was checked. The first provider is **Google Cloud**; the design keeps room for other clouds.

> **Status: planning complete, build not started.** This repository currently holds the design, the contract and the task list. The code is built by working through `TASKS.md`.

## How it works

One stateless cost engine does all the math. Three ways in send it the same JSON request and get the same breakdown back:

1. **MCP server** (stdio on a laptop, stateless streamable HTTP on Cloud Run) for Claude Code, Claude Desktop, Gemini CLI and other MCP clients.
2. **ADK agent** on Agent Engine that turns plain English into the request, calls the MCP tools and explains the result. It never does arithmetic.
3. **Web page** with dropdowns. *Later phase, not part of this build.*

Prices are Google's list prices from a bundled, dated snapshot (curated rates plus the Cloud Billing Catalog). The uncertainty is in usage, so every quantity has a low, likely and high value and the engine prices the whole bill three times.

## Documents

| File | What it holds |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, what runs where, target repository layout |
| [`docs/CONTRACT.md`](docs/CONTRACT.md) | The request JSON, the options file, the result, MCP tools and HTTP routes |
| [`docs/COST_MODEL.md`](docs/COST_MODEL.md) | Rate records and the pricing rules for each block, free tiers, ranges, drivers, compare |
| [`TASKS.md`](TASKS.md) | 30 numbered build tasks plus 7 human steps, each with files, details and checks |
| [`PROMPT.md`](PROMPT.md) | The single prompt to paste into Claude Code |
| [`CLAUDE.md`](CLAUDE.md) | Rules every coding session follows |
| [`examples/support_chatbot.json`](examples/support_chatbot.json) | The example request |

## Building with Claude Code

```bash
git clone https://github.com/veldanda3415/ai-cost-compass.git
cd ai-cost-compass
claude
```

Paste the prompt from [`PROMPT.md`](PROMPT.md). Claude Code works through `TASKS.md` in order on a branch, runs each task's checks, updates the status table, and opens a pull request at the end. Assign or check any task by editing its row in the status table in `TASKS.md`.

## Disclaimer

Estimates use list prices as of the snapshot date. They do not include negotiated discounts, committed use discounts or credits. This is not an official Google tool.

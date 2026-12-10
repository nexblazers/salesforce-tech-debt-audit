<p align="center">
  <a href="https://nexblazers.com"><img src="assets/nexblazers-logo.png" alt="NexBlazers" width="120"></a>
</p>

<h1 align="center">Salesforce Tech Debt Audit</h1>
<p align="center"><b>Provided by <a href="https://nexblazers.com">NexBlazers</a></b> · Learn. Build. Grow.</p>
<p align="center">Version 2.2 · <a href="CHANGELOG.md">Changelog</a></p>

Find technical debt in any Salesforce org — unused fields, legacy Workflow Rules and Process Builders, old API versions, hardcoded IDs, unused reports, unused permission sets and permission set groups, queues and public groups with no users, dormant users and more — and get a **detailed PDF report**, using the AI coding assistant you already have.

- **No managed package.** Nothing is installed in your org.
- **Read-only.** The playbook forbids any command that changes the org.
- **Works with** Claude Code, Cursor, Codex, Agentforce Vibes (VS Code) or any AI agent that can run a terminal, with the Salesforce CLI or the Salesforce DX MCP server.
- **Repeatable.** Fixed queries, fixed rules, fixed scoring → an **Org Debt Index (0–100)** you can track over time.

> ⚠️ **AI-generated results.** Findings must be reviewed by a qualified Salesforce professional before any change. See [DISCLAIMER.md](DISCLAIMER.md). NexBlazers is not affiliated with or endorsed by Salesforce, Inc.

### 🆕 New in 2.2: access clutter

The audit now finds:

- **Unused permission sets.** A permission set only counts as used if an active user has it, either directly or through an assigned permission set group.
- **Unused permission set groups.** Groups that no active user has, and groups with no permission sets in them.
- **Queues with no active users.** Members are checked through nested groups and roles too. A queue that still owns records is marked **High**, with the record count.
- **Public groups with no active users.** A group used in a sharing rule is marked **Medium**, because that rule now shares with nobody.

These appear in section 9 of the PDF. See the [changelog](CHANGELOG.md) for details.

📄 **See a sample report:** [`examples/Sample-Tech-Debt-Report.pdf`](examples/Sample-Tech-Debt-Report.pdf) (made-up data)

---

## What it checks

| Area | Examples |
|---|---|
| **Fields** | Fields under 1% / 5% filled, fields with no dependencies, fields on no layout, missing descriptions, objects near the field limit, unassigned layouts |
| **Automation** | Active Workflow Rules and Process Builders (with **Flow Migration Readiness**: Easy / Medium / Hard), stacked automation on one object, multiple triggers per object, old Flow versions, inactive flows and validation rules |
| **Code** | Old API versions (Apex, LWC, Aura), low test coverage, hardcoded IDs / URLs / emails, SOQL or DML in loops, triggers without handlers, unused Apex classes and components |
| **Reports & UI** | Reports not run in a year, unused email templates, unused custom labels and static resources, stale dashboards |
| **Access clutter** 🆕 | Unused permission sets, unused permission set groups, queues with no active users (and the records they still own), public groups with no active users (and the sharing rules that use them) |
| **Security & users** | Empty profiles, dormant users (licence waste), scheduled jobs and dashboards owned by inactive users, records owned by inactive users |
| **Storage** | Data and file storage use, legacy Attachments to move to Files, largest objects |

## What you get

In a `debt-audit/` folder:

| File | Contents |
|---|---|
| `Salesforce-Tech-Debt-Report.pdf` | Cover with Org Debt Index · executive summary & charts · score method · objects with most debt · fix-first list · Workflow/Process Builder migration plan · field cleanup + before-you-delete impact sheet · code health · reports/UI · security, access & licences · storage · 30/60/90-day plan · coverage gaps · full appendix · disclaimer |
| `findings.csv` | Every finding with severity, object, detail, evidence, suggested action, effort, owner |
| `summary.json` | Totals, metrics and narrative |
| `errors.md` | Anything that failed or was only sampled |
| `raw/`, `metadata/` | All query results and retrieved metadata (evidence) |

---

## Setup (one time)

### 1. Install the prerequisites

| Tool | Install | Check |
|---|---|---|
| Salesforce CLI | https://developer.salesforce.com/tools/salesforcecli or `npm install -g @salesforce/cli` | `sf --version` |
| Python 3.9+ | https://www.python.org/downloads/ | `python3 --version` |
| Git | https://git-scm.com/downloads | `git --version` |
| An AI coding assistant | Claude Code, Cursor, Codex CLI, or VS Code + Agentforce Vibes | — |

### 2. Get this repo

```bash
git clone https://github.com/nexblazers/salesforce-tech-debt-audit.git
cd salesforce-tech-debt-audit
pip install -r requirements.txt        # add --break-system-packages if pip refuses
```

### 3. Connect your org (read-only user recommended)

```bash
# Production or Developer org
sf org login web --alias myorg

# Sandbox
sf org login web --alias myorg --instance-url https://test.salesforce.com

sf org list            # confirm the alias is there
```

Best practice: log in as a user with **View Setup and Configuration** and **View All Data**, and no edit permissions. For very large orgs, run against a Full or Partial Copy sandbox.

### 4. (Optional) Use the Salesforce DX MCP server

If your AI tool supports MCP and you prefer it to raw CLI commands, copy `.mcp.json.example` to `.mcp.json` (Claude Code / Cursor) and replace `myorg` with your alias. It starts the official server with only the `orgs`, `data` and `metadata` toolsets.

---

## Run an audit

Open this folder in your AI tool and send:

```
Follow salesforce-tech-debt-audit.md and audit the org with alias myorg.
```

Tool-specific notes:

| Tool | How |
|---|---|
| **Claude Code** | `cd salesforce-tech-debt-audit && claude`, then paste the prompt. `CLAUDE.md` points it to the playbook automatically. |
| **Cursor** | Open the folder, open Agent mode, paste the prompt. The rule in `.cursor/rules/` loads the playbook. |
| **Codex CLI / other agents** | Start the agent in this folder and paste the prompt. `AGENTS.md` points it to the playbook. |
| **Agentforce Vibes (VS Code)** | Open the folder in VS Code, open the Agentforce Vibes panel, paste the prompt. The DX MCP server is built in. |

Allow the agent to run `sf` and `python3` commands when asked. **Decline anything that deploys, deletes or updates** — the playbook never needs it.

When it finishes, open `debt-audit/Salesforce-Tech-Debt-Report.pdf`.

Typical run time: 15–45 minutes for a mid-size org; longer for orgs with thousands of fields or reports.

### Rebuild only the PDF

If you edit `findings.csv` or `summary.json` (for example to remove a false positive):

```bash
python3 scripts/build_report.py debt-audit
```

### Try the PDF builder on sample data

```bash
mkdir -p /tmp/demo && cp examples/sample-data/* /tmp/demo/
python3 scripts/build_report.py /tmp/demo
```

### Track progress over time

Before each new audit, rename the previous folder to `debt-audit-YYYY-MM-DD`. The next report adds a trend chart automatically.

---

## Customise

- **Thresholds and rules:** edit section 3 of `salesforce-tech-debt-audit.md` (e.g. change "under 1% filled" to "under 2%"). Keep them the same between runs so trends are comparable.
- **Scoring:** section 4 of the playbook and `POINTS` in `scripts/build_report.py`.
- **Report look:** colours and text in `scripts/build_report.py`. Please keep the "Provided by NexBlazers" credit, logo and the disclaimer page.

## Repository layout

```
salesforce-tech-debt-audit/
├── salesforce-tech-debt-audit.md   # the playbook the AI follows
├── scripts/build_report.py         # builds the PDF from findings.csv + summary.json
├── requirements.txt
├── CLAUDE.md / AGENTS.md           # point AI agents to the playbook
├── .cursor/rules/tech-debt-audit.mdc
├── .mcp.json.example               # Salesforce DX MCP server config
├── assets/nexblazers-logo.png      # logo used in the PDF report
├── examples/                       # sample PDF and sample input files
├── DISCLAIMER.md
├── LICENSE
└── CHANGELOG.md
```

`debt-audit*/` folders are git-ignored because they contain your org's data. **Never commit them to a public repo.**

## FAQ

**Is it safe to run on production?** The playbook is read-only and tells the AI to refuse any change. Still, use a read-only user, review each command your AI tool asks to run, and check your company's AI policy first.

**Does NexBlazers see my data?** No. Everything runs on your computer, between your org and the AI provider you choose.

**Can I delete everything the report flags?** No. Findings are candidates. Check dependencies, integrations and business owners, back up, and test in a sandbox first.

**Why is a queue or public group flagged when people use it?** The audit counts only active users who are members directly, through nested groups or through roles. It can't see territory and portal groups, folder sharing, manual sharing or Omni-Channel skills-based routing, where a queue can be empty on purpose. Treat every flag as something to check, not something to delete.

**Why do two runs give slightly different results?** The AI follows fixed queries and rules, but it may sample or interpret edge cases differently. Score maths and the PDF are produced by a script, so the same input files always give the same report.

## Contributing

Issues and pull requests are welcome — new checks, better queries, fixes for specific org types. Please include a sample (anonymised) of the data that triggered the change.

## Disclaimer & licence

Provided "as is" with no warranty. AI-generated output — review before acting. Read the full [DISCLAIMER.md](DISCLAIMER.md). Licensed under the [MIT License](LICENSE).

Salesforce, Apex, Flow, Lightning and AppExchange are trademarks of Salesforce, Inc. NexBlazers is not affiliated with, sponsored by or endorsed by Salesforce, Inc.

---

Made with ❤️ by **[NexBlazers](https://nexblazers.com)** — Salesforce and Agentforce training, mentorship and free community tools.

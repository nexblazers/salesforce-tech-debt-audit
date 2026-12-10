# Instructions for AI agents (Codex, Cursor, others)

This repository is the NexBlazers Salesforce Tech Debt Audit.

When the user asks to audit an org, follow `salesforce-tech-debt-audit.md` exactly. Key rules:
- Read-only: never deploy, delete, update data or run DML in the org.
- Save raw results under `debt-audit/raw/` before analysing.
- Build the PDF with `python3 scripts/build_report.py debt-audit` - do not edit the script unless it has a bug.
- Never commit `debt-audit/` folders.
- Version 2.2 adds access checks (unused permission sets and groups, queues and public groups with no users): see section 2.5 and rules S1, S6-S8.

# Changelog

## 2.2.0 - 2026-12-11
- New: unused permission set groups (S6), queues with no active users (S7, High if the queue still owns records) and public groups with no active users (S8, Medium if used in sharing rules).
- Queue and public group membership is resolved through nested groups, roles, roles and subordinates, and All Internal Users. Groups that can't be resolved (territories, portal groups) are listed as gaps, not flagged.
- Changed: S1 now treats a permission set as used if it is in an assigned permission set group, ignores the hidden sets behind groups, and skips sets created in the last 90 days.
- Metadata retrieve now includes sharing, assignment and escalation rules, to find where groups and queues are referenced.
- PDF section 9 is split into permission sets and groups, queues and public groups, and profiles/users/ownership.

## 2.1.0 - 2026-12-10
- NexBlazers logo on the cover ("This report is provided by" card), every page footer and an About section.
- First public release by NexBlazers.
- Detailed PDF report with "by NexBlazers" branding, AI-generated notice and full disclaimer page.
- Checks for fields, automation (with Flow Migration Readiness), code, reports & UI, security, storage.
- Org Debt Index (0-100) with trend tracking across audits.
- Works with Salesforce CLI or the Salesforce DX MCP server; no package installed in the org.

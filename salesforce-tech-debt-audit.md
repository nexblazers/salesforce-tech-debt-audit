# Salesforce Technical Debt Audit — AI Playbook

**by NexBlazers** · Version 2.2 · Read-only · No package install · Output: detailed PDF report

> ⚠️ AI-generated results. Read the [Disclaimer](#disclaimer) before use. Not affiliated with or endorsed by Salesforce, Inc.

This file tells an AI coding assistant (Claude Code, Cursor, Codex, Agentforce Vibes, or any agent that can run a shell or the Salesforce DX MCP server) how to audit a Salesforce org for technical debt and produce a **detailed PDF report**, using only the Salesforce CLI (`sf`) or the **Salesforce DX MCP server**. Nothing is installed in the org.

**How to use:** put this file in an empty folder, open the folder in your AI tool, and say:

> Follow `salesforce-tech-debt-audit.md` and audit the org with alias `<alias>`.

**What you get** (in `debt-audit/`):

| File | What it is |
|---|---|
| `Salesforce-Tech-Debt-Report.pdf` | The detailed report (cover with Org Debt Index, executive summary, charts, fix-first list, Flow migration readiness, field cleanup + before-you-delete impact sheet, code health, reports/UI clutter, security & access clutter (unused permission sets and permission set groups, queues and public groups with no users), storage, 30/60/90 plan, method, full appendix) |
| `findings.csv` | Every finding, one row each — filter in Excel/Sheets |
| `summary.json` | Totals, metrics and narrative used to build the PDF |
| `errors.md` | Anything that failed or was only partly scanned |
| `raw/`, `metadata/` | Evidence: every query result and retrieved metadata |

---

## 0. Rules for the AI (read first, follow strictly)

1. **Read-only.** Never run `deploy`, `delete`, `data update`, `data delete`, `data import`, anonymous Apex with DML, or anything else that changes the org. Do not run Apex tests in production without asking. If a step seems to need a change, stop and ask the human.
2. **Use the exact queries in this file.** If one fails, log it in `debt-audit/errors.md`, try the fallback given, and continue.
3. **Save every raw result to disk** under `debt-audit/raw/` (CSV/JSON) before analysing. Analyse with scripts that read those files — never from memory or a truncated tool output.
4. **Apply the rules (section 3) and score (section 4) exactly.** Do not change thresholds yourself; the human may edit them.
5. **Exclude managed-package components** (non-null `NamespacePrefix`) unless the human asks otherwise.
6. **Never say "safe to delete".** Say "deletion candidate — review required".
7. **Be complete.** Tooling API queries return at most 2,000 rows: if you hit that, split the query (by object, Id batches or `CreatedDate` ranges) and append. Record anything sampled or skipped in `summary.json → gaps`.
8. **Counts in the PDF must come from `findings.csv` and `summary.json`** via the script in section 6 — do not type numbers into the report by hand.
9. Prefer a **Full or Partial Copy sandbox** for fill-rate queries on very large orgs; ask the human which org if unclear.
10. Work in this order: Setup → Collect → Analyse → Score → Write `findings.csv` + `summary.json` → Build PDF → Verify.

---

## 1. Setup

### 1.1 Tools

```bash
sf --version          # Salesforce CLI v2+
python3 --version     # 3.9+
pip install --quiet -r requirements.txt     # or: pip install reportlab matplotlib  (add --break-system-packages if pip refuses)
sf org list
```

If the org is not authorised, ask the human to run:

```bash
sf org login web --alias <alias>                                              # production / dev
sf org login web --alias <alias> --instance-url https://test.salesforce.com   # sandbox
```

Recommended user: **View Setup and Configuration** + **View All Data**, ideally no write permissions.

### 1.2 Using the DX MCP server instead of the shell

```json
{
  "mcpServers": {
    "Salesforce DX": {
      "command": "npx",
      "args": ["-y", "@salesforce/mcp@latest", "--orgs", "<alias>", "--toolsets", "orgs,data,metadata"]
    }
  }
}
```

Use its query tool for SOQL (enable the Tooling API option for queries marked **[Tooling]**) and its retrieve tool for metadata. Never call a deploy tool. You still need a shell (or code-execution tool) for Python steps; if none exists, write the CSV/JSON files with your file tool and ask the human to run section 6.

### 1.3 Working folders and org info

```bash
mkdir -p debt-audit/raw debt-audit/metadata
sf org display --target-org <alias> --json > debt-audit/raw/org.json
sf org list limits --target-org <alias> --json > debt-audit/raw/limits.json
```

From `org.json` read `apiVersion` (**CURRENT_API**), org Id, instance URL. Get org name and edition:

```sql
SELECT Name, OrganizationType, IsSandbox, InstanceName FROM Organization
```
→ `raw/organization.csv`

### 1.4 Query helpers

```bash
# Data API
sf data query --target-org <alias> --result-format csv --query "<SOQL>" > debt-audit/raw/<name>.csv
# Tooling API  (queries marked [Tooling])
sf data query --target-org <alias> --use-tooling-api --result-format csv --query "<SOQL>" > debt-audit/raw/<name>.csv
# Large data-API result sets
sf data export bulk --target-org <alias> --query "<SOQL>" --output-file debt-audit/raw/<name>.csv --wait 10
```

### 1.5 Retrieve metadata once (used by many checks)

```bash
sf project generate --name audit-src --output-dir debt-audit/metadata
cd debt-audit/metadata/audit-src
sf project retrieve start --target-org <alias> --metadata \
  ApexClass ApexTrigger LightningComponentBundle AuraDefinitionBundle Flow Workflow \
  Layout FlexiPage CustomApplication ApexPage ApexComponent StaticResource CustomLabels \
  SharingRules AssignmentRules EscalationRules
cd -
```

If retrieve times out on big orgs, retrieve one type at a time. Call this folder **SRC** below.

---

## 2. Collect

### 2.1 Fields

**custom_fields.csv** [Tooling]
```sql
SELECT Id, DeveloperName, TableEnumOrId, CreatedDate, LastModifiedDate, LastModifiedById, Description
FROM CustomField WHERE NamespacePrefix = null
```

**custom_objects.csv** [Tooling] — to resolve `TableEnumOrId` Ids to names
```sql
SELECT Id, DeveloperName, NamespacePrefix FROM CustomObject
```

**field_types.csv** (data API, one query per object with custom fields, append)
```sql
SELECT QualifiedApiName, DataType, EntityDefinition.QualifiedApiName
FROM FieldDefinition
WHERE EntityDefinition.QualifiedApiName = '<Object>' AND QualifiedApiName LIKE '%__c'
```

**field_dependencies.csv** [Tooling]
```sql
SELECT MetadataComponentId, MetadataComponentName, MetadataComponentType,
       RefMetadataComponentId, RefMetadataComponentName, RefMetadataComponentType
FROM MetadataComponentDependency
WHERE RefMetadataComponentType = 'CustomField'
```
If 2,000 rows return, re-run with `AND RefMetadataComponentId IN (...)` in batches of ~200 field Ids and append.

**field_fill_rate.csv** (data API). For each object with custom fields:
```sql
SELECT COUNT() FROM <Object>
```
then for each filterable custom field (skip Long Text Area, Rich Text, Encrypted, Formula, Roll-Up Summary):
```sql
SELECT COUNT() FROM <Object> WHERE <Field__c> != null
```
Checkbox: `WHERE <Field__c> = true`. Columns: `object,field,data_type,total_records,filled_records,fill_pct`.
If an object has > 5 million records or a query times out, add `WHERE CreatedDate = LAST_N_DAYS:730` to both counts and record a gap "sampled (last 2 years)".

**field_on_layouts.csv** — for each custom field, count how many files in `SRC/**/layouts/*.layout-meta.xml` contain `<field>FieldName__c</field>` for that object's layouts.

**layouts.csv** [Tooling] and **layout_assignments.csv** [Tooling]
```sql
SELECT Id, Name, TableEnumOrId, NamespacePrefix FROM Layout
```
```sql
SELECT LayoutId, ProfileId, RecordTypeId FROM ProfileLayout
```

**field_source_hits.csv** — for each F1/F2 candidate (section 3), count case-insensitive matches of the field API name across SRC (Apex, triggers, LWC, Aura, flows, FlexiPages, layouts, pages). Columns: `object,field,hits,files`.

### 2.2 Automation

**flows.csv** (data API)
```sql
SELECT ApiName, Label, ProcessType, TriggerType, TriggerObjectOrEventLabel,
       IsActive, ActiveVersionId, LatestVersionId, LastModifiedDate, LastModifiedBy, NamespacePrefix
FROM FlowDefinitionView
```
`ProcessType = 'Workflow'` = **Process Builder**. (If `LastModifiedBy` errors, drop it.)

**flow_versions.csv** [Tooling]
```sql
SELECT Id, Definition.DeveloperName, VersionNumber, Status, ProcessType, LastModifiedDate
FROM Flow
```

**workflow_rules.csv** — parse `SRC/**/workflows/*.workflow-meta.xml`. One row per `<rules>`: `object, rule_name, active, field_updates, email_alerts, tasks, outbound_messages, time_triggers, cross_object_updates` (a field update whose `<targetObject>` differs from the rule's object, or which uses `reevaluateOnChange`, counts as cross-object/complex).

**process_builders.csv** — for each Process Builder in `flows.csv`, open its `.flow-meta.xml` in SRC and count: `recordUpdates`, `recordCreates`, `actionCalls` (split by `actionType`: `emailAlert`, `apex`, `flow`, `submit`, `quickAction`, other), `waits`/scheduled actions, decision nodes.

**validation_rules.csv** [Tooling]
```sql
SELECT Id, ValidationName, Active, EntityDefinition.QualifiedApiName, LastModifiedDate, NamespacePrefix
FROM ValidationRule
```

**triggers.csv** [Tooling]
```sql
SELECT Id, Name, TableEnumOrId, ApiVersion, Status, LastModifiedDate, LastModifiedById
FROM ApexTrigger WHERE NamespacePrefix = null
```

### 2.3 Code

**apex_classes.csv** [Tooling]
```sql
SELECT Id, Name, ApiVersion, Status, LengthWithoutComments, LastModifiedDate, LastModifiedById
FROM ApexClass WHERE NamespacePrefix = null
```

**apex_coverage.csv** [Tooling]
```sql
SELECT ApexClassOrTrigger.Name, NumLinesCovered, NumLinesUncovered FROM ApexCodeCoverageAggregate
```
**org_coverage.csv** [Tooling]
```sql
SELECT PercentCovered FROM ApexOrgWideCoverage
```
If empty: gap "No coverage data — tests not run recently". Do not run tests in production without asking.

**ui_component_versions.csv** — read `<apiVersion>` from every `SRC/**/lwc/*/*.js-meta.xml` and `SRC/**/aura/*/*.cmp-meta.xml` (and `.app-meta.xml`).

**code_scan.csv** — run over SRC with `grep -rEn` or ripgrep; columns `file,line,check,snippet`:

| Check | Pattern | Files |
|---|---|---|
| HARDCODED_ID | `['"](0[0-9A-Za-z]{2}[0-9A-Za-z]{12}([0-9A-Za-z]{3})?)['"]` | `*.cls *.trigger *.js *.flow-meta.xml` |
| HARDCODED_URL | `https?://[A-Za-z0-9.-]+\.(my\.)?(salesforce\|force\|lightning\.force)\.com` | all |
| HARDCODED_EMAIL | `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` | `*.cls *.trigger *.flow-meta.xml` |
| SEEALLDATA | `SeeAllData\s*=\s*true` | `*.cls` |
| EMPTY_CATCH | `catch\s*\([^)]*\)\s*\{\s*\}` | `*.cls *.trigger` |
| DEBUG_HEAVY | count `System\.debug` per file, flag > 20 | `*.cls` |

Check every HARDCODED_ID hit looks like a real record Id (not a test string) before reporting.

**Code review by reading** — read every trigger and the 30 largest Apex classes (by `LengthWithoutComments`) and record, with file and line:
- SOQL or DML inside `for`/`while` loops
- Logic in the trigger body instead of a handler class

**Unused components**
- Apex class: name not found in any other file in SRC (excluding its own file and its test), not a test class, and not `global`, `@RestResource`, `@InvocableMethod`, `@AuraEnabled`, `Schedulable`, `Database.Batchable`, `Queueable`, or a Visualforce controller/extension.
- LWC/Aura bundle: name not found in any FlexiPage, CustomApplication, other LWC/Aura, Flow (screen component), Visualforce page, or quick action in SRC. Treat as candidate only (it may be used in Experience Cloud or a utility bar).

### 2.4 Reports, templates, labels, static resources, dashboards

```sql
-- reports.csv (data API)
SELECT Id, Name, DeveloperName, FolderName, LastRunDate, LastModifiedDate, CreatedDate, OwnerId FROM Report
-- dashboards.csv (data API)
SELECT Id, Title, FolderName, LastModifiedDate, RunningUserId FROM Dashboard
-- email_templates.csv (data API)
SELECT Id, Name, DeveloperName, FolderName, IsActive, TimesUsed, LastUsedDate, CreatedDate FROM EmailTemplate
-- static_resources.csv (data API)
SELECT Id, Name, ContentType, BodyLength, LastModifiedDate FROM StaticResource WHERE NamespacePrefix = null
-- custom_labels.csv [Tooling]
SELECT Id, Name, Category, Language FROM ExternalString WHERE NamespacePrefix = null
```

Usage of labels and static resources — search SRC for:
- Labels: `Label.<Name>`, `$Label.<Name>`, `@salesforce/label/c.<Name>`, `{!$Label.<Name>}`
- Static resources: `$Resource.<Name>`, `@salesforce/resourceUrl/<Name>`, `PageReference.forResource('<Name>'`, `/resource/<Name>`

### 2.5 Security, users and ownership

```sql
-- profiles.csv
SELECT Id, Name, UserLicense.Name FROM Profile
-- profile_users.csv
SELECT ProfileId, COUNT(Id) cnt FROM User WHERE IsActive = true GROUP BY ProfileId
-- dormant_users.csv
SELECT Id, Username, Profile.Name, LastLoginDate, CreatedDate FROM User
WHERE IsActive = true AND UserType = 'Standard' AND (LastLoginDate < LAST_N_DAYS:90 OR LastLoginDate = null)
-- inactive_users.csv
SELECT Id, Username, Name FROM User WHERE IsActive = false
-- scheduled_jobs.csv
SELECT Id, CronJobDetail.Name, CronJobDetail.JobType, State, NextFireTime, OwnerId FROM CronTrigger
```

#### 2.5.1 Permission sets and permission set groups

```sql
-- permission_sets.csv  (custom sets only; Type 'Group' rows are the hidden sets behind permission set groups)
SELECT Id, Name, Label, Type, HasActivationRequired, NamespacePrefix, CreatedDate, LastModifiedDate, LastModifiedById
FROM PermissionSet WHERE IsOwnedByProfile = false AND IsCustom = true AND Type IN ('Regular', 'Session')
-- ps_assignments.csv  (direct assignments to active users)
SELECT PermissionSetId, COUNT(Id) cnt FROM PermissionSetAssignment
WHERE Assignee.IsActive = true AND PermissionSetGroupId = null GROUP BY PermissionSetId
-- ps_assignments_all.csv  (direct assignments to any user, to spot sets held only by inactive users)
SELECT PermissionSetId, COUNT(Id) cnt FROM PermissionSetAssignment
WHERE PermissionSetGroupId = null GROUP BY PermissionSetId
-- permission_set_groups.csv
SELECT Id, DeveloperName, MasterLabel, Status, NamespacePrefix, CreatedDate, LastModifiedDate, LastModifiedById
FROM PermissionSetGroup
-- psg_assignments.csv  (assignments of the group to active users)
SELECT PermissionSetGroupId, COUNT(Id) cnt FROM PermissionSetAssignment
WHERE Assignee.IsActive = true AND PermissionSetGroupId != null GROUP BY PermissionSetGroupId
-- psg_components.csv  (which permission sets, including muting sets, are in each group)
SELECT PermissionSetGroupId, PermissionSetId FROM PermissionSetGroupComponent
```
If `Type` or `IsCustom` is rejected (older API), drop both and use `WHERE IsOwnedByProfile = false AND PermissionSetGroupId = null AND NamespacePrefix = null` instead; log it in `errors.md`.

Build **ps_usage.csv** with a script, one row per custom permission set: `id,name,type,created,direct_active,direct_all,groups_total,groups_with_active_assignments,source_hits`.
- `groups_with_active_assignments` = groups in psg_components that contain this set and have `cnt > 0` in psg_assignments.
- A set counts as **used** if `direct_active > 0` OR `groups_with_active_assignments > 0`.

Build **psg_usage.csv**, one row per group: `id,developer_name,status,created,active_assignments,component_count,source_hits`.

#### 2.5.2 Queues and public groups

```sql
-- groups.csv  (Type 'Queue' = queue, Type 'Regular' = public group)
SELECT Id, Name, DeveloperName, Type, QueueRoutingConfigId, CreatedDate, LastModifiedDate, LastModifiedById
FROM Group WHERE Type IN ('Queue', 'Regular')
-- all_groups.csv  (every group, needed to resolve nested members such as roles)
SELECT Id, DeveloperName, Type, RelatedId FROM Group
-- group_members.csv
SELECT GroupId, UserOrGroupId FROM GroupMember
-- active_users.csv
SELECT Id, UserRoleId, UserType FROM User WHERE IsActive = true
-- roles.csv
SELECT Id, Name, ParentRoleId FROM UserRole
-- queue_objects.csv
SELECT QueueId, SobjectType FROM QueueSobject
```
If `QueueRoutingConfigId` is rejected, drop it. For more than 50,000 `GroupMember` rows use `sf data export bulk`.

Build **group_membership.csv** with a script, one row per queue and public group: `id,developer_name,type,created,direct_members,direct_active_users,effective_active_users,unresolved,routing_config,source_hits`.

**Effective active users** of a group = the union of:
- Members whose Id starts with `005` and who are in active_users.
- Members whose Id starts with `00G` (another group), resolved recursively by that group's `Type` in all_groups (keep a visited set to stop loops):
  - `Regular` or `Queue` → that group's own members, resolved the same way.
  - `Role` → active users whose `UserRoleId` = the group's `RelatedId`.
  - `RoleAndSubordinates` → active users in that role or any role below it (walk `ParentRoleId` in roles.csv).
  - `RoleAndSubordinatesInternal` → as above, only `UserType = 'Standard'`.
  - `Organization` (All Internal Users) → all active users with `UserType = 'Standard'`.
  - `Manager`, `ManagerAndSubordinatesInternal` → the `RelatedId` user if active.
  - Any other type (territories, portal and partner groups) → set `unresolved = true`. Do **not** flag an unresolved group; list it in `summary.json → gaps`.

**queue_owned_records.csv** — for every queue with `effective_active_users = 0`, and every `SobjectType` it supports in queue_objects:
```sql
SELECT OwnerId, COUNT(Id) cnt FROM <SobjectType> WHERE OwnerId IN ('<queueId>', ...) GROUP BY OwnerId
```

#### 2.5.3 References in metadata

**access_source_hits.csv** — for every unused permission set, permission set group, queue and public group found above, count case-insensitive matches of its API name (`Name` / `DeveloperName`) across SRC (Apex, flows, sharing rules, assignment and escalation rules, workflows, LWC, Aura). Columns: `component_type,name,hits,files`. Fill `source_hits` in the three usage files from it.

Not visible to this audit: report/dashboard/list-view folder sharing, manual record sharing, Omni-Channel skills-based routing, external tools that assign permission sets, and Experience Cloud settings. Say so in the finding's suggested action.

#### 2.5.4 Ownership by inactive users

**inactive_owned_records.csv** — for each of Account, Contact, Opportunity, Lead, Case (and any custom object with > 10,000 records):
```sql
SELECT OwnerId, COUNT(Id) cnt FROM <Object>
WHERE OwnerId IN (SELECT Id FROM User WHERE IsActive = false) GROUP BY OwnerId
```

Also join: dashboards whose `RunningUserId` is inactive; scheduled jobs whose `OwnerId` is inactive; reports owned by inactive users (informational).

### 2.6 Storage

- From `raw/limits.json`: `DataStorageMB` and `FileStorageMB` (`Max`, `Remaining`; used = Max − Remaining).
- **attachments.csv**: `SELECT COUNT() FROM Attachment` and, if allowed, `SELECT SUM(BodyLength) total FROM Attachment` (if SUM fails, record count only).
- **record_counts.json**: `sf api request rest "/services/data/v<CURRENT_API>/limits/recordCount" --target-org <alias>`. Fallback: `SELECT COUNT()` on the 20 largest-looking objects. Keep the top 10 by records.

### 2.7 Previous audits (trend)

If folders named `debt-audit-YYYY-MM-DD` exist next to `debt-audit`, read each one's `summary.json` and the index printed in it (`computed.index`) to build `history` (oldest first).

---

## 3. Analyse — fixed rules

One finding per matching component. Severity **H** = High, **M** = Medium, **L** = Low. Use the exact **Category** names shown — the PDF script groups by them.

### Fields — Category `Fields`
| Rule | Condition | Sev |
|---|---|---|
| F1 | Custom field `fill_pct < 1%` AND 0 rows in field_dependencies AND created > 180 days ago | H |
| F2 | Custom field `fill_pct < 5%` (not F1), created > 180 days ago | M |
| F3 | Custom field on no layout AND 0 dependencies (not already F1) | M |
| F4 | Custom field with empty Description | L |
| F5 | Object with > 400 custom fields, or > 80% of its edition's custom-field limit if known | H |
| F6 | Page layout with no profile / record-type assignment | L |

### Automation — Category `Automation`
| Rule | Condition | Sev |
|---|---|---|
| A1 | Active Workflow Rule (Salesforce has ended support — migrate to Flow) | H |
| A2 | Active Process Builder | H |
| A3 | Inactive Workflow Rule or Process Builder still present | L |
| A4 | Flow with > 10 non-active (Obsolete/Draft) versions | L |
| A5 | Inactive Flow last modified > 365 days ago | M |
| A6 | Object with ≥ 2 kinds of active automation among: Apex trigger, record-triggered Flow, Process Builder, Workflow Rule | H |
| A7 | Object with > 1 active Apex trigger | H |
| A8 | Inactive validation rule older than 365 days | L |

**Flow Migration Readiness** (for every A1/A2 item, put in `summary.json → migration`):
- **Easy** — only field updates on the same record, no time triggers, no Apex/flow calls.
- **Medium** — email alerts, tasks, record creates, cross-object updates, or more than 3 criteria/decision nodes.
- **Hard** — outbound messages, time-based/scheduled actions, invokes Apex or another flow/process, or more than 6 decision nodes.
Add a one-line note on what it does and the suggested target (before-save flow, after-save flow, scheduled path). Mention Salesforce's built-in *Migrate to Flow* tool in Setup for Easy and Medium items.

### Code — Category `Code`
| Rule | Condition | Sev |
|---|---|---|
| C1 | Apex class/trigger, LWC or Aura with `ApiVersion < CURRENT_API − 15` (~5+ years old) | H |
| C2 | `ApiVersion` from `CURRENT_API − 15` to `CURRENT_API − 9` (~3–5 years) | M |
| C3 | Non-test class/trigger with coverage < 75% | M |
| C4 | Org-wide coverage < 80% (one finding) | H |
| C5 | Hardcoded record Id or instance URL | H |
| C6 | SOQL or DML inside a loop | H |
| C7 | Trigger with logic and no handler class | M |
| C8 | `SeeAllData=true`, empty catch, heavy debug, hardcoded email | L |
| C9 | Apex class with no references (see 2.3) | M |
| C10 | LWC/Aura bundle with no references (see 2.3) | L |

### Reports & UI — Category `Reports & UI`
| Rule | Condition | Sev |
|---|---|---|
| R1 | Report not run in 365+ days (or never) and created 365+ days ago | L |
| R2 | Email template unused 365+ days (or never) and created 365+ days ago | L |
| R3 | Custom label not referenced anywhere in SRC | L |
| R4 | Static resource not referenced anywhere in SRC | L |
| R5 | Dashboard not modified in 2+ years | L |

### Security — Category `Security`
| Rule | Condition | Sev |
|---|---|---|
| S1 | Custom permission set (Regular or Session) not used — 0 active direct assignments AND not in any permission set group with active assignments — created > 90 days ago | M |
| S2 | Custom profile with 0 active users | M |
| S3 | Active standard users not logged in for 90+ days — one finding with the count, list users in detail | M |
| S4 | Scheduled job owned by, or dashboard running as, an inactive user | H |
| S5 | Records owned by inactive users — one finding per object with the count | M |
| S6 | Permission set group with 0 active assignments, created > 90 days ago | M |
| S7 | Queue with 0 effective active users (directly, via nested groups or roles), membership fully resolved, created > 90 days ago. **H** if the queue still owns records | M / H |
| S8 | Public group with 0 effective active users, membership fully resolved, created > 90 days ago. **M** if it is referenced in sharing rules (the rule then shares with nobody) | L / M |

Access findings — what goes in `detail` and `suggested_action`:
- `component_type`: `PermissionSet`, `PermissionSetGroup`, `Queue` or `PublicGroup`. `object` is blank, except for S7 when the queue owns records of one object.
- **S1** detail, e.g. `0 active assignments; 3 assignments to inactive users; in 1 group (unassigned); 0 source hits`. Session-based sets (`HasActivationRequired = true`) say so.
- **S6** detail, e.g. `0 active assignments; 4 permission sets; status Updated`. Say `empty group` if it has no components.
- **S7** detail, e.g. `0 active users (2 members, both inactive); owns 1,240 Case records; Omni-Channel routing set`. If `routing_config` is set, add to the action: "may use skills-based routing, where queues can be empty — confirm with the service team".
- **S8** detail, e.g. `0 active users (0 members); referenced in 2 sharing rules`.
- Suggested action always starts with "Deletion candidate — review required", then the next step: reassign the queue's records first (S7), remove or retarget the sharing rule first (S8), check folder sharing and external tools (all four).

### Storage — Category `Storage`
| Rule | Condition | Sev |
|---|---|---|
| ST1 | Legacy Attachments exist (one finding with count and size) — migrate to Files | M |
| ST2 | Data storage > 80% used | H |
| ST3 | File storage > 80% used | M |

**Owner column:** for each finding, put the name of the user who last modified the component (`LastModifiedById` → user name) when available, otherwise blank.

**Effort:** S = under 1 hour, M = 1 hour – 2 days, L = more than 2 days. Use your judgement, but be consistent.

---

## 4. Score — fixed formula (computed by the PDF script; do not compute by hand)

- Points: **H = 5, M = 2, L = 0.5**
- Category and object scores = sum of points.
- **Org Debt Index (0–100, higher = worse)** = `min(100, round(total_points / (custom_fields + apex_classes + flows) × 100))`
- Bands: 0–15 **Healthy** · 16–35 **Moderate** · 36–60 **High** · 61–100 **Critical**

---

## 5. Write the two input files

### 5.1 `debt-audit/findings.csv`

Header exactly:
```
finding_id,rule_id,severity,category,object,component_type,component_name,detail,evidence_file,suggested_action,effort,owner
```
- `finding_id`: `FD-0001`, `FD-0002`, …
- `severity`: `H`, `M` or `L`
- `category`: one of `Fields`, `Automation`, `Code`, `Reports & UI`, `Security`, `Storage`
- `object`: API name of the related object, or blank
- `detail`: short, factual, with the number that triggered the rule (e.g. `0.3% filled, 0 dependencies, created 2019-04-02`)
- `evidence_file`: relative path in `debt-audit/` that proves it

Generate this file with a script from the raw files, not by hand.

### 5.2 `debt-audit/summary.json`

```json
{
  "org": {"name": "", "id": "", "alias": "", "edition": "", "api_version": "66.0", "audit_date": "YYYY-MM-DD"},
  "totals": {"custom_objects": 0, "custom_fields": 0, "apex_classes": 0, "apex_triggers": 0,
             "flows": 0, "workflow_rules": 0, "process_builders": 0, "reports": 0, "active_users": 0,
             "permission_sets": 0, "permission_set_groups": 0, "queues": 0, "public_groups": 0},
  "coverage": {"org_pct": 0},
  "api_versions": {"45.0": 12, "62.0": 40},
  "storage": {"data_used_mb": 0, "data_max_mb": 0, "file_used_mb": 0, "file_max_mb": 0,
              "attachments_count": 0, "attachments_mb": 0,
              "top_objects": [{"object": "Task", "records": 0}]},
  "migration": [{"type": "Workflow Rule", "name": "", "object": "", "actions": "2 field updates",
                 "readiness": "Easy", "notes": "Before-save flow"}],
  "field_impact": [{"object": "", "field": "", "fill_pct": 0.2, "dependencies": ["Layout: Account Layout"],
                    "source_hits": 0, "verdict": "Strong candidate"}],
  "gaps": ["Task fill rate sampled to last 2 years"],
  "history": [{"date": "YYYY-MM-DD", "index": 41}],
  "narrative": {
    "executive_summary": "2–4 short paragraphs separated by a blank line (\\n\\n)",
    "key_risks": ["…"],
    "plan_30": ["…"], "plan_60": ["…"], "plan_90": ["…"]
  }
}
```

Notes:
- `api_versions` = count of Apex classes + triggers + LWC + Aura per API version.
- `field_impact` = every F1 finding plus the 30 F2 fields with the lowest fill rate. `dependencies` lists `Type: Name` from field_dependencies and layouts; `source_hits` from field_source_hits.csv. Verdict: `Strong candidate` if 0 dependencies and 0 hits, otherwise `Review: <reason>`.
- `permission_sets` counts custom Regular and Session sets only; `public_groups` counts `Type = 'Regular'` groups.
- `history` only if earlier audits exist.
- **Narrative** — write it last, from the data only:
  - *Executive summary*: index and rating, where the debt sits (top categories and objects), the most important risks, what fixing the top items will achieve. Plain English for a manager. No numbers that aren't in findings.csv or summary.json.
  - *Key risks*: 3–6 bullets.
  - *Plan*: 30 days = quick wins (Easy migrations, dormant users, unused permission sets and permission set groups, empty queues and public groups after review, inactive-owner jobs); 60 days = Medium migrations, trigger consolidation, coverage; 90 days = Hard migrations, field deletions after review, re-audit.

---

## 6. Build the PDF

1. If you cloned the NexBlazers repo, the script is already at `scripts/build_report.py`. Otherwise save the script below **exactly as written** to `scripts/build_report.py`. The NexBlazers logo is read from `assets/nexblazers-logo.png` (included in the repo); if it is missing, the report is still built with text branding only.
2. Run:
   ```bash
   python3 scripts/build_report.py debt-audit
   ```
3. It prints `PDF written: debt-audit/Salesforce-Tech-Debt-Report.pdf (index N, findings M)`.
4. Add the computed index to `summary.json` as `"computed": {"index": N}` (used for future trends).

If the script fails, fix the **input files** (missing keys, wrong category names, bad CSV quoting) rather than the script. Only change the script if the error is in the script itself, and note it in `errors.md`.

```python
#!/usr/bin/env python3
"""Build the Salesforce Technical Debt Audit PDF.

Usage:  python3 build_report.py debt-audit
Reads:  <dir>/findings.csv, <dir>/summary.json
Writes: <dir>/Salesforce-Tech-Debt-Report.pdf
Needs:  pip install reportlab matplotlib
"""
import csv, json, os, sys, datetime
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
                                Table, TableStyle, Image, PageBreak, KeepTogether)

POINTS = {"H": 5, "M": 2, "L": 0.5}
SEV_NAME = {"H": "High", "M": "Medium", "L": "Low"}
SEV_COLOR = {"H": "#C0392B", "M": "#E67E22", "L": "#7F8C8D"}
CATEGORIES = ["Fields", "Automation", "Code", "Reports & UI", "Security", "Storage"]
BRAND = "NexBlazers"
BRAND_URL = "nexblazers.com"
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "nexblazers-logo.png")
HAS_LOGO = os.path.exists(LOGO)
NAVY = colors.HexColor("#1B2A41")
ACCENT = colors.HexColor("#0B6CB5")
LIGHT = colors.HexColor("#EEF3F8")

DISCLAIMER = [
    ("AI-generated content",
     "This report was produced by an AI assistant following the NexBlazers playbook, using data read from the Salesforce "
     "org named on the cover. AI systems can misread data, miss components or draw wrong conclusions. Every finding, "
     "score, summary and recommendation must be checked by a qualified Salesforce professional before any action is taken."),
    ("Information only, not professional advice",
     "This report is provided for general information. It is not consulting, legal, security, compliance or financial "
     "advice, and does not replace a review by a certified Salesforce professional who knows your business."),
    ("No warranty",
     "The playbook, scripts and this report are provided \"as is\" and \"as available\", without warranties of any kind, "
     "express or implied, including accuracy, completeness, fitness for a particular purpose and non-infringement."),
    ("Limitation of liability",
     "To the maximum extent permitted by applicable law, NexBlazers, its authors and contributors are not liable for any "
     "direct, indirect, incidental or consequential loss or damage, including data loss, downtime, failed deployments, "
     "business interruption or lost revenue, arising from use of or reliance on this report, the playbook or the scripts."),
    ("Your responsibility for changes",
     "The audit is read-only, but any change you make based on this report is your decision and your responsibility. "
     "Items marked as deletion candidates are not confirmed as unused: integrations, reports, formulas, dynamic code and "
     "external systems may depend on them. Permission sets, permission set groups, queues and public groups may also be "
     "used through folder sharing, manual sharing, Omni-Channel routing or tools outside Salesforce that the audit cannot "
     "see. Back up metadata and data, test in a sandbox and follow your change-management process before changing production."),
    ("Data privacy and confidentiality",
     "Running the audit sends org metadata, code and record counts to the AI provider chosen by the person running it. "
     "That person and their organisation are responsible for having authority to access the org and for complying with "
     "their company policies, contracts and data-protection laws that apply to them (for example India's Digital Personal "
     "Data Protection Act 2023 or the EU GDPR). NexBlazers does not receive, store or process any of this data. This report "
     "may contain confidential information about your systems; share it only with authorised people."),
    ("Trademarks and affiliation",
     "Salesforce, Apex, Flow, Lightning, AppExchange and related marks are trademarks of Salesforce, Inc. NexBlazers is "
     "independent and is not affiliated with, sponsored by or endorsed by Salesforce, Inc. Other names may be trademarks "
     "of their respective owners."),
    ("Licence",
     "The playbook and scripts are open source under the licence in the NexBlazers repository. This disclaimer forms "
     "part of the terms of use."),
]


def rating(idx):
    if idx <= 15: return "Healthy", "#27AE60"
    if idx <= 35: return "Moderate", "#F1C40F"
    if idx <= 60: return "High", "#E67E22"
    return "Critical", "#C0392B"


def load(d):
    with open(os.path.join(d, "findings.csv"), newline="", encoding="utf-8") as f:
        findings = list(csv.DictReader(f))
    with open(os.path.join(d, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    return findings, summary


def compute(findings, s):
    t = s.get("totals", {})
    total_pts = sum(POINTS.get(r["severity"], 0) for r in findings)
    denom = max(1, t.get("custom_fields", 0) + t.get("apex_classes", 0) + t.get("flows", 0))
    idx = min(100, round(total_pts / denom * 100))
    by_sev = Counter(r["severity"] for r in findings)
    by_cat = defaultdict(float)
    by_obj = defaultdict(lambda: [0.0, Counter()])
    by_rule = Counter(r["rule_id"] for r in findings)
    for r in findings:
        p = POINTS.get(r["severity"], 0)
        by_cat[r["category"]] += p
        if r.get("object"):
            by_obj[r["object"]][0] += p
            by_obj[r["object"]][1][r["severity"]] += 1
    return dict(points=total_pts, denom=denom, index=idx, by_sev=by_sev, by_cat=by_cat,
                by_obj=by_obj, by_rule=by_rule)


# ---------- charts ----------
def chart_severity(by_sev, path):
    labels = [SEV_NAME[k] for k in "HML" if by_sev.get(k)]
    vals = [by_sev[k] for k in "HML" if by_sev.get(k)]
    cols = [SEV_COLOR[k] for k in "HML" if by_sev.get(k)]
    fig, ax = plt.subplots(figsize=(3.2, 3.2), dpi=150)
    if vals:
        ax.pie(vals, labels=[f"{l}\n{v}" for l, v in zip(labels, vals)], colors=cols,
               startangle=90, wedgeprops=dict(width=0.38, edgecolor="white"),
               textprops=dict(fontsize=9))
    ax.set_title("Findings by severity", fontsize=10)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def chart_categories(by_cat, path):
    cats = [c for c in CATEGORIES if by_cat.get(c)] + [c for c in by_cat if c not in CATEGORIES]
    vals = [by_cat[c] for c in cats]
    fig, ax = plt.subplots(figsize=(4.2, 3.2), dpi=150)
    ax.barh(cats[::-1], vals[::-1], color="#0B6CB5")
    for i, v in enumerate(vals[::-1]):
        ax.text(v, i, f" {v:g}", va="center", fontsize=8)
    ax.set_title("Debt points by category", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def chart_api(api_versions, current, path):
    if not api_versions:
        return False
    items = sorted(((float(k), v) for k, v in api_versions.items()))
    xs = [f"{k:g}" for k, _ in items]
    cols = []
    for k, _ in items:
        if current and k < current - 15: cols.append(SEV_COLOR["H"])
        elif current and k < current - 9: cols.append(SEV_COLOR["M"])
        else: cols.append("#27AE60")
    fig, ax = plt.subplots(figsize=(7, 2.6), dpi=150)
    ax.bar(xs, [v for _, v in items], color=cols)
    ax.set_title("Code components by API version (red = 5+ yrs old, orange = 3-5 yrs)", fontsize=9)
    ax.tick_params(labelsize=7); plt.setp(ax.get_xticklabels(), rotation=60)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return True


def chart_trend(history, path):
    if not history or len(history) < 2:
        return False
    fig, ax = plt.subplots(figsize=(7, 2.2), dpi=150)
    ax.plot([h["date"] for h in history], [h["index"] for h in history], marker="o", color="#0B6CB5")
    ax.set_ylim(0, 100); ax.set_title("Org Debt Index over time", fontsize=9)
    ax.tick_params(labelsize=7); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return True


# ---------- pdf helpers ----------
styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=17, textColor=NAVY, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13, textColor=ACCENT, spaceBefore=10, spaceAfter=6)
BODY = ParagraphStyle("B", parent=styles["BodyText"], fontSize=9.5, leading=13.5)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=7.8, leading=10)
CELL = ParagraphStyle("C", parent=BODY, fontSize=7.8, leading=9.8)
CELLB = ParagraphStyle("CB", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)


def esc(x):
    return (str(x) if x is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def table(rows, widths, sev_col=None):
    data = [[Paragraph(esc(c), CELLB) for c in rows[0]]]
    for r in rows[1:]:
        data.append([Paragraph(esc(c), CELL) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
          ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3DD")),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if sev_col is not None:
        for i, r in enumerate(rows[1:], start=1):
            k = {"High": "H", "Medium": "M", "Low": "L"}.get(r[sev_col], r[sev_col])
            if k in SEV_COLOR:
                st.append(("TEXTCOLOR", (sev_col, i), (sev_col, i), colors.HexColor(SEV_COLOR[k])))
    t.setStyle(TableStyle(st))
    return t


def bullets(items):
    return [Paragraph(f"&bull;&nbsp;{esc(i)}", BODY) for i in items]


def none_para(msg="None found."):
    return Paragraph(f"<i>{msg}</i>", BODY)


def build(d):
    findings, s = load(d)
    m = compute(findings, s)
    org = s.get("org", {})
    t = s.get("totals", {})
    nar = s.get("narrative", {})
    cur_api = float(org.get("api_version", 0) or 0)
    rate, rate_col = rating(m["index"])
    tmp = os.path.join(d, "_charts"); os.makedirs(tmp, exist_ok=True)
    W = A4[0] - 36 * mm

    out = os.path.join(d, "Salesforce-Tech-Debt-Report.pdf")
    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=18 * mm, bottomMargin=19 * mm,
                          title="Salesforce Technical Debt Report", author=f"{BRAND} Salesforce Tech Debt Audit (AI-generated)")

    def deco(c, _doc):
        c.saveState()
        c.setFont("Helvetica", 7.5); c.setFillColor(colors.grey)
        x = 18 * mm
        if HAS_LOGO:
            c.drawImage(LOGO, x, 6.2 * mm, 6 * mm, 6 * mm, mask="auto"); x += 7.5 * mm
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x, 9.8 * mm, f"Provided by {BRAND}")
        c.setFillColor(colors.grey); c.setFont("Helvetica", 7)
        c.drawString(x, 6.6 * mm, f"{BRAND_URL}  |  {org.get('name', '')}  |  {org.get('audit_date', '')}")
        c.setStrokeColor(colors.HexColor("#D5DDE6")); c.setLineWidth(0.4); c.line(18 * mm, 13.5 * mm, A4[0] - 18 * mm, 13.5 * mm)
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 7.5); c.drawRightString(A4[0] - 18 * mm, 9.8 * mm, f"Page {c.getPageNumber()}")
        c.setFillColor(colors.grey); c.setFont("Helvetica-Oblique", 7)
        c.drawRightString(A4[0] - 18 * mm, 6.6 * mm, "AI-generated report. Verify before acting.")
        c.restoreState()

    def cover(c, _doc):
        c.saveState()
        c.setFillColor(NAVY); c.rect(0, A4[1] - 95 * mm, A4[0], 95 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 26)
        c.drawString(20 * mm, A4[1] - 45 * mm, "Salesforce Technical Debt Report")
        c.setFillColor(colors.HexColor("#7FC4FF")); c.setFont("Helvetica-Bold", 9)
        c.drawString(20 * mm, A4[1] - 32 * mm, "SALESFORCE ORG HEALTH ASSESSMENT")
        if HAS_LOGO:
            c.drawImage(LOGO, A4[0] - 42 * mm, A4[1] - 30 * mm, 22 * mm, 22 * mm, mask="auto")
        c.setFillColor(colors.white); c.setFont("Helvetica", 12)
        c.drawString(20 * mm, A4[1] - 57 * mm, f"{org.get('name', '')}  ({org.get('id', '')})")
        c.drawString(20 * mm, A4[1] - 65 * mm, f"Audit date: {org.get('audit_date', '')}   |   API v{org.get('api_version', '')}   |   {org.get('edition', '')}")
        # index badge
        cx, cy = A4[0] / 2, A4[1] - 150 * mm
        c.setFillColor(colors.HexColor(rate_col)); c.circle(cx, cy, 32 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.circle(cx, cy, 25 * mm, fill=1, stroke=0)
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 40); c.drawCentredString(cx, cy - 5 * mm, str(m["index"]))
        c.setFont("Helvetica", 10); c.drawCentredString(cx, cy - 13 * mm, "Org Debt Index / 100")
        c.setFont("Helvetica-Bold", 16); c.setFillColor(colors.HexColor(rate_col))
        c.drawCentredString(cx, cy - 42 * mm, f"Rating: {rate}")
        c.setFillColor(NAVY); c.setFont("Helvetica", 11)
        c.drawCentredString(cx, cy - 52 * mm, f"{len(findings)} findings  -  {m['by_sev'].get('H', 0)} High  -  {m['by_sev'].get('M', 0)} Medium  -  {m['by_sev'].get('L', 0)} Low")
        # provided-by card
        bx, by, bw, bh = 20 * mm, 30 * mm, A4[0] - 40 * mm, 30 * mm
        c.setFillColor(LIGHT); c.roundRect(bx, by, bw, bh, 3 * mm, fill=1, stroke=0)
        tx = bx + 6 * mm
        if HAS_LOGO:
            c.drawImage(LOGO, bx + 5 * mm, by + 4 * mm, 22 * mm, 22 * mm, mask="auto"); tx = bx + 32 * mm
        c.setFillColor(colors.grey); c.setFont("Helvetica", 8)
        c.drawString(tx, by + 21 * mm, "THIS REPORT IS PROVIDED BY")
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 15)
        c.drawString(tx, by + 14 * mm, BRAND)
        c.setFont("Helvetica", 8.5); c.setFillColor(colors.HexColor("#3A4A5E"))
        c.drawString(tx, by + 8.5 * mm, "Salesforce and Agentforce training, mentorship and free tools for the community.")
        c.setFillColor(ACCENT); c.setFont("Helvetica-Bold", 8.5)
        c.drawString(tx, by + 3.8 * mm, BRAND_URL)
        c.setFont("Helvetica-Oblique", 7.3); c.setFillColor(colors.grey)
        c.drawCentredString(cx, 21 * mm, "Generated with the help of AI and may contain errors or omissions. Read-only audit: items marked for removal are candidates to review.")
        c.drawCentredString(cx, 16.5 * mm, "Not affiliated with or endorsed by Salesforce, Inc. See the Disclaimer and Legal Notice at the end of this report.")
        c.restoreState()

    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="cover", frames=[frame], onPage=cover),
                          PageTemplate(id="body", frames=[frame], onPage=deco)])
    from reportlab.platypus.doctemplate import NextPageTemplate
    S = [NextPageTemplate("body"), PageBreak()]

    # 1 Executive summary
    S.append(Paragraph("1. Executive summary", H1))
    if nar.get("executive_summary"):
        for p in nar["executive_summary"].split("\n\n"):
            S.append(Paragraph(esc(p), BODY)); S.append(Spacer(1, 4))
    kpis = [["Org Debt Index", "Rating", "Findings", "High", "Medium", "Low"],
            [str(m["index"]), rate, str(len(findings)), str(m["by_sev"].get("H", 0)),
             str(m["by_sev"].get("M", 0)), str(m["by_sev"].get("L", 0))]]
    S += [Spacer(1, 6), table(kpis, [W / 6] * 6), Spacer(1, 8)]
    chart_severity(m["by_sev"], os.path.join(tmp, "sev.png"))
    chart_categories(m["by_cat"], os.path.join(tmp, "cat.png"))
    S.append(Table([[Image(os.path.join(tmp, "sev.png"), 62 * mm, 62 * mm),
                     Image(os.path.join(tmp, "cat.png"), 82 * mm, 62 * mm)]], colWidths=[W * 0.42, W * 0.58]))
    if nar.get("key_risks"):
        S.append(Paragraph("Key risks", H2)); S += bullets(nar["key_risks"])
    prev = s.get("history") or []
    if prev:
        S.append(Paragraph("Trend", H2))
        last = prev[-1]
        S.append(Paragraph(f"Previous audit {esc(last['date'])}: index {last['index']} -> now {m['index']}"
                           f" ({'improved' if m['index'] < last['index'] else 'worse' if m['index'] > last['index'] else 'no change'}).", BODY))
        if chart_trend(prev + [{"date": org.get("audit_date", "now"), "index": m["index"]}], os.path.join(tmp, "trend.png")):
            S.append(Image(os.path.join(tmp, "trend.png"), W, W * 2.2 / 7))

    # 2 Org profile & scoring
    S += [PageBreak(), Paragraph("2. Org profile and how the score was calculated", H1)]
    prof = [["Item", "Count"]] + [[k.replace("_", " ").title(), str(v)] for k, v in t.items()]
    S += [table(prof, [W * 0.6, W * 0.4]), Spacer(1, 8)]
    S.append(Paragraph(
        f"Points: High = 5, Medium = 2, Low = 0.5. Total points = <b>{m['points']:g}</b>. "
        f"Size base = custom fields + Apex classes + flows = <b>{m['denom']}</b>. "
        f"Org Debt Index = min(100, points / size base x 100) = <b>{m['index']}</b>. "
        "Bands: 0-15 Healthy, 16-35 Moderate, 36-60 High, 61-100 Critical.", BODY))

    # 3 Top objects
    S.append(Paragraph("3. Objects with the most debt", H1))
    objs = sorted(m["by_obj"].items(), key=lambda kv: -kv[1][0])[:15]
    if objs:
        rows = [["Object", "Points", "High", "Medium", "Low"]] + [
            [o, f"{v[0]:g}", v[1].get("H", 0), v[1].get("M", 0), v[1].get("L", 0)] for o, v in objs]
        S.append(table(rows, [W * 0.4, W * 0.15, W * 0.15, W * 0.15, W * 0.15]))
    else:
        S.append(none_para())

    # 4 Fix first
    S += [PageBreak(), Paragraph("4. Fix first - all High findings", H1)]
    hi = [r for r in findings if r["severity"] == "H"]
    hi.sort(key=lambda r: (r["category"], r.get("object", ""), r["rule_id"]))
    if hi:
        rows = [["Rule", "Category", "Object", "Component", "Detail", "Suggested action", "Effort"]] + [
            [r["rule_id"], r["category"], r.get("object", ""), r["component_name"], r["detail"],
             r["suggested_action"], r.get("effort", "")] for r in hi]
        S.append(table(rows, [W * .07, W * .11, W * .11, W * .17, W * .25, W * .22, W * .07]))
    else:
        S.append(none_para("No High findings."))

    # 5 Automation migration
    S += [PageBreak(), Paragraph("5. Workflow Rule and Process Builder migration", H1)]
    mig = s.get("migration", [])
    if mig:
        cnt = Counter(x.get("readiness") for x in mig)
        ready = round(100 * cnt.get("Easy", 0) / len(mig))
        S.append(Paragraph(f"<b>{len(mig)}</b> legacy automations still active. Flow Migration Readiness: "
                           f"<b>{ready}%</b> easy to migrate (Easy {cnt.get('Easy', 0)}, Medium {cnt.get('Medium', 0)}, "
                           f"Hard {cnt.get('Hard', 0)}). Salesforce has ended support for Workflow Rules and Process Builder.", BODY))
        S.append(Spacer(1, 6))
        rows = [["Type", "Name", "Object", "Actions", "Readiness", "Notes"]] + [
            [x.get("type"), x.get("name"), x.get("object"), x.get("actions"), x.get("readiness"), x.get("notes")] for x in mig]
        S.append(table(rows, [W * .13, W * .2, W * .12, W * .2, W * .1, W * .25]))
    else:
        S.append(none_para("No active Workflow Rules or Process Builders."))
    stack = [r for r in findings if r["rule_id"] in ("A6", "A7")]
    S.append(Paragraph("Objects with stacked automation", H2))
    if stack:
        S.append(table([["Object", "Detail"]] + [[r.get("object"), r["detail"]] for r in stack], [W * .25, W * .75]))
    else:
        S.append(none_para())

    # 6 Fields
    S += [PageBreak(), Paragraph("6. Field cleanup candidates", H1),
          Paragraph("<b>Deletion candidates - review required.</b> Integrations, reports, formulas and dynamic Apex "
                    "may use a field without showing in dependency data.", BODY), Spacer(1, 4)]
    fr = [r for r in findings if r["rule_id"] in ("F1", "F2", "F3")]
    if fr:
        rows = [["Rule", "Sev", "Object", "Field", "Detail"]] + [
            [r["rule_id"], SEV_NAME.get(r["severity"]), r.get("object"), r["component_name"], r["detail"]] for r in fr]
        S.append(table(rows, [W * .07, W * .1, W * .15, W * .25, W * .43], sev_col=1))
    else:
        S.append(none_para())
    imp = s.get("field_impact", [])
    S.append(Paragraph("Before-you-delete impact sheet", H2))
    if imp:
        rows = [["Object.Field", "Fill %", "Metadata dependencies", "Source hits", "Verdict"]] + [
            [f"{x['object']}.{x['field']}", x.get("fill_pct"), "; ".join(x.get("dependencies", [])) or "none found",
             x.get("source_hits", 0), x.get("verdict", "")] for x in imp]
        S.append(table(rows, [W * .25, W * .08, W * .37, W * .1, W * .2]))
    else:
        S.append(none_para())
    lim = [r for r in findings if r["rule_id"] in ("F5", "F6", "F4")]
    if lim:
        S.append(Paragraph("Other field and layout findings", H2))
        S.append(table([["Rule", "Object", "Component", "Detail"]] + [
            [r["rule_id"], r.get("object"), r["component_name"], r["detail"]] for r in lim], [W * .08, W * .17, W * .3, W * .45]))

    # 7 Code
    S += [PageBreak(), Paragraph("7. Code health", H1)]
    cov = s.get("coverage", {}).get("org_pct")
    S.append(Paragraph(f"Org-wide Apex coverage: <b>{cov if cov is not None else 'not available'}%</b>. "
                       f"Current API version: <b>{org.get('api_version', '')}</b>.", BODY))
    if chart_api(s.get("api_versions", {}), cur_api, os.path.join(tmp, "api.png")):
        S.append(Image(os.path.join(tmp, "api.png"), W, W * 2.6 / 7))
    cr = [r for r in findings if r["category"] == "Code"]
    if cr:
        rows = [["Rule", "Sev", "Component", "Detail", "Evidence"]] + [
            [r["rule_id"], SEV_NAME.get(r["severity"]), r["component_name"], r["detail"], r.get("evidence_file", "")] for r in cr]
        S.append(table(rows, [W * .07, W * .1, W * .23, W * .38, W * .22], sev_col=1))
    else:
        S.append(none_para())

    # 8 Reports & UI
    S += [PageBreak(), Paragraph("8. Reports, templates and UI clutter", H1)]
    ru = [r for r in findings if r["category"] == "Reports & UI"]
    if ru:
        agg = Counter((r["rule_id"], r["component_type"]) for r in ru)
        S.append(table([["Rule", "Component type", "Count"]] + [[k[0], k[1], v] for k, v in sorted(agg.items())],
                       [W * .15, W * .6, W * .25]))
        S.append(Paragraph("Full list is in the appendix and findings.csv.", SMALL))
    else:
        S.append(none_para())

    # 9 Security, access & licences
    S.append(Paragraph("9. Security, access and licence clutter", H1))
    sr = [r for r in findings if r["category"] == "Security"]
    if sr:
        S.append(Paragraph("<b>Deletion candidates - review required.</b> Folder sharing, manual sharing, Omni-Channel "
                           "skills-based routing and external tools may use a permission set, queue or group without "
                           "showing in this audit.", BODY))
        parts = [("Unused permission sets and permission set groups", ("S1", "S6")),
                 ("Queues and public groups with no active users", ("S7", "S8")),
                 ("Profiles, users and ownership", None)]
        grouped = {"S1", "S6", "S7", "S8"}
        for title, rules in parts:
            part = [r for r in sr if (r["rule_id"] in rules if rules else r["rule_id"] not in grouped)]
            S.append(Paragraph(title, H2))
            if part:
                rows = [["Rule", "Sev", "Type", "Component", "Detail"]] + [
                    [r["rule_id"], SEV_NAME.get(r["severity"]), r.get("component_type", ""), r["component_name"],
                     r["detail"]] for r in part]
                S.append(table(rows, [W * .06, W * .10, W * .18, W * .25, W * .41], sev_col=1))
            else:
                S.append(none_para())
    else:
        S.append(none_para())

    # 10 Storage
    S.append(Paragraph("10. Storage", H1))
    st = s.get("storage", {})
    if st:
        rows = [["Metric", "Value"]]
        if "data_used_mb" in st:
            rows.append(["Data storage", f"{st['data_used_mb']} / {st.get('data_max_mb', '?')} MB"])
        if "file_used_mb" in st:
            rows.append(["File storage", f"{st['file_used_mb']} / {st.get('file_max_mb', '?')} MB"])
        if "attachments_count" in st:
            rows.append(["Legacy Attachments (move to Files)", f"{st['attachments_count']} ({st.get('attachments_mb', '?')} MB)"])
        for o in st.get("top_objects", []):
            rows.append([f"Records: {o['object']}", f"{o['records']:,}"])
        S.append(table(rows, [W * .6, W * .4]))
    stf = [r for r in findings if r["category"] == "Storage"]
    if stf:
        S.append(Spacer(1, 4))
        S.append(table([["Rule", "Detail"]] + [[r["rule_id"], r["detail"]] for r in stf], [W * .1, W * .9]))

    # 11 Plan
    S += [PageBreak(), Paragraph("11. Cleanup plan", H1)]
    for key, title in (("plan_30", "First 30 days"), ("plan_60", "Days 31-60"), ("plan_90", "Days 61-90")):
        S.append(Paragraph(title, H2)); S += bullets(nar.get(key, [])) or [none_para("-")]
    S.append(Paragraph("Safe removal steps for any component", H2))
    S += bullets(["Back up metadata (sf project retrieve start) and export field data.",
                  "Confirm with the business owner and check integrations / external systems.",
                  "Hide first: remove from layouts and revoke field access; deactivate automation.",
                  "Wait one full business cycle (30 days, or a month-end/quarter-end).",
                  "Delete in a sandbox, run all tests, then deploy to production.",
                  "Re-run this audit and compare the Org Debt Index."])

    # 12 Gaps & method
    S.append(Paragraph("12. Coverage gaps and method", H1))
    S += bullets(s.get("gaps", [])) or [none_para("No gaps recorded.")]
    S.append(Spacer(1, 4))
    S.append(Paragraph("Rules applied (finding counts):", BODY))
    S.append(table([["Rule", "Findings"]] + [[k, v] for k, v in sorted(m["by_rule"].items())], [W * .3, W * .2]))

    # Appendix
    S += [PageBreak(), Paragraph("Appendix - all findings", H1)]
    order = {"H": 0, "M": 1, "L": 2}
    allf = sorted(findings, key=lambda r: (order.get(r["severity"], 3), r["category"], r.get("object", "")))
    rows = [["ID", "Rule", "Sev", "Category", "Object", "Component", "Detail"]] + [
        [r["finding_id"], r["rule_id"], SEV_NAME.get(r["severity"]), r["category"], r.get("object", ""),
         r["component_name"], r["detail"]] for r in allf]
    S.append(table(rows, [W * .09, W * .06, W * .08, W * .11, W * .12, W * .2, W * .34], sev_col=2))

    # Disclaimer
    S += [PageBreak(), Paragraph("Disclaimer and Legal Notice", H1)]
    for title, text in DISCLAIMER:
        S.append(Paragraph(f"<b>{esc(title)}</b>", BODY))
        S.append(Paragraph(esc(text), BODY)); S.append(Spacer(1, 5))
    S.append(Spacer(1, 8))
    about = Paragraph(f"<b>About {BRAND}</b><br/>{BRAND} helps Salesforce professionals and teams learn, build and grow "
                      f"through hands-on Salesforce and Agentforce training, mentorship and free community tools like this audit. "
                      f"Visit <b>{BRAND_URL}</b>.", BODY)
    if HAS_LOGO:
        S.append(Table([[Image(LOGO, 20 * mm, 20 * mm), about]], colWidths=[26 * mm, W - 26 * mm],
                       style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                                         ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])))
    else:
        S.append(about)
    S.append(Spacer(1, 6))
    S.append(Paragraph(f"Report generated {datetime.date.today().isoformat()} by the {BRAND} Salesforce Tech Debt Audit "
                       f"playbook, run by the user's own AI tool against the user's own Salesforce org.", SMALL))

    doc.build(S)
    return out, m


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "debt-audit"
    out, m = build(d)
    print(f"PDF written: {out}  (index {m['index']}, findings {sum(m['by_sev'].values())})")
```

### PDF contents (for reference)

1. Cover — org, date, API version, Org Debt Index badge and rating, finding counts
2. Executive summary — narrative, KPI table, severity and category charts, key risks, trend vs previous audit
3. Org profile and score calculation (shows the formula and the numbers)
4. Objects with the most debt
5. Fix first — every High finding with suggested action and effort
6. Workflow Rule and Process Builder migration — Flow Migration Readiness %, per-item readiness, stacked automation
7. Field cleanup candidates — F1/F2/F3 list and the before-you-delete impact sheet
8. Code health — coverage, API-version chart, code findings with evidence
9. Reports, templates, labels, static resources, dashboards
10. Security, access and licence clutter — unused permission sets and permission set groups, queues and public groups with no active users, empty profiles, dormant users, inactive owners
11. Storage
12. 30/60/90-day cleanup plan and safe removal steps
13. Coverage gaps and method (rules applied, counts)
14. Appendix — every finding

---

## 7. Verify before finishing

- Open the PDF (or render page 1 to an image) and check it has the cover, all sections, and charts.
- Recount findings by severity from `findings.csv` with a script and confirm they match the cover.
- Every finding has an `evidence_file` that exists.
- No command that changes the org was run (re-read your command history).
- Tell the human: the PDF path, the Org Debt Index and rating, the top 3 risks, and any gaps.

---

## 8. Re-running and trends

Before a new run, rename the old folder to `debt-audit-YYYY-MM-DD`. The new run reads those folders (2.7) and the PDF shows the trend chart automatically.

---

## Notes for humans

- Your org's metadata, counts and code are sent to your AI provider. Check company policy before running on production.
- Thresholds in section 3 can be edited — keep them fixed between runs so trends stay comparable.
- Findings are **candidates**. Confirm with business owners and check integrations before removing anything; back up metadata first.
- Large orgs (thousands of fields/reports) take longer and use more AI credits; run in a sandbox copy and allow time.

---

## Disclaimer

**AI-generated.** This playbook makes an AI assistant read your org and write a report. AI can misread data, miss components or draw wrong conclusions. Every finding must be checked by a qualified Salesforce professional before you act on it.

**Not professional advice.** For information only; not consulting, legal, security, compliance or financial advice.

**No warranty / limitation of liability.** Provided "as is", without warranties of any kind. To the maximum extent permitted by law, NexBlazers, its authors and contributors are not liable for any loss or damage (including data loss, downtime or failed deployments) arising from use of this playbook, its scripts or its reports.

**Your responsibility.** The audit is read-only, but any change you make is your decision. "Deletion candidates" are not confirmed as unused; permission sets, queues and groups may be used in ways the audit cannot see (folder sharing, Omni-Channel routing, external tools). Back up, test in a sandbox and follow your change process.

**Data privacy.** Running the audit sends org metadata, code and record counts to the AI provider you choose. You must have authority to access the org and must comply with your company's policies and applicable data-protection laws (e.g. India's DPDP Act 2023, EU GDPR). NexBlazers does not receive or store any of your data.

**Trademarks.** Salesforce, Apex, Flow, Lightning and AppExchange are trademarks of Salesforce, Inc. NexBlazers is independent and not affiliated with, sponsored by or endorsed by Salesforce, Inc.

The PDF report includes this notice in full on its last page. The PDF cover and footer carry the "Provided by NexBlazers" credit and logo and mark every page as AI-generated — do not remove these when sharing the report.

# UAR-Remediation-Check

**[▶ Try the live demo](https://sahanapujar.github.io/UAR-Remediation-Check/)** (runs in your browser on a 100-account sample; files you drop in are never uploaded)

Automates the manual VLOOKUP that UAR and SOX teams use to confirm revoked access was actually removed. Upload the access review decisions and an Active Directory export, and it flags every revocation that's still in place, nested groups included, and produces an audit-ready evidence workbook.

## Why this exists

After every user access review (UAR) campaign, someone has to prove to audit that the access reviewers revoked was actually taken away. In most teams that proof is built by hand:

1. Export the review decisions from SailPoint or the in-house review tool.
2. Export current group memberships from Active Directory.
3. VLOOKUP one against the other in Excel, row by row, and highlight anything marked "revoke" that still shows up in AD.

It is slow, it is repeated every campaign, and it is easy to get wrong. IDs don't line up (`CORP\jsmith` vs `jsmith` vs `JSMITH`), group names come as full DNs on one side and short names on the other, and a direct-membership lookup can't see access a user still gets through a nested group.

This tool does that reconciliation for you. You give it the two exports, and it gives you the exception list and the evidence workbook. It is meant to sit alongside whatever review tool you already use, not replace it.

**Active Directory is the first supported source.** The engine is source-agnostic, so other systems (Entra ID, Okta, databases, cloud IAM) can be added as connectors later.

## What it does

- Matches every review line to AD on **user + entitlement**, normalizing IDs (`DOMAIN\user`, `user@domain`, case) and group names (full DN vs CN).
- Auto-detects columns (sAMAccountName / AccountName / UserID / LoginID, Entitlement / AD Group / Permission, Decision / Action / Status, MemberOf / Groups), with manual overrides.
- Flags each line:

| Flag | Meaning |
|---|---|
| **FAIL** | Revoked, but still present in AD. This is an audit exception. A disabled account that still holds the group also fails. |
| **REVIEW** | Can't be closed automatically: the account isn't in AD (deleted? get evidence), approved access is missing, or the decision value isn't recognized. |
| **PASS** | AD matches the decision: revoked and gone, or approved and present. |

- **Nested groups (optional):** with a group-nesting export, it also catches access the user still inherits through another group after the direct membership was removed, and shows the path (for example `payroll-team > payroll-dept > payroll-export`).
- Produces an Excel workbook with a **Summary** tab (every metric with a plain-language definition), **Exceptions**, and the **Full Reconciliation**.

## Inputs

| # | File | Typical source |
|---|---|---|
| 1 | Review decisions: user, entitlement, decision | SailPoint certification export, or any UAR tool / spreadsheet |
| 2 | AD membership export: user, MemberOf, Enabled | `Get-ADUser -Filter * -Properties MemberOf,Enabled` |
| 3 | Group nesting export (optional) | `Get-ADGroup -Filter * -Properties MemberOf` |

Excel (.xlsx) or CSV.

## How to run

**Browser demo (no install).** Open the [live demo](https://sahanapujar.github.io/UAR-Remediation-Check/), or `docs/index.html` locally. It loads a 100-account sample automatically. Files you drop in are processed in your browser and never uploaded.

**Local drag-and-drop app.** Needs Python 3.10+.
- Windows: double-click `Run_UAR_Check.bat`
- Mac / Linux: `./run_uar_check.sh`

A page opens in your browser. Drop in the files, click **Run check**, review the exceptions, and download the evidence workbook.

**Command line.**
```
python remediation_check.py --review decisions.xlsx --ad ad_export.xlsx --ad-nesting groups.xlsx --out result.xlsx
```

## Sample data and tests

All sample data is synthetic.

```
python make_sample.py      # 100 accounts, 456 review lines, plus an answer key
python test_scenarios.py   # scores every flag against the answer key
```

Current result: **456 / 456 correct.** Scenarios covered: revoke removed, revoke still direct, deleted accounts, disabled accounts, approved present, approved missing, inconsistent ID formats, and nested groups (one level, two levels, direct and nested, circular nesting, and parent-only membership, which must pass). The browser demo uses a JavaScript port of the engine and matches the Python results line for line on the sample.

## Repository layout

| Path | What it is |
|---|---|
| `remediation_check.py` | The engine and CLI |
| `app.py` | Local drag-and-drop app (Streamlit) |
| `docs/index.html` | Browser demo, with the sample as CSV |
| `sample_data/` | Sample review, AD and nesting exports, and the answer key |
| `make_sample.py`, `test_scenarios.py` | Test data generator and scorer |

## Roadmap

More AD scenarios first:
- access re-added after removal
- stale export dates
- rehires and reused IDs
- multiple accounts per person
- renamed groups
- duplicate or conflicting decisions
- undecided items
- population completeness

Then additional sources on the same engine.

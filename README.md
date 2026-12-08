# UAR Remediation Check

**[▶ Try the live demo](https://sahanapujar.github.io/UAR-Remediation-Check/)**

A tool I built to automate post-certification remediation validation for User Access Reviews (UAR).

The live demo runs directly in your browser with a sample of 100 accounts. Any files you upload are processed within your browser and are never sent to a server.

## Why I built this

One of the recurring challenges in Identity and Access Governance is validating whether access marked for revocation during a User Access Review was actually removed.

Completing an access review campaign is one thing. Making sure the remediation happened is another.

A typical post-review validation process involves:

1. Exporting access review decisions from SailPoint or another UAR platform.
2. Exporting current user and group memberships from Active Directory.
3. Comparing both datasets using Excel, VLOOKUPs, and manual validations.
4. Identifying outstanding revocations and preparing evidence for audit.

This process can become time-consuming, especially when dealing with thousands of entitlements across multiple review campaigns.

There are also some practical challenges that make the reconciliation more complicated:

- Inconsistent user ID formats, such as `CORP\jsmith`, `jsmith`, and `JSMITH`.
- Group names represented as distinguished names (DNs) in one export and common names (CNs) in another.
- Access that continues to exist through nested AD groups, even after direct membership is removed.
- Disabled or deleted accounts that require additional validation.
- Maintaining consistent and traceable evidence across review cycles.

I wanted to simplify this process by building a tool that takes the review decisions and current access data, reconciles them, identifies remediation gaps, and generates structured audit evidence.

The idea is not to replace an existing IGA platform, but to complement it with an independent post-remediation validation capability.

Active Directory is the first supported source. The reconciliation engine is designed with future integrations in mind, including Microsoft Entra ID, Okta, databases, and cloud IAM platforms.

## What the tool does

### 1. Identity and entitlement matching

Reconciles access review decisions against Active Directory memberships using a combination of user identity and entitlement.

It handles variations in:

- Usernames, domain prefixes, UPNs, and capitalization.
- AD group names, including full distinguished names and common names.
- Column naming conventions across different export formats.

The tool automatically identifies relevant columns and allows manual mapping when needed.

### 2. Remediation validation

Each review record is evaluated and assigned one of three results:

| Result | Description |
|---|---|
| **FAIL** | Access was marked for revocation but is still present in AD. This includes disabled accounts that retain the entitlement. |
| **REVIEW** | Additional investigation or evidence is required. Examples include accounts not found in AD, groups not found anywhere in the AD export (renamed group, a line from another application, or an incomplete export), missing approved access, or unrecognized review decisions. |
| **PASS** | Current access matches the review decision. Revoked access is no longer present, or approved access remains in place. Approvals with an exception (for example IdentityIQ "Allow Exception") are checked the same way as approvals. |

### 3. Nested group validation

Removing a user from an AD group does not necessarily mean their effective access has been removed. The user may still inherit the same entitlement through another group.

When an optional group-nesting export is provided, the tool checks inherited memberships and identifies the path through which access still exists. For example:

```
payroll-team → payroll-dept → payroll-export
```

This helps identify remediation gaps that a standard Excel lookup or direct group membership check could miss.

### 4. Audit evidence generation

The tool generates an Excel workbook containing:

- **Summary:** Reconciliation metrics with clear definitions.
- **Exceptions:** Records requiring remediation or further investigation.
- **Full Reconciliation:** Complete results for every access review record.

The objective is to reduce manual evidence preparation while maintaining visibility and traceability into how each record was evaluated.

## Required inputs

| File | Required information | Typical source |
|---|---|---|
| Access review decisions | User, entitlement, decision | SailPoint certification export or any UAR platform |
| AD membership export | User, MemberOf (Enabled optional) | Active Directory |
| Group nesting export (optional) | Group, MemberOf | Active Directory |

Both Excel (.xlsx) and CSV formats are supported.

AD membership data can be retrieved using:

```powershell
Get-ADUser -Filter * -Properties MemberOf,Enabled |
  Select-Object SamAccountName, Enabled, @{n='MemberOf';e={$_.MemberOf -join ';'}} |
  Export-Csv ad_membership.csv -NoTypeInformation -Encoding UTF8
```

Group nesting information can be retrieved using:

```powershell
Get-ADGroup -Filter * -Properties MemberOf |
  Select-Object Name, @{n='MemberOf';e={$_.MemberOf -join ';'}} |
  Export-Csv ad_group_nesting.csv -NoTypeInformation -Encoding UTF8
```

The `-join ';'` step matters: without it, `Export-Csv` writes `Microsoft.ActiveDirectory.Management.ADPropertyValueCollection` instead of the actual group list.

## How to run

### Option 1: Browser demo — no installation required

Open the [live demo](https://sahanapujar.github.io/UAR-Remediation-Check/).

The demo automatically loads a synthetic dataset of 100 accounts, so you can explore the functionality without preparing your own files. All reconciliation happens locally within your browser.

To run it from your own copy of the repository, serve the `docs` folder (for example `python -m http.server` inside `docs`) and open it in a browser. Opening `index.html` directly from disk works with your own files, but the browser blocks the built-in sample from loading.

### Option 2: Local drag-and-drop application

Requires Python 3.10 or later.

- Windows: double-click `Run_UAR_Check.bat`
- Mac/Linux: run `./run_uar_check.sh`

Once the application opens:

1. Upload the access review decisions.
2. Upload the AD membership export.
3. Upload the group nesting export, if available.
4. Click **Run check**.
5. Review the exceptions and download the evidence workbook.

### Option 3: Command line

```
python remediation_check.py --review decisions.xlsx --ad ad_export.xlsx --ad-nesting groups.xlsx --out result.xlsx
```

## Testing and validation

I wanted to test the tool beyond straightforward approved and revoked access scenarios, including some of the edge cases that make access remediation validation challenging.

The test dataset contains:

- 100 synthetic user accounts.
- 456 access review records.
- An expected-results answer key.

The following scenarios are covered:

| Category | Scenarios |
|---|---|
| Revocation | Successfully removed access, outstanding revocations |
| Account status | Deleted and disabled accounts |
| Approved access | Approved access present or missing |
| Data quality | Inconsistent user ID and group name formats |
| Nested groups | Single-level nesting, multi-level nesting, direct and inherited access |
| Edge cases | Circular group nesting and parent-only membership |

Current test results: **456/456** records correctly classified against the synthetic answer key.

The browser-based JavaScript implementation also produces the same results as the Python engine across the sample dataset.

To generate the sample data and run the tests:

```
python make_sample.py
python test_scenarios.py
```

All sample data used in this repository is synthetic.

## Repository structure

| File / Directory | Purpose |
|---|---|
| `remediation_check.py` | Core reconciliation engine and CLI |
| `app.py` | Local Streamlit application |
| `docs/index.html` | Browser-based application and demo |
| `sample_data/` | Synthetic datasets and expected results |
| `make_sample.py` | Test data generator |
| `test_scenarios.py` | Automated scenario validation |

## Roadmap

There are several more real-world IAM scenarios I would like to address as this project evolves.

**Active Directory validation**

- Access re-added after successful remediation.
- Stale exports and timestamp validation.
- Resolving duplicate or conflicting certification decisions (duplicates are already detected and listed).
- Review population completeness.

**Additional identity sources**

- SaaS and third-party application entitlements.
- Microsoft Entra ID.
- Okta.
- Database entitlements.
- Cloud IAM platforms.

The longer-term goal is to extend the same reconciliation framework across multiple identity sources and make post-certification validation less dependent on manual processes.

## Project focus

This project brings together several areas of IAM and cybersecurity that I am particularly interested in:

- Identity Governance and Administration (IGA)
- User Access Reviews and certifications
- IAM automation
- SOX compliance and audit readiness

I built this project around a simple idea: completing an access review should not mean hours of manual VLOOKUPs and spreadsheet work, and it should not be the end of the control. Validating that the decisions were actually enforced is equally important, and automating that validation is the best way forward.

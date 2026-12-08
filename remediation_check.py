#!/usr/bin/env python3
"""
SOX access-review remediation check (closed-loop validation).

Inputs : 1) Review decisions export (SailPoint / any cert tool)  -> user, entitlement, decision
         2) AD export (source of truth)                          -> user, group membership
Output : Excel workbook with Summary, Exceptions, Full Reconciliation (and Duplicates, when any).

Replaces the manual VLOOKUP: every "revoke" is checked against AD and flagged if still present.

Usage:
  python remediation_check.py --review decisions.xlsx --ad ad_export.xlsx --out result.xlsx
  Optional: --ad-nesting groups.xlsx   (group nesting export -> evaluates inherited access)
  Optional column overrides: --review-user, --review-ent, --review-decision, --ad-user, --ad-groups
"""
import argparse, re, sys
from datetime import datetime
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ---------- column auto-detection ----------
ALIASES = {
    "user": ["samaccountname", "sam account name", "samid", "sam id", "accountname", "account name",
             "account", "userid", "user id", "loginid", "login id", "login", "username", "user name",
             "nativeidentity", "native identity", "identity", "employeeid"],
    "ent": ["entitlement", "entitlementvalue", "entitlement value", "adgroup", "ad group", "group",
            "groupname", "group name", "permission", "permissions", "access", "value", "attribute value"],
    "decision": ["decision", "action", "status", "reviewdecision", "review decision", "certification decision",
                 "outcome", "result"],
    "groups": ["memberof", "member of", "groups", "group", "groupname", "group name", "adgroup", "ad group",
               "permission", "permissions", "entitlement"],
}
REVOKE_WORDS = {"revoke", "revoked", "remove", "removed", "remediate", "remediated", "deny", "denied",
                "reject", "rejected", "delete", "revocation", "remove access"}
APPROVE_WORDS = {"approve", "approved", "keep", "retain", "certify", "certified", "allow", "allowed",
                 "maintain", "accept", "accepted"}


def norm_col(c):
    return re.sub(r"[^a-z0-9 ]", "", str(c).lower().replace("_", " ")).strip()


def pick(df, key, override=None, exclude=()):
    if override:
        if override not in df.columns:
            sys.exit(f"Column '{override}' not found. Available: {list(df.columns)}")
        return override
    normed = {norm_col(c): c for c in df.columns if c not in exclude}
    for alias in ALIASES[key]:
        for nc, orig in normed.items():
            if nc == alias or nc.replace(" ", "") == alias.replace(" ", ""):
                return orig
    sys.exit(f"Could not detect the '{key}' column. Columns: {list(df.columns)}. Use the override flag.")


# ---------- normalization ----------
def norm_user(v):
    if pd.isna(v):
        return ""
    s = str(v).strip()
    s = s.split("\\")[-1]          # CORP\jsmith -> jsmith
    s = s.split("@")[0]            # jsmith@corp.com -> jsmith
    return s.lower()


def norm_group(v):
    if pd.isna(v):
        return ""
    s = str(v).strip()
    m = re.match(r"(?i)^\s*cn=((?:\\,|[^,])+)", s)   # full DN -> CN
    if m:
        s = m.group(1).replace("\\,", ",")
    s = s.split("\\")[-1]
    return s.strip().lower()


def split_groups(v):
    if pd.isna(v) or str(v).strip() == "":
        return []
    s = str(v)
    # DNs contain commas, so split on ; | or newline only
    parts = re.split(r"[;\|\n\r]+", s)
    return [p for p in (x.strip() for x in parts) if p]


def classify(v):
    s = str(v).strip().lower()
    if "exception" in s or s == "mitigated":   # IdentityIQ "Allow Exception": access kept until an expiry date
        return "Exception"
    if s in REVOKE_WORDS or any(w in s for w in ("revok", "remov", "reject", "deni", "deny")):
        return "Revoke"
    if s in APPROVE_WORDS or any(w in s for w in ("approv", "certif", "keep", "retain")):
        return "Approve"
    return "Other"


def read_any(path, sheet=None):
    if path.lower().endswith((".csv", ".txt")):
        return pd.read_csv(path, dtype=str)
    return pd.read_excel(path, sheet_name=sheet or 0, dtype=str)


# ---------- core ----------
def run(a):
    rv = read_any(a.review, a.review_sheet)
    ad = read_any(a.ad, a.ad_sheet)
    rv.columns = [str(c).strip() for c in rv.columns]
    ad.columns = [str(c).strip() for c in ad.columns]

    r_user = pick(rv, "user", a.review_user)
    r_ent = pick(rv, "ent", a.review_ent, exclude=(r_user,))
    r_dec = pick(rv, "decision", a.review_decision, exclude=(r_user, r_ent))
    a_user = pick(ad, "user", a.ad_user)
    a_grp = pick(ad, "groups", a.ad_groups, exclude=(a_user,))
    a_enabled = next((c for c in ad.columns if norm_col(c) in ("enabled", "account enabled", "status")), None)

    # Build AD membership index (works for multi-valued MemberOf OR one row per group)
    ad_accounts, ad_members, ad_enabled = set(), set(), {}
    for _, row in ad.iterrows():
        u = norm_user(row[a_user])
        if not u:
            continue
        ad_accounts.add(u)
        if a_enabled:
            ad_enabled[u] = str(row[a_enabled]).strip()
        for g in split_groups(row[a_grp]):
            ad_members.add((u, norm_group(g)))

    # Optional group-nesting export: one row per group with its parent groups (MemberOf)
    parents = {}
    n_col = n_grp = None
    if a.ad_nesting:
        nest = read_any(a.ad_nesting, a.ad_nesting_sheet)
        nest.columns = [str(c).strip() for c in nest.columns]
        n_grp = a.nest_group or next((c for c in nest.columns if norm_col(c).replace(" ", "") in
                 ("groupname", "group", "name", "samaccountname", "cn", "distinguishedname")), None)
        n_col = a.nest_memberof or next((c for c in nest.columns if c != n_grp and norm_col(c).replace(" ", "") in
                 ("memberof", "parentgroups", "parentgroup", "parent")), None)
        if not n_grp or not n_col:
            sys.exit(f"Nesting file needs a group column and a MemberOf/parent column. Columns: {list(nest.columns)}")
        for _, row in nest.iterrows():
            child = norm_group(row[n_grp])
            if child:
                parents.setdefault(child, set()).update(norm_group(x) for x in split_groups(row[n_col]))

    # Every group the AD side knows about. A review line whose group is in none of these
    # cannot be checked (renamed group, other application, broken export) -> REVIEW, never PASS.
    known_groups = {g for _, g in ad_members} | set(parents) | {p for ps in parents.values() for p in ps}

    direct_by_user = {}
    for u, g in ad_members:
        direct_by_user.setdefault(u, set()).add(g)

    def inherited_paths(u):
        """BFS up the nesting tree from each direct group. Returns {group: 'direct > parent > ...'}; cycle-safe."""
        paths = {}
        queue = [(g, [g]) for g in sorted(direct_by_user.get(u, ()))]
        seen = set(g for g, _ in queue)
        while queue:
            g, path = queue.pop(0)
            for p_ in sorted(parents.get(g, ())):
                if p_ not in seen:
                    seen.add(p_)
                    paths[p_] = path + [p_]
                    queue.append((p_, path + [p_]))
        return paths

    eff_cache = {}
    out = []
    for _, row in rv.iterrows():
        u, g = norm_user(row[r_user]), norm_group(row[r_ent])
        dec = classify(row[r_dec])
        in_acct = u in ad_accounts
        direct = (u, g) in ad_members
        if u not in eff_cache:
            eff_cache[u] = inherited_paths(u) if parents else {}
        via = eff_cache[u].get(g)
        inherited = via is not None
        in_ad = direct or inherited
        path_txt = " > ".join(via) if via else ""
        group_known = g in known_groups
        group_msg = "GROUP NOT FOUND IN AD - Check the group name, or whether this line belongs to another application"
        if dec == "Revoke":
            if not in_acct:
                status, flag = "ACCOUNT NOT IN AD - Verify deletion/disablement evidence", "REVIEW"
            elif not group_known:
                status, flag = group_msg, "REVIEW"
            elif direct and inherited:
                status, flag = "NOT REMEDIATED - Still a direct member AND inherited via nested group", "FAIL"
            elif direct:
                status, flag = "NOT REMEDIATED - Revoked access still present in AD", "FAIL"
            elif inherited:
                status, flag = "NOT REMEDIATED - Direct membership removed but access still inherited via nested group", "FAIL"
            else:
                status, flag = "REMEDIATED - Access removed", "PASS"
        elif dec in ("Approve", "Exception"):
            kept = "Approved with exception" if dec == "Exception" else "Approved access"
            if not in_acct:
                status, flag = "ACCOUNT NOT IN AD - Approved access missing", "REVIEW"
            elif not group_known:
                status, flag = group_msg, "REVIEW"
            elif direct:
                status, flag = f"RETAINED - {kept} present", "PASS"
            elif inherited:
                status, flag = f"RETAINED - {kept} present via nested group only", "PASS"
            else:
                status, flag = "APPROVED ACCESS MISSING - Removed without revoke decision", "REVIEW"
        else:
            status, flag = f"UNRECOGNIZED DECISION '{row[r_dec]}'", "REVIEW"
        rec = row.to_dict()
        rec.update({
            "Normalized User": u, "Normalized Entitlement": g,
            "Decision Class": "Approve (exception)" if dec == "Exception" else dec,
            "Account In AD": "Yes" if in_acct else "No",
            "AD Account Enabled": ad_enabled.get(u, "") if in_acct else "",
            "Entitlement In AD": "Yes" if in_ad else "No",
            "Direct Member": "Yes" if direct else "No",
            "Inherited Via Nesting": "Yes" if inherited else ("No" if parents else "Not checked"),
            "Nesting Path": path_txt,
            "Remediation Status": status, "Flag": flag,
        })
        out.append(rec)

    res = pd.DataFrame(out)
    order = {"FAIL": 0, "REVIEW": 1, "PASS": 2}
    res = res.sort_values(by=["Flag", "Normalized User"], key=lambda s: s.map(order) if s.name == "Flag" else s)
    exc = res[res["Flag"] != "PASS"]
    dupes = res[res.duplicated(["Normalized User", "Normalized Entitlement"], keep=False)]

    rev = res[res["Decision Class"] == "Revoke"]
    grp_missing = res["Remediation Status"].str.startswith("GROUP NOT FOUND")
    acct_missing = res["Account In AD"] == "No"
    rev_eval = rev[(rev["Account In AD"] == "Yes") & ~grp_missing.loc[rev.index]]
    rf = rev["Flag"]
    rd = res.loc[rev.index, "Direct Member"]
    ri = res.loc[rev.index, "Inherited Via Nesting"]
    is_app = res["Decision Class"].isin(["Approve", "Approve (exception)"])
    D = "" # spacer
    summary = [
        ("Run timestamp", datetime.now().strftime("%Y-%m-%d %H:%M"), "When this check was run."),
        ("Review decisions file", a.review, "Certification export (SailPoint or other review tool). Says what SHOULD be removed."),
        ("AD export file (source of truth)", a.ad, "Current AD user-to-group membership. Says what IS still there."),
        ("Columns used - review", f"user={r_user} | entitlement={r_ent} | decision={r_dec}",
         "Columns auto-detected in the review file. Confirm they are the right ones."),
        ("Columns used - AD", f"user={a_user} | groups={a_grp}" + (f" | enabled={a_enabled}" if a_enabled else ""),
         "Columns auto-detected in the AD export. Confirm they are the right ones."),
        ("Group nesting file", f"{a.ad_nesting} (group={n_grp} | parents={n_col}); {len(parents)} groups indexed"
         if a.ad_nesting else "Not provided - nested/inherited access NOT evaluated",
         "Group-to-parent-group export used to find access inherited through nested groups. If not provided, only direct membership is checked."),
        (D, D, D),
        ("Total review line items", len(res), "Every user + entitlement decision in the review file (approved and revoked)."),
        ("Revoke decisions", len(rev), "Lines the reviewer marked for removal. These are what the remediation test is about."),
        ("  Remediated (PASS)", int((rf == "PASS").sum()),
         "Revoked, and the user no longer has the group in AD, neither directly nor through a nested group. Removal is confirmed."),
        ("  NOT remediated (FAIL)", int((rf == "FAIL").sum()),
         "Revoked, but the user still has the access in AD. Audit exception. Enabled/disabled status does not change this: a disabled account that keeps the group still fails."),
        ("    of which direct membership still present", int(((rf == "FAIL") & (rd == "Yes")).sum()),
         "The user is still a direct member of the revoked group. The removal was never done (or was rolled back)."),
        ("    of which inherited only via nested group", int(((rf == "FAIL") & (rd == "No") & (ri == "Yes")).sum()),
         "The direct membership was removed, but the user is still in another group nested inside the revoked group, so they still get the access. A direct-only VLOOKUP misses these. See the Nesting Path column."),
        ("  Account not in AD (REVIEW)", int(((rf == "REVIEW") & acct_missing.loc[rev.index]).sum()),
         "Revoked, but the user ID is not in the AD export at all. Likely deleted or terminated, so access is probably gone, but get deletion evidence (ticket, AD deletion log) before closing. Also check for an ID typo."),
        ("  Group not found in AD (REVIEW)", int(((rf == "REVIEW") & grp_missing.loc[rev.index]).sum()),
         "Revoked, but this group does not appear anywhere in the AD export, so the tool cannot tell whether it was removed. Check the group name (renamed, or a display name instead of the AD name), whether the line belongs to another application, and that the AD export is complete."),
        ("Revoke remediation rate (accounts present in AD)",
         f"{(rev_eval['Flag'] == 'PASS').mean():.1%}" if len(rev_eval) else "n/a",
         "Remediated (PASS) divided by revoke decisions where the account still exists in AD. Deleted accounts and groups not found in AD are left out because they need checking, not a pass/fail."),
        ("Approve decisions", int(is_app.sum()), "Lines the reviewer certified to keep, including approvals with an exception."),
        ("  of which approved with exception", int((res["Decision Class"] == "Approve (exception)").sum()),
         "Kept under an exception (for example IdentityIQ 'Allow Exception'), usually with an expiry date. Checked like an approval: the access should still be present."),
        ("  Approved access missing / account missing (REVIEW)", int((is_app & (res["Flag"] == "REVIEW")).sum()),
         "Approved, but the access, the account or the group is not in AD. Not a control failure, but it means access changed outside the review: removed without a revoke, account deleted, or a group rename."),
        ("Unrecognized decisions", int((res["Decision Class"] == "Other").sum()),
         "Decision values the script could not read as approve or revoke (blank, Pending, Delegated, etc.). Each needs a manual look."),
        ("Duplicate user+entitlement lines in review", len(dupes),
         "The same user and group appear more than once in the review file, sometimes with conflicting decisions. Listed on the Duplicates tab."),
        (D, D, D),
        ("Control result", "EXCEPTIONS FOUND" if (res["Flag"] == "FAIL").any() else "NO FAILED REMEDIATIONS",
         "EXCEPTIONS FOUND if any revoke is still in AD. All rows to act on are on the Exceptions tab."),
        (D, D, D),
        ("FLAG LEGEND", D, D),
        ("FAIL (red)", D, "Revoked access is still present in AD, directly or inherited. Must be remediated and re-tested."),
        ("REVIEW (yellow)", D, "Cannot be auto-closed. Needs analyst judgment or evidence: account not in AD, group not found in AD, approved access missing, unreadable decision."),
        ("PASS (green)", D, "Matches the decision: revoked and gone, or approved and present."),
    ]
    write(a.out, summary, exc, res, dupes)
    for k, v, _ in summary:
        if k and v != "":
            print(f"{k}: {v}")
    print(f"\nWrote {a.out}")


def write(path, summary, exc, res, dupes):
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        pd.DataFrame(summary, columns=["Metric", "Value", "Description"]).to_excel(w, sheet_name="Summary", index=False)
        exc.to_excel(w, sheet_name="Exceptions", index=False)
        res.to_excel(w, sheet_name="Full Reconciliation", index=False)
        if len(dupes):
            dupes.to_excel(w, sheet_name="Duplicates", index=False)
    wb = load_workbook(path)
    fills = {"FAIL": "F8CBAD", "REVIEW": "FFE699", "PASS": "C6EFCE"}
    hdr = PatternFill("solid", fgColor="1F3864")
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font = Font(name="Arial", bold=True, color="FFFFFF")
            c.fill = hdr
            c.alignment = Alignment(vertical="center", wrap_text=True)
        flag_col = next((c.column for c in ws[1] if c.value == "Flag"), None)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.font = Font(name="Arial", size=10, bold=(ws.title == "Summary" and c.column == 1 and
                                                           str(c.value or "").startswith("Control")))
            if flag_col:
                f = fills.get(row[flag_col - 1].value)
                if f:
                    for c in row:
                        c.fill = PatternFill("solid", fgColor=f)
        for col in ws.columns:
            width = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 70)
        if ws.title == "Summary":
            ws.column_dimensions["C"].width = 95
            for row in ws.iter_rows(min_row=2):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
                if str(row[0].value or "").startswith(("FAIL", "REVIEW", "PASS")):
                    row[0].fill = PatternFill("solid", fgColor=fills[row[0].value.split()[0]])
                if row[0].value == "FLAG LEGEND":
                    row[0].font = Font(name="Arial", size=10, bold=True)
        ws.freeze_panes = "A2"
        if ws.max_row > 1 and ws.title != "Summary":
            ws.auto_filter.ref = ws.dimensions
    wb.save(path)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--review", required=True)
    p.add_argument("--ad", required=True)
    p.add_argument("--out", default=f"Remediation_Check_{datetime.now():%Y%m%d}.xlsx")
    p.add_argument("--review-sheet"); p.add_argument("--ad-sheet")
    p.add_argument("--review-user"); p.add_argument("--review-ent"); p.add_argument("--review-decision")
    p.add_argument("--ad-user"); p.add_argument("--ad-groups")
    p.add_argument("--ad-nesting", help="Optional group nesting export (group + its MemberOf parent groups)")
    p.add_argument("--ad-nesting-sheet"); p.add_argument("--nest-group"); p.add_argument("--nest-memberof")
    run(p.parse_args())

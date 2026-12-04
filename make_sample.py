"""
Generate a 100-account UAR test set with a known answer key.

Outputs (sample_data/):
  Access_Review_Decisions_SailPoint.xlsx  - review decisions (input 1)
  AD_Group_Membership_Export.xlsx         - user -> direct MemberOf (input 2, source of truth)
  AD_Group_Nesting_Export.xlsx            - group -> parent groups (input 3, Get-ADGroup -Properties MemberOf)
  Expected_Results_AnswerKey.xlsx         - scenario + expected flag per review line (NOT an input; used by tests)
"""
import random
import pandas as pd

random.seed(2026)
OUT = "sample_data/"
DN = lambda g: f"CN={g},OU=Groups,OU=Corp,DC=corp,DC=example,DC=com"

# ---- group model ---------------------------------------------------------
# child -> parents   (membership in child grants parent)
NESTING = {
    "GG-Treasury-Ops":     ["GG-Treasury-Wire-Release"],
    "GG-Payroll-Team":     ["GG-Payroll-Dept"],
    "GG-Payroll-Dept":     ["GG-Payroll-Export"],          # 2-level chain
    "GG-IT-Ops":           ["GG-IT-Server-Admins"],
    "GG-Tier0-Ops":        ["GG-Domain-Admins-Tier0"],
    "GG-Finance-Analysts": ["GG-Finance-ReadOnly"],
    "GG-Finance-SAP-Approver": ["GG-Finance-All"],         # SAP-Approver is a CHILD of Finance-All
    "GG-Proj-Alpha":       ["GG-Proj-Beta"],
    "GG-Proj-Beta":        ["GG-Proj-Alpha"],               # circular nesting
}
# reviewed group -> the group a user can sit in to inherit it (and the chain)
INHERIT_VIA = {
    "GG-Treasury-Wire-Release": ("GG-Treasury-Ops", 1),
    "GG-Payroll-Export":        ("GG-Payroll-Team", 2),
    "GG-IT-Server-Admins":      ("GG-IT-Ops", 1),
    "GG-Domain-Admins-Tier0":   ("GG-Tier0-Ops", 1),
    "GG-Finance-ReadOnly":      ("GG-Finance-Analysts", 1),
    "GG-Proj-Beta":             ("GG-Proj-Alpha", "cycle"),
}
NESTED_TARGETS = list(INHERIT_VIA)
DIRECTION_TARGET = "GG-Finance-SAP-Approver"   # user in parent (Finance-All) does NOT get it
FLAT = ["GG-IT-VPN-Users", "GG-Sales-CRM-Edit", "GG-HR-Workday-Admin", "GG-Marketing-Share",
        "GG-Legal-Contracts", "GG-Audit-Read", "GG-Citrix-Users", "GG-Ops-Reporting"]
REVIEWABLE = NESTED_TARGETS + [DIRECTION_TARGET] + FLAT
NOISE = ["GG-AllStaff", "GG-Office365-E5", "GG-Printers-HQ"]   # never reviewed, no nesting

# ---- identities ------------------------------------------------------------
FIRST = ["James","Mary","Robert","Patricia","John","Jennifer","Michael","Linda","David","Elizabeth","William",
         "Barbara","Richard","Susan","Joseph","Jessica","Thomas","Sarah","Chris","Karen","Daniel","Lisa","Matthew",
         "Nancy","Anthony","Priya","Wei","Asha","Carlos","Fatima","Kenji","Olga","Ravi","Mei","Diego","Aisha"]
LAST = ["Smith","Johnson","Williams","Brown","Jones","Garcia","Miller","Davis","Rodriguez","Martinez","Lee",
        "Patel","Nguyen","Kim","Chen","Shah","Wilson","Anderson","Thomas","Taylor","Moore","Jackson","White","Lopez"]
DEPTS = ["Finance", "Treasury", "IT", "HR", "Sales", "Payroll", "Legal", "Marketing", "Audit", "Operations"]

users, used = [], set()
while len(users) < 95:
    f, l = random.choice(FIRST), random.choice(LAST)
    sam = (f[0] + l).lower()[:20]
    if sam in used:
        sam = sam + str(random.randint(2, 9))
    if sam in used:
        continue
    used.add(sam)
    users.append(dict(sam=sam, name=f"{f} {l}", dept=random.choice(DEPTS), kind="Human"))
for s in ["svc_backup", "svc_sqlagent", "svc_payroll_ftp", "svc_reporting", "svc_scanner"]:
    users.append(dict(sam=s, name=s.replace("_", " ").title(), dept="IT", kind="Service"))

idx = list(range(len(users)))
random.shuffle(idx)
deleted = set(idx[:3])          # removed from AD entirely
disabled = set(idx[3:9])        # still in AD, Enabled = False

# ---- scenarios -------------------------------------------------------------
REVOKE_SCEN = [
    ("R-REMOVED", "PASS", 30), ("R-STILL-DIRECT", "FAIL", 12),
    ("R-NESTED-1LVL", "FAIL", 6), ("R-NESTED-2LVL", "FAIL", 3), ("R-DIRECT+NESTED", "FAIL", 3),
    ("R-NESTED-CYCLE", "FAIL", 2), ("R-PARENT-ONLY", "PASS", 3),
]
APPROVE_SCEN = [("A-PRESENT", "PASS", 70), ("A-NESTED-ONLY", "PASS", 5), ("A-MISSING", "REVIEW", 5)]


def pick_scen(table):
    return random.choices([t[:2] for t in table], [t[2] for t in table])[0]


def messy(sam):
    return random.choices([sam, f"CORP\\{sam}", sam.upper(), f"{sam}@corp.example.com"], [60, 20, 10, 10])[0]


review, key = [], []
direct = {i: set(random.sample(NOISE, random.randint(1, 3))) for i in range(len(users))}

for i, u in enumerate(users):
    n_items = random.randint(3, 6)
    chosen = random.sample(REVIEWABLE, n_items)
    for g in chosen:
        decision = random.choices(["Revoked", "Approved"], [40, 60])[0]
        if decision == "Revoked":
            scen, exp = pick_scen(REVOKE_SCEN)
            # make scenario valid for this group, else fall back
            if scen.startswith("R-NESTED") or scen == "R-DIRECT+NESTED":
                if g not in INHERIT_VIA:
                    scen, exp = "R-STILL-DIRECT", "FAIL"
                elif scen == "R-NESTED-2LVL" and INHERIT_VIA[g][1] != 2:
                    scen = "R-NESTED-1LVL" if INHERIT_VIA[g][1] == 1 else "R-NESTED-CYCLE"
                elif scen == "R-NESTED-CYCLE" and INHERIT_VIA[g][1] != "cycle":
                    scen = "R-NESTED-1LVL" if INHERIT_VIA[g][1] == 1 else "R-NESTED-2LVL"
                elif scen == "R-NESTED-1LVL" and INHERIT_VIA[g][1] != 1:
                    scen = "R-NESTED-2LVL" if INHERIT_VIA[g][1] == 2 else "R-NESTED-CYCLE"
            if scen == "R-PARENT-ONLY" and g != DIRECTION_TARGET:
                scen, exp = "R-REMOVED", "PASS"
            if scen == "R-STILL-DIRECT":
                direct[i].add(g)
            elif scen in ("R-NESTED-1LVL", "R-NESTED-2LVL", "R-NESTED-CYCLE"):
                direct[i].add(INHERIT_VIA[g][0])
            elif scen == "R-DIRECT+NESTED":
                direct[i] |= {g, INHERIT_VIA[g][0]}
            elif scen == "R-PARENT-ONLY":
                direct[i].add("GG-Finance-All")
        else:
            scen, exp = pick_scen(APPROVE_SCEN)
            if scen == "A-NESTED-ONLY" and g not in INHERIT_VIA:
                scen, exp = "A-PRESENT", "PASS"
            if scen == "A-PRESENT":
                direct[i].add(g)
            elif scen == "A-NESTED-ONLY":
                direct[i].add(INHERIT_VIA[g][0])
        if i in deleted:
            exp = "REVIEW"
            scen = "ACCOUNT-DELETED (" + scen + ")"
        acct = messy(u["sam"])
        review.append(dict(CampaignName="Q4-2026 Manager Certification", IdentityName=u["name"],
                           AccountName=acct, Application="Active Directory", Entitlement=g,
                           Decision=decision, Reviewer=f"mgr_{u['dept'].lower()}", DecisionDate="2026-11-20"))
        key.append(dict(AccountName=acct, sAMAccountName=u["sam"], Entitlement=g, Decision=decision,
                        Scenario=scen + (" [disabled acct]" if i in disabled else ""), ExpectedFlag=exp))

# guard: a revoke on group X must not be accidentally re-granted by another item's helper group
for k in key:
    if k["Decision"] == "Revoked" and k["ExpectedFlag"] == "PASS" and "DELETED" not in k["Scenario"]:
        i = next(j for j, u in enumerate(users) if u["sam"] == k["sAMAccountName"])
        helper = INHERIT_VIA.get(k["Entitlement"], (None,))[0]
        if k["Entitlement"] in direct[i] or (helper and helper in direct[i]):
            k["ExpectedFlag"], k["Scenario"] = "FAIL", k["Scenario"] + " -> collision: still granted"

ad_rows = [dict(sAMAccountName=u["sam"], DisplayName=u["name"], Department=u["dept"], AccountType=u["kind"],
                Enabled=str(i not in disabled), MemberOf=";".join(DN(g) for g in sorted(direct[i])),
                ExportDate="2026-12-02")
           for i, u in enumerate(users) if i not in deleted]
# 4 AD accounts never put in the campaign (population completeness noise)
for s in ["contractor01", "temp_audit2", "jdoe_admin", "svc_legacy"]:
    ad_rows.append(dict(sAMAccountName=s, DisplayName=s, Department="Unknown", AccountType="Human",
                        Enabled="True", MemberOf=DN("GG-Domain-Admins-Tier0") + ";" + DN("GG-AllStaff"),
                        ExportDate="2026-12-02"))

all_groups = sorted(set(REVIEWABLE) | set(NOISE) | set(NESTING) | {p for v in NESTING.values() for p in v})
nest_rows = [dict(GroupName=g, DistinguishedName=DN(g), MemberOf=";".join(DN(p) for p in NESTING.get(g, [])))
             for g in all_groups]

pd.DataFrame(review).to_excel(OUT + "Access_Review_Decisions_SailPoint.xlsx", sheet_name="Decisions", index=False)
pd.DataFrame(ad_rows).to_excel(OUT + "AD_Group_Membership_Export.xlsx", sheet_name="AD Export", index=False)
pd.DataFrame(nest_rows).to_excel(OUT + "AD_Group_Nesting_Export.xlsx", sheet_name="Groups", index=False)
kdf = pd.DataFrame(key)
kdf.to_excel(OUT + "Expected_Results_AnswerKey.xlsx", sheet_name="AnswerKey", index=False)

print(f"Accounts: {len(users)} ({len(deleted)} deleted from AD, {len(disabled)} disabled) + 4 AD-only")
print(f"Review lines: {len(review)}")
print(kdf.groupby("ExpectedFlag").size().to_dict())
print(kdf.Scenario.str.replace(r" \[disabled acct\]", "", regex=True).value_counts().to_string())

"""Run the checker on the sample set and score its flags against the answer key, per scenario."""
import subprocess, sys
import pandas as pd

D = "sample_data/"
OUT = "Remediation_Check_Q4-2026.xlsx"
cmd = [sys.executable, "remediation_check.py", "--review", D + "Access_Review_Decisions_SailPoint.xlsx",
       "--ad", D + "AD_Group_Membership_Export.xlsx", "--ad-nesting", D + "AD_Group_Nesting_Export.xlsx", "--out", OUT]
subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)

res = pd.read_excel(OUT, sheet_name="Full Reconciliation", dtype=str)
key = pd.read_excel(D + "Expected_Results_AnswerKey.xlsx", dtype=str)
res["k"] = res["Normalized User"] + "|" + res["Normalized Entitlement"].str.lower()
key["k"] = key["sAMAccountName"].str.lower() + "|" + key["Entitlement"].str.lower()
m = key.merge(res[["k", "Flag", "Remediation Status", "Nesting Path"]], on="k", how="left")
m["Scenario"] = m["Scenario"].str.replace(r" \[disabled acct\]", "", regex=True)
m["OK"] = m["Flag"] == m["ExpectedFlag"]

report = m.groupby("Scenario").agg(Lines=("OK", "size"), Correct=("OK", "sum"),
                                   Expected=("ExpectedFlag", "first")).reset_index()
print(report.to_string(index=False))
bad = m[~m["OK"]]
print(f"\nTOTAL: {int(m.OK.sum())}/{len(m)} correct")
if len(bad):
    print(bad[["AccountName", "Entitlement", "Scenario", "ExpectedFlag", "Flag", "Remediation Status"]].to_string())
    sys.exit(1)

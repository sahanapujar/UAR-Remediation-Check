"""
Drag-and-drop UI for the SOX access-review remediation check.
Run:  streamlit run app.py      (opens in your browser; files are processed locally)
"""
import argparse, tempfile, os, io, contextlib
from datetime import datetime
import pandas as pd
import streamlit as st
import remediation_check as rc

st.set_page_config(page_title="UAR Remediation Check", layout="wide")
st.title("UAR Remediation Check")
st.caption("Checks every revoke from the access review against the AD export and flags anything still present, "
           "including access inherited through nested groups. Files are processed on this machine only.")

c1, c2, c3 = st.columns(3)
review_f = c1.file_uploader("1. Review decisions (SailPoint / cert export)", type=["xlsx", "xls", "csv"])
ad_f = c2.file_uploader("2. AD group membership export", type=["xlsx", "xls", "csv"])
nest_f = c3.file_uploader("3. AD group nesting export (optional)", type=["xlsx", "xls", "csv"],
                          help="Group + its MemberOf. Without it, only direct membership is checked.")

with st.expander("Column overrides (only if auto-detect picks the wrong column)"):
    o1, o2 = st.columns(2)
    ov = dict(review_user=o1.text_input("Review: user column"), review_ent=o1.text_input("Review: entitlement column"),
              review_decision=o1.text_input("Review: decision column"), ad_user=o2.text_input("AD: user column"),
              ad_groups=o2.text_input("AD: groups / MemberOf column"))

if st.button("Run check", type="primary", disabled=not (review_f and ad_f)):
    with tempfile.TemporaryDirectory() as tmp:
        def save(f):
            p = os.path.join(tmp, f.name)
            with open(p, "wb") as h:
                h.write(f.getbuffer())
            return p
        out = os.path.join(tmp, f"Remediation_Check_{datetime.now():%Y%m%d_%H%M}.xlsx")
        args = argparse.Namespace(
            review=save(review_f), ad=save(ad_f), ad_nesting=save(nest_f) if nest_f else None, out=out,
            review_sheet=None, ad_sheet=None, ad_nesting_sheet=None, nest_group=None, nest_memberof=None,
            **{k: (v.strip() or None) for k, v in ov.items()})
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                rc.run(args)
        except SystemExit as e:
            st.error(f"Could not run: {e}")
            st.stop()
        summary = pd.read_excel(out, sheet_name="Summary", dtype=str).fillna("")
        exc = pd.read_excel(out, sheet_name="Exceptions", dtype=str).fillna("")
        full = pd.read_excel(out, sheet_name="Full Reconciliation", dtype=str).fillna("")
        data = open(out, "rb").read()
        st.session_state["result"] = (summary, exc, full, data, os.path.basename(out))

if "result" in st.session_state:
    summary, exc, full, data, name = st.session_state["result"]
    val = dict(zip(summary["Metric"].str.strip(), summary["Value"]))
    verdict = val.get("Control result", "")
    (st.error if verdict == "EXCEPTIONS FOUND" else st.success)(f"Control result: {verdict}")
    if "NOT evaluated" in val.get("Group nesting file", ""):
        st.warning("No nesting file provided: access inherited through nested groups was NOT checked.")

    m = st.columns(5)
    m[0].metric("Revoke decisions", val.get("Revoke decisions", ""))
    m[1].metric("Remediated (PASS)", val.get("Remediated (PASS)", ""))
    m[2].metric("NOT remediated (FAIL)", val.get("NOT remediated (FAIL)", ""))
    m[3].metric("Account not in AD", val.get("Account not in AD (REVIEW)", ""))
    m[4].metric("Remediation rate", val.get("Revoke remediation rate (accounts present in AD)", ""))

    st.download_button("Download full results workbook", data, file_name=name, type="primary",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    color = {"FAIL": "background-color:#F8CBAD", "REVIEW": "background-color:#FFE699", "PASS": "background-color:#C6EFCE"}
    show = ["AccountName", "Entitlement", "Decision", "Account In AD", "AD Account Enabled", "Direct Member",
            "Inherited Via Nesting", "Nesting Path", "Flag", "Remediation Status"]
    t1, t2, t3 = st.tabs([f"Exceptions ({len(exc)})", "Summary", f"Full reconciliation ({len(full)})"])
    with t1:
        flt = st.multiselect("Show flags", ["FAIL", "REVIEW"], default=["FAIL", "REVIEW"])
        view = exc[exc["Flag"].isin(flt)][[c for c in show if c in exc.columns]]
        st.dataframe(view.style.map(lambda v: color.get(v, ""), subset=["Flag"]), use_container_width=True, hide_index=True)
    with t2:
        st.dataframe(summary[summary["Metric"] != ""], use_container_width=True, hide_index=True)
    with t3:
        cols = [c for c in show if c in full.columns]
        st.dataframe(full[cols].style.map(lambda v: color.get(v, ""), subset=["Flag"]), use_container_width=True, hide_index=True)

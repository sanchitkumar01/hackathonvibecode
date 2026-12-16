import html
from pathlib import Path

import pandas as pd
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PyPdfError

import engine

# =====================================================================
# Page setup + styling
# =====================================================================
st.set_page_config(
    page_title="BillBachao AI",
    page_icon="💸",
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    st.markdown(f"<style>{(Path(__file__).parent / 'styles.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
except FileNotFoundError:
    pass  # App runs fine even if CSS file is missing

esc = html.escape

SEV_BADGE = {"high": "URGENT", "medium": "ATTENTION", "low": "REVIEW", "info": "INFO"}

# =====================================================================
# Demo data
# =====================================================================
DEMO_BILL = """MSEDCL - Electricity Bill
Consumer No: 170012345678   Billing Month: Nov 2026
Units Consumed: 412 kWh (Previous month: 268 kWh)
Energy Charges: Rs 3,296.00
Fixed Charges: Rs 180.00
Electricity Duty: Rs 412.00
Fuel Adjustment Charge: Rs 247.00
Total Amount Payable: Rs 4,135.00
Due Date: 05-Dec-2026
"""

DEMO_ITEMS = """Jio Prepaid 299 plan - Rs 299 (monthly)
Airtel Postpaid (secondary number) - Rs 499 (monthly)
Tata Play DTH - Rs 350 (monthly)
Netflix - Rs 649 (auto-renew)
Amazon Prime - Rs 299 (auto-renew)
Hotstar - Rs 299 (auto-renew)
Spotify - Rs 119 (UPI AutoPay)
Cult.fit gym membership - Rs 1,200 (UPI AutoPay)
Google One storage - Rs 130 (UPI AutoPay)
Unknown merchant 'XYZ Digital' - Rs 99 (UPI AutoPay)
"""

# =====================================================================
# Static tips
# =====================================================================
POWER_HABITS = [
    (
        "ac",
        "❄️ Air Conditioner (AC)",
        [
            "Set your AC to **24–26°C** and use **sleep mode or a timer** at night.",
            "Clean the **AC filter every month** (a clogged filter consumes significantly more electricity).",
            "Keep **doors and windows tightly closed** and draw curtains while the AC is running.",
            "Switch off the AC once the room cools down and **use a ceiling fan**; never leave the AC on when stepping out.",
        ],
    ),
    (
        "geyser",
        "🚿 Water Heater / Geyser",
        [
            "Turn on the geyser only **15–20 minutes before bathing** and switch it off immediately afterward.",
            "Use a **timer** or keep the thermostat at a medium setting (avoid overheating water).",
            "Never leave the geyser **switched on overnight or all day**.",
            "Schedule baths **back-to-back** so the geyser does not have to reheat water repeatedly.",
        ],
    ),
    (
        "appl",
        "🧺 Other Household Appliances",
        [
            "Run the washing machine with a **full load**, and use cold water wash cycles whenever possible.",
            "Avoid keeping the **refrigerator door open for long**; let hot food cool down before placing it inside.",
            "Turn off TVs, set-top boxes, chargers, and microwaves **from the main switch** (standby mode still draws power).",
            "Avoid running heavy appliances like water pumps and irons simultaneously; **batch tasks together**.",
            "Replace old incandescent bulbs/tube lights with **LEDs** and turn off lights during daytime.",
        ],
    ),
]

AUTODEBIT_STEPS = [
    "**Make a list first:** Open your UPI app (GPay / PhonePe / Paytm / BHIM) to see all active AutoPay mandates.",
    "**Open AutoPay settings:** Go to Profile or Settings and tap **AutoPay / Mandates / Automatic Payments** (label varies by app).",
    "**Select unknown or unused mandates**, review the details (merchant, amount, frequency), and tap **Cancel / Revoke / Pause**.",
    "**Confirm with your UPI PIN.** Save a screenshot of the cancellation confirmation message or SMS.",
    "**For card or bank-linked auto-debits** (OTT, DTH, insurance), log into the service's website/app and turn off auto-renew under **Subscription or Billing**.",
    "**Check your bank statement/passbook for the last 2–3 months.** If you spot an unrecognized charge, request your bank via app or customer care to **revoke the standing instruction**.",
    "**Verify next month's statement** to confirm the cancelled charge does not recur.",
]


# =====================================================================
# Helpers
# =====================================================================
def card(title: str, body: str, sev: str = "info", delay: int = 0) -> str:
    return (
        f'<div class="card sev-{sev}" style="animation-delay:{delay * 70}ms">'
        f'<div class="head"><span class="title">{esc(title)}</span><span class="badge">{SEV_BADGE[sev]}</span></div>'
        f'<div class="body">{esc(body)}</div></div>'
    )


def render_checks(prefix: str, items: list[str]):
    done = sum(1 for i in range(len(items)) if st.session_state.get(f"{prefix}_{i}"))
    st.progress(done / len(items), text=f"{done}/{len(items)} completed")
    for i, text in enumerate(items):
        st.checkbox(text, key=f"{prefix}_{i}")


def extract_pdf_text(uploaded_file):
    """Extract text from PDF. Returns: (text, warning)."""
    try:
        reader = PdfReader(uploaded_file)
        if reader.is_encrypted and reader.decrypt("") == 0:
            return "", "This PDF is password-protected. Please remove the password and re-upload."
        pages = [(page.extract_text() or "") for page in reader.pages]
    except (PyPdfError, ValueError, OSError):
        return "", "Could not read the PDF. The file may be corrupted or unsupported. Please try another PDF."
    text = "\n".join(pages).strip()
    if not text:
        return "", (
            "No readable text was found in this PDF (it may be a scanned image). "
            "Download the original digital bill, or paste the bill text below."
        )
    return text, None


def build_markdown_report(bill_info, bill_findings, items_res, rows, saving, checklist) -> str:
    """Generate a clean downloadable Markdown summary report."""
    lines = ["# 💸 BillBachao AI — Monthly Savings & Bill Audit Report\n"]

    if bill_info is not None:
        lines.append("## ⚡ Electricity Bill Summary")
        if bill_info.units is not None:
            lines.append(f"- **Units Consumed:** {bill_info.units:.0f} kWh")
        if bill_info.fixed is not None:
            lines.append(f"- **Fixed Charges:** {engine.money(bill_info.fixed)}")
        if bill_info.total is not None:
            lines.append(f"- **Total Payable:** {engine.money(bill_info.total)}")
        lines.append("")

        if bill_findings:
            lines.append("### Key Bill Findings")
            for f in bill_findings:
                lines.append(f"- **[{SEV_BADGE.get(f.severity, 'INFO')}] {f.title}:** {f.detail}")
            lines.append("")

    if items_res is not None and items_res.items:
        lines.append("## 📱 Subscriptions & Recurring Spend")
        lines.append(f"- **Current Monthly Spend:** {engine.money(items_res.current_total)}")
        lines.append(f"- **Optimized Monthly Spend:** {engine.money(items_res.current_total - saving)}")
        lines.append(f"- **Estimated Monthly Savings:** ₹{saving:,.0f} (Approx. ₹{saving * 12:,.0f}/year)\n")

        if rows:
            lines.append("### Recommended Switches & Cancellations")
            for r in rows:
                lines.append(f"- **{r.item}** ({r.action}): {r.reason} → *{r.alternative}*")
            lines.append("")

    if checklist:
        lines.append("## ✅ Priority Action Checklist")
        for when, task in checklist:
            lines.append(f"- [ ] **[{when}]** {task}")
        lines.append("")

    lines.append("---")
    lines.append("*Generated by BillBachao AI — Informational guidance only, not formal financial advice.*")
    return "\n".join(lines)


def load_demo():
    st.session_state["items_text"] = DEMO_ITEMS
    st.session_state["bill_paste"] = DEMO_BILL
    st.session_state["slab_limit"] = 300


def clear_all():
    st.session_state["items_text"] = ""
    st.session_state["bill_paste"] = ""
    st.session_state["slab_limit"] = 0
    st.session_state.pop("result", None)


# =====================================================================
# Hero + Sidebar
# =====================================================================
st.markdown(
    '<div class="hero"><span class="blob b1"></span><span class="blob b2"></span>'
    '<span class="float f1">⚡</span><span class="float f2">📱</span><span class="float f3">💡</span>'
    '<h1>💸 BillBachao <span class="ai">AI</span></h1>'
    "<p>Detect hidden leaks in your electricity bills, mobile recharges, and recurring auto-debits</p>"
    '<div class="chips"><span>⚡ Electricity Bill</span><span>📱 Recharges &amp; DTH</span>'
    "<span>🔁 Auto-Debits</span><span>🔒 100% Private Session</span></div></div>",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="side-title">How to Use</div>', unsafe_allow_html=True)
    for n, t, d in [
        ("1", "Add Your Data", "Upload your electricity bill PDF and paste your monthly recharges/auto-debits (or click Load Demo Data)."),
        ("2", "Run Analysis", "Click Analyze to instantly audit slab jumps, spikes, and duplicate subscriptions."),
        ("3", "Review & Save", "Explore the tabs to switch plans, track your 30-day checklist, and download your report."),
    ]:
        st.markdown(
            f'<div class="step"><div class="num">{n}</div><div><b>{t}</b><br><span>{d}</span></div></div>',
            unsafe_allow_html=True,
        )
    st.divider()
    st.markdown("**⚙️ Audit Settings**")
    spike_pct = st.slider(
        "Unit spike threshold (%)",
        10,
        100,
        25,
        5,
        help="Flag if current units exceed previous month's units by this percentage.",
    )
    expensive_limit = st.slider(
        "High-spend item threshold (₹/month)",
        100,
        2000,
        500,
        50,
        help="Highlight recurring subscriptions or plans costing above this amount.",
    )
    savings_goal = st.number_input(
        "Monthly savings goal (₹)",
        min_value=100,
        max_value=20000,
        value=1500,
        step=100,
        help="Set a monthly target to track how close your optimized plan gets you.",
    )
    st.caption("🔒 Your data is processed locally in this session and never shared externally.")

# =====================================================================
# Input section
# =====================================================================
st.session_state.setdefault("items_text", "")
st.session_state.setdefault("bill_paste", "")
st.session_state.setdefault("slab_limit", 0)

left, right = st.columns(2, gap="large")

with left:
    with st.container(border=True):
        st.markdown("#### ⚡ Electricity Bill")
        bill_file = st.file_uploader("Upload Electricity Bill PDF", type=["pdf"], label_visibility="collapsed")
        slab_limit = st.number_input(
            "Tariff slab limit (units) — optional",
            min_value=0,
            step=10,
            key="slab_limit",
            help="Base tariff slab limit shown on your bill/provider site (0 = unknown). Helps detect slab-jump surcharges.",
        )
        with st.expander("PDF not working? Paste bill text directly"):
            st.text_area("Bill text", key="bill_paste", height=170, label_visibility="collapsed")

with right:
    with st.container(border=True):
        st.markdown("#### 📱 Recharges & Auto-Debits")
        st.text_area(
            "Monthly list",
            key="items_text",
            height=300,
            placeholder="Enter one item per line, for example:\nJio Prepaid - Rs 299\nNetflix - Rs 649 (auto-renew)\nSpotify - Rs 119 (UPI AutoPay)",
            label_visibility="collapsed",
        )

# ---- bill text (PDF > paste) ----
bill_text = ""
if bill_file is not None:
    bill_text, pdf_warning = extract_pdf_text(bill_file)
    if pdf_warning:
        st.warning(pdf_warning)
        bill_text = st.session_state["bill_paste"].strip()  # Fallback to pasted text if PDF fails
    else:
        st.success(f"Bill parsed successfully ✅ ({len(bill_text)} characters)")
else:
    bill_text = st.session_state["bill_paste"].strip()
items_text = st.session_state["items_text"].strip()

has_input = bool(bill_text or items_text)

b1, b2, b3, _ = st.columns([1.3, 1.3, 1, 2.4])
analyze_clicked = b1.button("🔍 Analyze Now", type="primary", disabled=not has_input, width="stretch")
b2.button("🧪 Load Demo Data", on_click=load_demo, width="stretch")
b3.button("🗑️ Clear", on_click=clear_all, width="stretch")
if not has_input:
    st.caption("Upload a bill PDF, paste your recurring expenses, or click Load Demo Data to begin.")

# =====================================================================
# Analyze
# =====================================================================
if analyze_clicked:
    bill_info, bill_findings, bill_missing = (None, [], [])
    if bill_text:
        bill_info, bill_findings, bill_missing = engine.analyze_bill(
            bill_text, slab_limit=float(slab_limit) or None, spike_pct=float(spike_pct)
        )
    else:
        bill_missing.append("**Electricity bill** was not provided, so bill analysis was skipped.")

    items_res = None
    missing = list(bill_missing)
    if items_text:
        items_res = engine.analyze_items(items_text, expensive_limit=float(expensive_limit))
        if not items_res.items:
            missing.append("No **currency amount (₹)** was detected in your list. Include the price on each line.")
        for u in items_res.unparsed:
            missing.append(f"Skipped line because **no amount was found**: _{u}_")
    else:
        missing.append("**Recharges/subscriptions list** was not provided, so recurring spend analysis was skipped.")

    rows = items_res.rows if items_res else []
    checklist = engine.build_checklist(bill_findings, rows, missing, has_items=bool(items_res and items_res.items))

    st.session_state["result_id"] = st.session_state.get("result_id", 0) + 1
    for k in [k for k in st.session_state if str(k).startswith("chk_")]:
        del st.session_state[k]
    st.session_state["result"] = {
        "bill_info": bill_info,
        "bill_findings": bill_findings,
        "items_res": items_res,
        "missing": missing,
        "checklist": checklist,
    }

    saving = engine.default_savings(rows)
    st.toast("Audit report ready! ✅", icon="🎉")
    if saving > 0:
        st.balloons()

# =====================================================================
# Results
# =====================================================================
res = st.session_state.get("result")
if res:
    bill_info = res["bill_info"]
    bill_findings = res["bill_findings"]
    items_res = res["items_res"]
    rows = items_res.rows if items_res else []
    current_saving = engine.default_savings(rows)

    n_high = sum(1 for f in bill_findings if f.severity == "high") + sum(1 for r in rows if r.severity == "high")
    n_med = sum(1 for f in bill_findings if f.severity == "medium") + sum(1 for r in rows if r.severity == "medium")
    n_low = sum(1 for f in bill_findings if f.severity == "low") + sum(1 for r in rows if r.severity == "low")
    st.markdown(
        '<div class="section-title">📋 Your Audit Report</div><div class="pills">'
        f'<span class="pill red">🔴 {n_high} urgent</span>'
        f'<span class="pill amber">🟡 {n_med} needs attention</span>'
        f'<span class="pill cyan">🔵 {n_low} worth reviewing</span>'
        f'<span class="pill green">❓ {len(res["missing"])} missing details</span></div>',
        unsafe_allow_html=True,
    )

    tab1, tab2, tab3 = st.tabs(["📊 Bill & Slab Breakdown", "🔄 Money-Saving Switch Plan", "✅ 30-Day Saving Checklist"])

    # ------------------------------------------------------------ Tab 1
    with tab1:
        if bill_info is None:
            st.info("No electricity bill provided. Upload a PDF or paste bill text above.")
        else:
            m1, m2, m3 = st.columns(3)
            if bill_info.units is not None:
                delta = None
                if bill_info.prev_units:
                    delta = f"{bill_info.units - bill_info.prev_units:+.0f} vs last month"
                m1.metric("Units Consumed", f"{bill_info.units:.0f} kWh", delta=delta, delta_color="inverse")
            else:
                m1.metric("Units Consumed", "Not found")
            m2.metric("Fixed Charges", engine.money(bill_info.fixed) if bill_info.fixed is not None else "Not found")
            m3.metric("Total Bill", engine.money(bill_info.total) if bill_info.total is not None else "Not found")

            parts = {
                "Energy": bill_info.energy,
                "Fixed": bill_info.fixed,
                "Duty": bill_info.duty,
                "Fuel Adj.": bill_info.fuel,
            }
            parts = {k: v for k, v in parts.items() if v is not None}
            if len(parts) >= 2:
                st.markdown('<div class="section-title">💰 Where Did Your Bill Money Go?</div>', unsafe_allow_html=True)
                st.bar_chart(pd.DataFrame({"₹": parts}), color="#7c5cff", height=240)

            st.markdown('<div class="section-title">🔎 Bill Findings</div>', unsafe_allow_html=True)
            if bill_findings:
                st.markdown(
                    "".join(card(f.title, f.detail, f.severity, i) for i, f in enumerate(bill_findings)),
                    unsafe_allow_html=True,
                )
            else:
                st.info("No major anomalies detected in the bill. Check 'Missing Details' below if any fields were skipped.")

    # ------------------------------------------------------------ Tab 2
    with tab2:
        if items_res is None or not items_res.items:
            st.info("No valid recharges or subscriptions with amounts were found.")
        else:
            metrics_box = st.container(border=True)  # Populated dynamically after table edits

            if not rows:
                with metrics_box:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Current Monthly Spend", engine.money(items_res.current_total))
                    c2.metric("Optimized Spend", engine.money(items_res.current_total))
                    c3.metric("Total Monthly Savings (₹)", "₹0")
                st.success("🎉 No unnecessary or overpriced recurring expenses detected in your list.")
            else:
                st.markdown(
                    "**Interactive Simulator:** Toggle `Apply?` or enter your operator's actual plan price in `New Cost (₹)` "
                    "to see your updated savings immediately."
                )
                table = pd.DataFrame(
                    [
                        {
                            "Apply?": r.apply,
                            "Item": r.item,
                            "Action": r.action,
                            "Current Cost (₹)": r.current,
                            "New Cost (₹)": r.new,
                            "Cheaper Alternative / Merge Plan": r.alternative,
                            "Watch Out For": r.note,
                        }
                        for r in rows
                    ]
                )
                edited = st.data_editor(
                    table,
                    key=f"switch_editor_{st.session_state.get('result_id', 0)}",
                    hide_index=True,
                    width="stretch",
                    disabled=["Item", "Action", "Cheaper Alternative / Merge Plan", "Current Cost (₹)", "Watch Out For"],
                    column_config={
                        "Apply?": st.column_config.CheckboxColumn(width="small"),
                        "Current Cost (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "New Cost (₹)": st.column_config.NumberColumn(
                            min_value=0, format="₹%.0f", help="Blank = unknown yet. Enter actual plan price to calculate."
                        ),
                    },
                )

                usable = edited[edited["Apply?"] & edited["Current Cost (₹)"].notna() & edited["New Cost (₹)"].notna()]
                saving = float((usable["Current Cost (₹)"] - usable["New Cost (₹)"]).sum())
                current_saving = saving
                optimized = items_res.current_total - saving

                with metrics_box:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Current Monthly Spend", engine.money(items_res.current_total))
                    c2.metric(
                        "Optimized Spend",
                        engine.money(optimized),
                        delta=f"-₹{saving:,.0f}" if saving else None,
                        delta_color="inverse",
                    )
                    c3.metric("Total Monthly Savings (₹)", f"₹{saving:,.0f}")

                    goal_pct = min(saving / savings_goal, 1.0) if savings_goal > 0 else 1.0
                    st.progress(
                        goal_pct,
                        text=f"Monthly Savings Goal Progress: ₹{saving:,.0f} / ₹{savings_goal:,.0f} ({goal_pct * 100:.0f}%)",
                    )

                if saving > 0:
                    st.success(f"**Estimated Annual Savings: ₹{saving * 12:,.0f}/year** (Monthly savings × 12) 🎯")
                pending = edited[edited["Apply?"] & edited["New Cost (₹)"].isna()]
                if len(pending):
                    st.warning(
                        "These items are checked for Apply, but `New Cost (₹)` is blank so they aren't included in total savings yet: "
                        + ", ".join(f"**{x}**" for x in pending["Item"])
                    )

                st.markdown('<div class="section-title">🔎 Why Were These Flagged?</div>', unsafe_allow_html=True)
                st.markdown(
                    "".join(
                        card(f"{r.item}  ·  {r.category}", f"{r.reason} → {r.alternative}.", r.severity, i)
                        for i, r in enumerate(rows)
                    ),
                    unsafe_allow_html=True,
                )

    # ------------------------------------------------------------ Tab 3
    with tab3:
        st.markdown('<div class="section-title">🎯 Personalized Action Checklist</div>', unsafe_allow_html=True)
        checklist = res["checklist"]
        done = sum(1 for i in range(len(checklist)) if st.session_state.get(f"chk_{i}"))
        st.progress(done / len(checklist), text=f"{done}/{len(checklist)} tasks completed")
        current_when = None
        for i, (when, task) in enumerate(checklist):
            if when != current_when:
                current_when = when
                st.markdown(f"**🗓️ {when}**")
            st.checkbox(task, key=f"chk_{i}")

        st.markdown('<div class="section-title">🧮 Quick Appliance Cutback Estimator</div>', unsafe_allow_html=True)
        with st.container(border=True):
            st.caption("Estimate extra monthly bill savings by reducing daily AC & Geyser runtime:")
            ec1, ec2, ec3 = st.columns(3)
            ac_hrs = ec1.slider("Cut AC usage (hrs/day)", 0.0, 6.0, 1.5, 0.5)
            geyser_mins = ec2.slider("Cut Geyser usage (mins/day)", 0, 60, 15, 5)
            unit_rate = ec3.number_input("Avg. electricity rate (₹/unit)", min_value=1.0, max_value=20.0, value=8.0, step=0.5)
            est_units_saved = (ac_hrs * 1.5 * 30) + ((geyser_mins / 60.0) * 2.0 * 30)
            est_rs_saved = est_units_saved * unit_rate
            st.info(
                f"Cutting **{ac_hrs:.1f} hrs/day** of AC and **{geyser_mins} mins/day** of Geyser saves roughly "
                f"**{est_units_saved:.0f} units/month** (~**₹{est_rs_saved:,.0f}/month**)."
            )

        st.markdown('<div class="section-title">⚡ Daily Habits to Lower Electricity Units</div>', unsafe_allow_html=True)
        if any(f.kind in ("spike", "slab") and f.severity in ("high", "medium") for f in bill_findings):
            st.warning("Your bill shows a unit spike or slab jump—start with the AC and Geyser habits first.")
        st.caption("General energy-saving best practices. Actual savings depend on household usage and local tariff slabs.")
        for key, title, habits in POWER_HABITS:
            with st.expander(title, expanded=(key == "ac")):
                render_checks(f"hab_{key}", habits)

        st.markdown('<div class="section-title">🛑 How to Cancel UPI / Bank Auto-Debits</div>', unsafe_allow_html=True)
        flagged = [r.item for r in rows if r.action == "Cancel" and r.severity in ("high", "medium")]
        if flagged:
            st.warning("Review and cancel these flagged auto-debits first: " + ", ".join(f"**{x}**" for x in flagged))
        st.caption("Menu names may vary slightly across apps, but the cancellation flow is nearly identical.")
        render_checks("ad", AUTODEBIT_STEPS)

    # ------------------------------------------------------------ Download Report
    report_md = build_markdown_report(bill_info, bill_findings, items_res, rows, current_saving, checklist)
    st.download_button(
        label="📥 Download Full Savings Report (.md)",
        data=report_md,
        file_name="BillBachao_Savings_Report.md",
        mime="text/markdown",
    )

    # ------------------------------------------------------------ Missing
    if res["missing"]:
        with st.expander("❓ Missing Details (Not Guessed by App)", expanded=True):
            for m in res["missing"]:
                st.markdown(f"- {m}")

st.markdown('<div class="footer">💸 BillBachao AI · Informational guidance only, not formal financial advice.</div>', unsafe_allow_html=True)

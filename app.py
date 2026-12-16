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
    pass  # CSS na mile to bhi app chalegi

esc = html.escape

SEV_BADGE = {"high": "ZAROORI", "medium": "DHYAN DEIN", "low": "CHECK KAREIN", "info": "JAANKARI"}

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

DEMO_ITEMS = """Jio Prepaid 299 plan - Rs 299 (har mahine)
Airtel Postpaid (dusra number) - Rs 499 (har mahine)
Tata Play DTH - Rs 350 (har mahine)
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
        "❄️ AC",
        [
            "AC ko **24–26°C** par chalayein aur raat ke liye **sleep mode ya timer** lagayein.",
            "Har **mahine AC ka filter saaf karein** (gande filter se AC zyada bijli khaata hai).",
            "AC chalate waqt **darwaze-khidkiyan band** rakhein aur kamre ka parda kheench dein.",
            "Kamra thanda hote hi **AC band karke pankha chalayein**; bahar jaate waqt AC on na chhodein.",
        ],
    ),
    (
        "geyser",
        "🚿 Geyser",
        [
            "Geyser sirf **nahane se 15–20 minute pehle** on karein aur nahane ke baad turant off.",
            "Geyser me **timer lagayein** ya thermostat medium par rakhein (bahut zyada garam ki zarurat nahi).",
            "Geyser ko **raat bhar ya poore din on na chhodein**.",
            "Sab log **ek ke baad ek nahayein** taaki geyser baar baar on na ho.",
        ],
    ),
    (
        "appl",
        "🧺 Doosre appliances",
        [
            "Washing machine **poore load** ke saath chalayein, aur ho sake to thande paani se kapde dhoyein.",
            "Fridge ka **darwaza zyada der khula na rakhein**; garam khana thanda hone ke baad hi andar rakhein.",
            "TV, set-top box, charger aur microwave **switch se band karein** (standby me bhi bijli lagti hai).",
            "Pani ki motor aur iron jaise bhaari appliances ek saath na chalayein; **kaam ek baar me nipta lein**.",
            "Purane bulb/tubelight ki jagah **LED** lagayein aur din me kamre ki roshni band rakhein.",
        ],
    ),
]

AUTODEBIT_STEPS = [
    "**Pehle list banayein:** UPI app (GPay/PhonePe/Paytm/BHIM) kholkar dekhein kaun-kaun se AutoPay/mandate chal rahe hain.",
    "**UPI app me AutoPay kholein:** Profile ya Settings me jaakar **AutoPay / Mandates / Automatic Payments** (naam app ke hisaab se alag hota hai) par tap karein.",
    "**Unknown ya bekaar mandate chunein**, uski details (merchant, rakam, kitne din me) dekhein aur **Cancel / Revoke / Pause** dabayein.",
    "**UPI PIN daalkar confirm karein.** Cancel hone ka message ya SMS aana chahiye, use screenshot me save kar lein.",
    "**Card ya bank se jude auto-debit** (OTT, DTH, insurance) ke liye us service ki website/app me **Subscription ya Billing** section me jaakar auto-renew band karein.",
    "**Bank statement/passbook me pichhle 2–3 mahine ki entries dekhein.** Jo charge samajh na aaye, bank ke app me ya customer care par **mandate/standing instruction band karne ko kahein**.",
    "**Agle mahine ki statement phir check karein** ki wahi charge dobara to nahi kata.",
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
    st.progress(done / len(items), text=f"{done}/{len(items)} poore")
    for i, text in enumerate(items):
        st.checkbox(text, key=f"{prefix}_{i}")


def extract_pdf_text(uploaded_file):
    """PDF se text. Return: (text, warning)."""
    try:
        reader = PdfReader(uploaded_file)
        if reader.is_encrypted and reader.decrypt("") == 0:
            return "", "Ye PDF password-protected hai. Password hata kar dobara upload karein."
        pages = [(page.extract_text() or "") for page in reader.pages]
    except (PyPdfError, ValueError, OSError):
        return "", "PDF padhi nahi ja saki. File kharab ya unsupported lag rahi hai. Doosri PDF try karein."
    text = "\n".join(pages).strip()
    if not text:
        return "", (
            "PDF me koi readable text nahi mila (scanned image wali PDF ho sakti hai). "
            "Original digital bill download karein, ya neeche 'Text paste karein' me bill ka text daalein."
        )
    return text, None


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
    "<p>Ghar ke bijli bill, recharges aur hidden auto-debits ke extra kharch pakdein</p>"
    '<div class="chips"><span>⚡ Bijli bill</span><span>📱 Recharges &amp; DTH</span>'
    "<span>🔁 Auto-debits</span><span>🔒 Data kahin share nahi hota</span></div></div>",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="side-title">How to Use</div>', unsafe_allow_html=True)
    for n, t, d in [
        ("1", "Data daalein", "Bijli bill PDF upload karein aur recharges/auto-debits ki list paste karein (ya Demo Data load karein)."),
        ("2", "Analyze dabayein", "Ek click me bill aur list ki jaanch ho jayegi."),
        ("3", "Bachat dekhein", "Tabs me extra kharch dekhein, plan switch karein aur 30-din ka checklist tick karein."),
    ]:
        st.markdown(
            f'<div class="step"><div class="num">{n}</div><div><b>{t}</b><br><span>{d}</span></div></div>',
            unsafe_allow_html=True,
        )
    st.divider()
    st.markdown("**⚙️ Settings**")
    spike_pct = st.slider("Unit spike kab maane (%)", 10, 100, 25, 5, help="Pichhle mahine se itne % zyada units ho to flag hoga.")
    expensive_limit = st.slider("Mehenga item kab maane (₹/mahina)", 100, 2000, 500, 50, help="Isse upar ke har item par dhyan dilaya jayega.")
    st.caption("🔒 Koi AI ya third-party API use nahi hoti. Aapka data sirf is session me process hota hai.")

# =====================================================================
# Input section
# =====================================================================
st.session_state.setdefault("items_text", "")
st.session_state.setdefault("bill_paste", "")
st.session_state.setdefault("slab_limit", 0)

left, right = st.columns(2, gap="large")

with left:
    with st.container(border=True):
        st.markdown("#### ⚡ Bijli Bill")
        bill_file = st.file_uploader("Bijli bill ki PDF", type=["pdf"], label_visibility="collapsed")
        slab_limit = st.number_input(
            "Slab ki limit (units) — optional",
            min_value=0,
            step=10,
            key="slab_limit",
            help="Bill/company website par dikhne wali pehli slab ki limit. 0 = pata nahi. Isse slab jump check hota hai.",
        )
        with st.expander("PDF nahi chal rahi? Bill ka text paste karein"):
            st.text_area("Bill text", key="bill_paste", height=170, label_visibility="collapsed")

with right:
    with st.container(border=True):
        st.markdown("#### 📱 Recharges & Auto-debits")
        st.text_area(
            "Mahine ki list",
            key="items_text",
            height=300,
            placeholder="Har line me ek item likhein, jaise:\nJio Prepaid - Rs 299\nNetflix - Rs 649 (auto-renew)\nSpotify - Rs 119 (UPI AutoPay)",
            label_visibility="collapsed",
        )

# ---- bill text (PDF > paste) ----
bill_text = ""
if bill_file is not None:
    bill_text, pdf_warning = extract_pdf_text(bill_file)
    if pdf_warning:
        st.warning(pdf_warning)
        bill_text = st.session_state["bill_paste"].strip()  # PDF fail ho to paste wala try karein
    else:
        st.success(f"Bill padh liya gaya ✅ ({len(bill_text)} characters)")
else:
    bill_text = st.session_state["bill_paste"].strip()
items_text = st.session_state["items_text"].strip()

has_input = bool(bill_text or items_text)

b1, b2, b3, _ = st.columns([1.3, 1.3, 1, 2.4])
analyze_clicked = b1.button("🔍 Analyze karein", type="primary", disabled=not has_input, width="stretch")
b2.button("🧪 Load Demo Data", on_click=load_demo, width="stretch")
b3.button("🗑️ Clear", on_click=clear_all, width="stretch")
if not has_input:
    st.caption("Bill PDF upload karein, list paste karein, ya demo data load karein.")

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
        bill_missing.append("**Bijli bill** nahi diya gaya, isliye bill ka analysis nahi hua.")

    items_res = None
    missing = list(bill_missing)
    if items_text:
        items_res = engine.analyze_items(items_text, expensive_limit=float(expensive_limit))
        if not items_res.items:
            missing.append("List me koi **rakam (₹)** nahi mili. Har line me item ke saath amount likhein.")
        for u in items_res.unparsed:
            missing.append(f"Is line me **rakam nahi mili**, isliye gini nahi gayi: _{u}_")
    else:
        missing.append("**Recharges/subscriptions ki list** nahi di gayi, isliye us hisse ka analysis nahi hua.")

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
    st.toast("Analysis taiyar hai! ✅", icon="🎉")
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

    n_high = sum(1 for f in bill_findings if f.severity == "high") + sum(1 for r in rows if r.severity == "high")
    n_med = sum(1 for f in bill_findings if f.severity == "medium") + sum(1 for r in rows if r.severity == "medium")
    n_low = sum(1 for f in bill_findings if f.severity == "low") + sum(1 for r in rows if r.severity == "low")
    st.markdown(
        '<div class="section-title">📋 Aapki Report</div><div class="pills">'
        f'<span class="pill red">🔴 {n_high} zaroori</span>'
        f'<span class="pill amber">🟡 {n_med} dhyan dene layak</span>'
        f'<span class="pill cyan">🔵 {n_low} check karne layak</span>'
        f'<span class="pill green">❓ {len(res["missing"])} details missing</span></div>',
        unsafe_allow_html=True,
    )

    tab1, tab2, tab3 = st.tabs(["📊 Bill & Slab Breakdown", "🔄 Money-Saving Switch Plan", "✅ 30-Day Saving Checklist"])

    # ------------------------------------------------------------ Tab 1
    with tab1:
        if bill_info is None:
            st.info("Bijli bill nahi diya gaya. Upar PDF upload karein ya text paste karein.")
        else:
            m1, m2, m3 = st.columns(3)
            if bill_info.units is not None:
                delta = None
                if bill_info.prev_units:
                    delta = f"{bill_info.units - bill_info.prev_units:+.0f} vs pichhla mahina"
                m1.metric("Is mahine ke units", f"{bill_info.units:.0f}", delta=delta, delta_color="inverse")
            else:
                m1.metric("Is mahine ke units", "nahi mila")
            m2.metric("Fixed charges", engine.money(bill_info.fixed) if bill_info.fixed is not None else "nahi mila")
            m3.metric("Total bill", engine.money(bill_info.total) if bill_info.total is not None else "nahi mila")

            parts = {
                "Energy": bill_info.energy,
                "Fixed": bill_info.fixed,
                "Duty": bill_info.duty,
                "Fuel adj.": bill_info.fuel,
            }
            parts = {k: v for k, v in parts.items() if v is not None}
            if len(parts) >= 2:
                st.markdown('<div class="section-title">💰 Bill kahan kaa kitna?</div>', unsafe_allow_html=True)
                st.bar_chart(pd.DataFrame({"₹": parts}), color="#7c5cff", height=240)

            st.markdown('<div class="section-title">🔎 Findings</div>', unsafe_allow_html=True)
            if bill_findings:
                st.markdown(
                    "".join(card(f.title, f.detail, f.severity, i) for i, f in enumerate(bill_findings)),
                    unsafe_allow_html=True,
                )
            else:
                st.info("Bill se koi finding nahi nikli. Neeche 'details missing' dekhein.")

    # ------------------------------------------------------------ Tab 2
    with tab2:
        if items_res is None or not items_res.items:
            st.info("Recharges/subscriptions ki list nahi mili ya usme rakam nahi thi.")
        else:
            metrics_box = st.container(border=True)  # table ke baad bharenge

            if not rows:
                with metrics_box:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Current Monthly Spend", engine.money(items_res.current_total))
                    c2.metric("Optimized Spend", engine.money(items_res.current_total))
                    c3.metric("Total Monthly Savings (₹)", "₹0")
                st.success("🎉 Aapki list me koi bada extra kharch nahi mila.")
            else:
                st.markdown(
                    "**Table edit kar sakte hain:** `Apply?` tick lagayein/hatayein, ya `Naya kharch` me apne operator ki "
                    "asli keemat daalein. Upar ke numbers turant badal jayenge."
                )
                table = pd.DataFrame(
                    [
                        {
                            "Apply?": r.apply,
                            "Item": r.item,
                            "Action": r.action,
                            "Abhi ka kharch (₹)": r.current,
                            "Naya kharch (₹)": r.new,
                            "Sasta alternative / merge plan": r.alternative,
                            "Dhyan rakhein": r.note,
                        }
                        for r in rows
                    ]
                )
                edited = st.data_editor(
                    table,
                    key=f"switch_editor_{st.session_state.get('result_id', 0)}",
                    hide_index=True,
                    width="stretch",
                    disabled=["Item", "Action", "Sasta alternative / merge plan", "Abhi ka kharch (₹)", "Dhyan rakhein"],
                    column_config={
                        "Apply?": st.column_config.CheckboxColumn(width="small"),
                        "Abhi ka kharch (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "Naya kharch (₹)": st.column_config.NumberColumn(
                            min_value=0, format="₹%.0f", help="Khaali = abhi pata nahi. Asli keemat khud bharein."
                        ),
                    },
                )

                usable = edited[edited["Apply?"] & edited["Abhi ka kharch (₹)"].notna() & edited["Naya kharch (₹)"].notna()]
                saving = float((usable["Abhi ka kharch (₹)"] - usable["Naya kharch (₹)"]).sum())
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

                if saving > 0:
                    st.success(f"**Saal bhar me lagbhag ₹{saving * 12:,.0f} bachat** (mahine ki bachat × 12) 🎯")
                pending = edited[edited["Apply?"] & edited["Naya kharch (₹)"].isna()]
                if len(pending):
                    st.warning(
                        "In items par Apply hai par `Naya kharch` khaali hai, isliye bachat me count nahi hue: "
                        + ", ".join(f"**{x}**" for x in pending["Item"])
                    )

                st.markdown('<div class="section-title">🔎 Kyu flag hue?</div>', unsafe_allow_html=True)
                st.markdown(
                    "".join(
                        card(f"{r.item}  ·  {r.category}", f"{r.reason} → {r.alternative}.", r.severity, i)
                        for i, r in enumerate(rows)
                    ),
                    unsafe_allow_html=True,
                )

    # ------------------------------------------------------------ Tab 3
    with tab3:
        st.markdown('<div class="section-title">🎯 Aapke liye khaas kaam</div>', unsafe_allow_html=True)
        checklist = res["checklist"]
        done = sum(1 for i in range(len(checklist)) if st.session_state.get(f"chk_{i}"))
        st.progress(done / len(checklist), text=f"{done}/{len(checklist)} kaam poore")
        current_when = None
        for i, (when, task) in enumerate(checklist):
            if when != current_when:
                current_when = when
                st.markdown(f"**🗓️ {when}**")
            st.checkbox(task, key=f"chk_{i}")

        st.markdown('<div class="section-title">⚡ Bijli units kam karne ke ghar ke habits</div>', unsafe_allow_html=True)
        if any(f.kind in ("spike", "slab") and f.severity in ("high", "medium") for f in bill_findings):
            st.warning("Aapke bill me unit spike ya slab ka issue mila hai, isliye AC/geyser wale habits sabse pehle shuru karein.")
        st.caption("Ye aam suggestions hain. Bachat kitni hogi ye aapke ghar ke use par nirbhar karta hai.")
        for key, title, habits in POWER_HABITS:
            with st.expander(title, expanded=(key == "ac")):
                render_checks(f"hab_{key}", habits)

        st.markdown('<div class="section-title">🛑 UPI / bank auto-debit band karne ke steps</div>', unsafe_allow_html=True)
        flagged = [r.item for r in rows if r.action == "Cancel" and r.severity in ("high", "medium")]
        if flagged:
            st.warning("Aapki list me ye auto-debits check karne layak hain: " + ", ".join(f"**{x}**" for x in flagged))
        st.caption("Menu ke naam har app me thode alag ho sakte hain, par raasta lagbhag yahi hota hai.")
        render_checks("ad", AUTODEBIT_STEPS)

    # ------------------------------------------------------------ Missing
    if res["missing"]:
        with st.expander("❓ Ye details nahi mili (app ne guess nahi kiya)", expanded=True):
            for m in res["missing"]:
                st.markdown(f"- {m}")

st.markdown('<div class="footer">💸 BillBachao AI · Ye sirf jaankari aur salah hai, financial advice nahi.</div>', unsafe_allow_html=True)

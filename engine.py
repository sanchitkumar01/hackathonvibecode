"""BillBachao AI - rule-based analysis engine.

Koi AI ya external API nahi. Sab kuch regex + simple rules se hota hai.
Principle: jo detail input me nahi hai, usse guess nahi karte, `missing` me batate hain.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

# =====================================================================
# Helpers
# =====================================================================
_NUM = r"(\d[\d,]*(?:\.\d+)?)"


def _to_float(s: str) -> Optional[float]:
    try:
        return float(s.replace(",", "").rstrip("."))
    except ValueError:
        return None


def _find(patterns: list[str], text: str) -> Optional[float]:
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            v = _to_float(m.group(1))
            if v is not None:
                return v
    return None


def money(v: Optional[float]) -> str:
    return "—" if v is None else f"₹{v:,.0f}"


# =====================================================================
# 1) Bijli bill
# =====================================================================
@dataclass
class BillInfo:
    units: Optional[float] = None
    prev_units: Optional[float] = None
    energy: Optional[float] = None
    fixed: Optional[float] = None
    duty: Optional[float] = None
    fuel: Optional[float] = None
    total: Optional[float] = None


@dataclass
class Finding:
    kind: str  # spike | fixed | slab | fuel | rate | trend
    severity: str  # high | medium | low | info
    title: str
    detail: str


def extract_bill(text: str) -> BillInfo:
    gap = r"[^\d\n]{0,20}"
    return BillInfo(
        units=_find(
            [
                rf"units?\s*consumed{gap}{_NUM}",
                rf"total\s*units{gap}{_NUM}",
                rf"consumption{gap}{_NUM}",
            ],
            text,
        ),
        prev_units=_find(
            [
                rf"(?:previous|prev\.?|last)\s+(?:month|period|bill)(?:'s)?\s*(?:units?|consumption)?[^\d\n]{{0,12}}{_NUM}"
            ],
            text,
        ),
        energy=_find([rf"energy\s*charges?{gap}{_NUM}"], text),
        fixed=_find([rf"(?:fixed|demand)\s*charges?{gap}{_NUM}"], text),
        duty=_find([rf"electricity\s*duty{gap}{_NUM}"], text),
        fuel=_find([rf"fuel\s*adjustment(?:\s*charges?)?{gap}{_NUM}", rf"\bFAC\b{gap}{_NUM}"], text),
        total=_find(
            [
                rf"(?:total\s*amount\s*payable|net\s*(?:amount\s*)?payable|amount\s*payable|total\s*(?:bill\s*)?amount(?:\s*due)?){gap}{_NUM}"
            ],
            text,
        ),
    )


def analyze_bill(
    text: str, slab_limit: Optional[float] = None, spike_pct: float = 25.0
) -> tuple[BillInfo, list[Finding], list[str]]:
    info = extract_bill(text)
    findings: list[Finding] = []
    missing: list[str] = []

    # ---- Unit spike / trend ----
    if info.units is None:
        missing.append("Bill me is mahine ke **units** nahi mile, isliye unit spike check nahi ho saka.")
    elif not info.prev_units:
        missing.append("**Pichhle mahine ke units** bill me nahi mile, isliye spike check nahi ho saka.")
    else:
        diff = info.units - info.prev_units
        pct = diff / info.prev_units * 100
        if pct >= spike_pct:
            findings.append(
                Finding(
                    "spike",
                    "high" if pct >= 2 * spike_pct else "medium",
                    f"Units {pct:.0f}% badh gaye",
                    f"Pichhle mahine {info.prev_units:.0f} unit the, is mahine {info.units:.0f} unit ({diff:+.0f}). "
                    "AC, geyser jaise zyada bijli khane wale appliances ka use badhne se aisa ho sakta hai. "
                    "Neeche 'Bijli units kam karne ke habits' dekhein.",
                )
            )
        elif pct <= -spike_pct:
            findings.append(
                Finding("trend", "info", f"Units {abs(pct):.0f}% kam hue", f"{info.prev_units:.0f} se {info.units:.0f} unit. Badhiya!")
            )
        else:
            findings.append(
                Finding(
                    "trend",
                    "info",
                    "Units lagbhag stable",
                    f"Pichhle mahine {info.prev_units:.0f}, is mahine {info.units:.0f} unit ({pct:+.0f}%). "
                    f"Aapki set ki spike limit {spike_pct:.0f}% hai.",
                )
            )

    # ---- Fixed charges ----
    if info.fixed is None:
        missing.append("Bill me **fixed charges** ki line nahi mili.")
    else:
        share = f" (total bill ka lagbhag {info.fixed / info.total * 100:.0f}%)" if info.total else ""
        findings.append(
            Finding(
                "fixed",
                "low",
                f"Fixed charges {money(info.fixed)}",
                f"Ye charge{share} units kam karne se nahi ghatta. Agar sanctioned load zyada hai to "
                "bijli company se load check/kam karwane ke baare me puchh sakte hain.",
            )
        )

    # ---- Fuel adjustment ----
    if info.fuel is not None:
        findings.append(
            Finding(
                "fuel",
                "low",
                f"Fuel adjustment charge {money(info.fuel)}",
                "Ye tariff se juda extra charge hai. Bill ke peeche ya company ki website par iska rate dekh lein.",
            )
        )

    # ---- Effective rate (sirf bill ke numbers se) ----
    if info.total and info.units:
        findings.append(
            Finding(
                "rate",
                "info",
                f"Effective rate ≈ ₹{info.total / info.units:.2f} per unit",
                "Total bill ÷ units. Isme fixed charges, duty aur slab ka asar shamil hai.",
            )
        )

    # ---- Slab jump ----
    if not slab_limit:
        missing.append(
            "**Slab ki limit** nahi di gayi, isliye slab jump check nahi hua. "
            "Bill ya company ki website se slab dekhkar upar ke box me daalein."
        )
    elif info.units is not None:
        over = info.units - slab_limit
        if over > 0:
            findings.append(
                Finding(
                    "slab",
                    "high",
                    f"Slab limit se {over:.0f} unit upar",
                    f"Aapne {info.units:.0f} unit use kiye jabki slab limit {slab_limit:.0f} hai. "
                    "Aam taur par limit ke upar ke units agle (mehenge) slab me lagte hain. "
                    f"Agle mahine {over:.0f} unit kam karne ka target rakhein.",
                )
            )
        elif info.units >= 0.9 * slab_limit:
            findings.append(
                Finding(
                    "slab",
                    "medium",
                    "Slab limit ke bahut kareeb",
                    f"{info.units:.0f} unit use hue, limit {slab_limit:.0f} hai (sirf {-over:.0f} unit baaki). "
                    "Thoda aur use slab jump kara sakta hai.",
                )
            )
        else:
            findings.append(
                Finding("slab", "info", "Slab limit ke andar", f"{info.units:.0f} unit, limit {slab_limit:.0f}. Sab theek.")
            )

    return info, findings, missing


# =====================================================================
# 2) Recharges / subscriptions / auto-debits
# =====================================================================
CATEGORY_LABEL = {
    "mobile": "Mobile",
    "dth": "DTH",
    "broadband": "Broadband",
    "ott_video": "OTT (video)",
    "ott_music": "OTT (music)",
    "cloud": "Cloud storage",
    "fitness": "Gym/Fitness",
    "essential": "Zaroori (insurance/EMI)",
    "other": "Anya",
}

# (category, canonical name, aliases) - order matters: pehla match jeetta hai
SERVICES: list[tuple[str, str, list[str]]] = [
    ("essential", "Essential", ["insurance", "lic", "emi", "sip", "loan", "premium", "mutual fund", "policy", "rent", "school fee"]),
    ("dth", "Tata Play", ["tata play", "tataplay", "tata sky", "tatasky"]),
    ("dth", "Dish TV", ["dish tv", "dishtv", "d2h"]),
    ("dth", "Sun Direct", ["sun direct"]),
    ("dth", "Airtel DTH", ["airtel dth", "airtel digital tv"]),
    ("dth", "DTH", ["dth"]),
    ("broadband", "Broadband", ["broadband", "wifi", "wi-fi", "fibre", "fiber", "jiofiber", "xstream", "act fibernet"]),
    ("ott_video", "Netflix", ["netflix"]),
    ("ott_video", "Amazon Prime", ["amazon prime", "prime video", "prime"]),
    ("ott_video", "Hotstar", ["jiohotstar", "hotstar", "disney"]),
    ("ott_video", "JioCinema", ["jiocinema", "jio cinema"]),
    ("ott_video", "SonyLIV", ["sonyliv", "sony liv"]),
    ("ott_video", "ZEE5", ["zee5", "zee 5"]),
    ("ott_video", "YouTube Premium", ["youtube premium"]),
    ("ott_video", "Apple TV+", ["apple tv"]),
    ("ott_music", "Spotify", ["spotify"]),
    ("ott_music", "Gaana", ["gaana"]),
    ("ott_music", "Wynk", ["wynk"]),
    ("ott_music", "JioSaavn", ["jiosaavn", "saavn"]),
    ("ott_music", "Apple Music", ["apple music"]),
    ("ott_music", "YouTube Music", ["youtube music"]),
    ("cloud", "Google One", ["google one"]),
    ("cloud", "iCloud", ["icloud"]),
    ("cloud", "Dropbox", ["dropbox"]),
    ("cloud", "OneDrive", ["onedrive"]),
    ("fitness", "Gym", ["gym", "cult", "fitness", "yoga"]),
    ("mobile", "Jio", ["jio"]),
    ("mobile", "Airtel", ["airtel"]),
    ("mobile", "Vi", ["vi", "vodafone", "idea"]),
    ("mobile", "BSNL", ["bsnl", "mtnl"]),
    ("mobile", "Mobile", ["recharge", "prepaid", "postpaid", "mobile", "sim"]),
]

_AMOUNT_RS = re.compile(r"(?:₹|rs\.?|inr)\s*" + _NUM, re.I)
_ANY_NUM = re.compile(_NUM)
_AUTODEBIT = re.compile(r"auto\s*-?\s*pay|auto\s*-?\s*debit|auto\s*-?\s*renew|mandate|standing instruction", re.I)
_UNKNOWN = re.compile(r"unknown|anjaan|pata nahi|samajh nahi|not sure|\?", re.I)
_YEARLY = re.compile(r"\b(saal|sal|yearly|annual|annually|year|per year)\b", re.I)
_HALFYEAR = re.compile(r"half[\s-]?yearly|6\s*months?|6\s*mahine|chhe mahine", re.I)
_QUARTER = re.compile(r"quarter|3\s*months?|3\s*mahine|teen mahine", re.I)


@dataclass
class Item:
    raw: str
    name: str
    amount: Optional[float]  # mahine ke hisaab se
    category: str
    canonical: str
    autodebit: bool
    unknown: bool


@dataclass
class SwitchRow:
    item: str
    category: str
    action: str
    alternative: str
    current: Optional[float]
    new: Optional[float]
    apply: bool
    note: str
    severity: str
    reason: str


@dataclass
class ItemsResult:
    items: list[Item] = field(default_factory=list)
    rows: list[SwitchRow] = field(default_factory=list)
    current_total: float = 0.0
    unparsed: list[str] = field(default_factory=list)


def _match(low: str, alias: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", low) is not None


def _classify(line: str) -> tuple[str, str]:
    low = line.lower()
    for cat, canon, aliases in SERVICES:
        if any(_match(low, a) for a in aliases):
            return cat, canon
    return "other", ""


def _parse_line(raw: str) -> Optional[Item]:
    line = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s*", "", raw).strip()
    if not line:
        return None

    m = _AMOUNT_RS.search(line)
    if m:
        amount = _to_float(m.group(1))
    else:
        nums = _ANY_NUM.findall(line)
        amount = _to_float(nums[-1]) if nums else None

    if amount is not None:  # period ko mahine me badlo
        if _HALFYEAR.search(line):
            amount /= 6
        elif _YEARLY.search(line):
            amount /= 12
        elif _QUARTER.search(line):
            amount /= 3

    name = re.split(r"\s[-–—:|]\s|\(|₹|\brs\.?\s*\d|\binr\b", line, maxsplit=1, flags=re.I)[0].strip(" -–—:|")
    cat, canon = _classify(line)
    return Item(
        raw=line,
        name=name or line[:40],
        amount=amount,
        category=cat,
        canonical=canon or name,
        autodebit=bool(_AUTODEBIT.search(line)),
        unknown=bool(_UNKNOWN.search(line)),
    )


_ALTERNATIVES = {
    "mobile": "Kam data/validity wala basic plan, ya lamba (yearly) plan compare karein",
    "dth": "Sirf zaroori channels wala pack (a-la-carte) dekhein",
    "broadband": "Kam speed wala ya annual plan compare karein",
    "ott_video": "Basic/mobile-only tier ya annual plan dekhein",
    "ott_music": "Free-with-ads ya family/student plan dekhein",
    "cloud": "Kam storage wala plan chunein",
    "fitness": "Pay-per-session ya kam membership dekhein",
}


def analyze_items(text: str, expensive_limit: float = 500.0) -> ItemsResult:
    res = ItemsResult()
    for raw in text.splitlines():
        it = _parse_line(raw)
        if it is None:
            continue
        if it.amount is None:
            res.unparsed.append(it.raw)
        else:
            res.items.append(it)
    res.current_total = sum(i.amount for i in res.items if i.amount is not None)

    items = res.items
    flagged: set[int] = set()
    rows = res.rows

    # ---- 1) Anjaan / bhule hue auto-debit ----
    for idx, it in enumerate(items):
        if it.category == "essential" or not it.autodebit:
            continue
        if it.unknown or it.category == "other":
            sure = it.unknown
            rows.append(
                SwitchRow(
                    item=it.name,
                    category=CATEGORY_LABEL[it.category],
                    action="Cancel",
                    alternative="Pehle verify karein ye kya hai, jaan-pehchaan ka na ho to AutoPay band karein",
                    current=it.amount,
                    new=0.0,
                    apply=sure,
                    note="Merchant UPI app ke AutoPay section me dekhein",
                    severity="high" if sure else "medium",
                    reason=(
                        "Isme 'unknown' likha hai aur ye auto-debit hai." if sure
                        else "Ye auto-debit kisi jaani-pehchani service jaisa nahi lag raha."
                    ),
                )
            )
            flagged.add(idx)

    # ---- 2) Ek hi service dobara (OTT/music/cloud) ----
    by_service: dict[str, list[int]] = {}
    for idx, it in enumerate(items):
        if idx in flagged or it.category not in ("ott_video", "ott_music", "cloud"):
            continue
        by_service.setdefault(it.canonical, []).append(idx)
    for canon, idxs in by_service.items():
        if len(idxs) < 2:
            continue
        idxs.sort(key=lambda i: -(items[i].amount or 0))
        for i in idxs[1:]:
            it = items[i]
            rows.append(
                SwitchRow(
                    item=f"{it.name} (dobara)",
                    category=CATEGORY_LABEL[it.category],
                    action="Cancel",
                    alternative=f"{canon} ke dono subscription me se sirf ek rakhein",
                    current=it.amount,
                    new=0.0,
                    apply=False,
                    note="Kaunsa rakhna hai ye aap tay karein, phir Apply tick karein",
                    severity="high",
                    reason=f"'{canon}' list me {len(idxs)} baar hai.",
                )
            )
            flagged.add(i)

    # ---- 3) Group overlap: mobile / DTH / video OTT ----
    def group(cat: str, min_distinct: int, title: str, action: str, alt: str, why: str, sev: str):
        members = [i for i, it in enumerate(items) if it.category == cat and i not in flagged]
        distinct = {items[i].canonical for i in members}
        n = len(members) if cat != "ott_video" else len(distinct)
        if n < min_distinct:
            return
        names = ", ".join(items[i].name for i in members)
        total = sum(items[i].amount or 0 for i in members)
        rows.append(
            SwitchRow(
                item=f"{title}: {names}",
                category=CATEGORY_LABEL[cat],
                action=action,
                alternative=alt,
                current=total,
                new=None,
                apply=False,
                note="Operator ki site par asli plan keemat dekhkar 'Naya kharch' bharein",
                severity=sev,
                reason=why.format(n=n),
            )
        )
        flagged.update(members)

    group(
        "mobile", 2, "Mobile plans", "Merge",
        "Dono number ek family/shared plan me merge karein, ya kam use wale number ka plan sasta karein",
        "List me {n} mobile plans hain. Kya sab zaroori hain?", "medium",
    )
    group(
        "dth", 2, "DTH connections", "Merge",
        "Ek DTH connection rakhein, doosre ko band karein ya OTT se replace karein",
        "List me {n} DTH connections hain.", "medium",
    )
    group(
        "ott_video", 3, "Video OTT apps", "Downgrade",
        "Ek-do app rakhein aur baaki baari-baari se lein (jab dekhna ho tab). Combo/bundle plan bhi compare karein",
        "{n} alag video OTT services chal rahi hain. Aksar sab roz use nahi hoti.", "medium",
    )

    # ---- 4) Auto-debit jo 'verify' karna chahiye (gym/cloud) ----
    for idx, it in enumerate(items):
        if idx in flagged or not it.autodebit or it.category not in ("fitness", "cloud"):
            continue
        rows.append(
            SwitchRow(
                item=it.name,
                category=CATEGORY_LABEL[it.category],
                action="Cancel",
                alternative="Agar use nahi ho raha to auto-pay band karein",
                current=it.amount,
                new=0.0,
                apply=False,
                note="Use karte hain to Apply na karein",
                severity="low",
                reason="Auto-debit pe chal raha hai. Aksar aise charge use na hone par bhi kat-te rehte hain.",
            )
        )
        flagged.add(idx)

    # ---- 5) Mehenge items (aapki set ki limit se upar) ----
    for idx, it in enumerate(items):
        if idx in flagged or it.category == "essential":
            continue
        if it.amount is not None and it.amount >= expensive_limit:
            rows.append(
                SwitchRow(
                    item=it.name,
                    category=CATEGORY_LABEL[it.category],
                    action="Switch",
                    alternative=_ALTERNATIVES.get(it.category, "Sasta alternative compare karein"),
                    current=it.amount,
                    new=None,
                    apply=False,
                    note="Operator ki site par asli plan keemat dekhkar 'Naya kharch' bharein",
                    severity="low",
                    reason=f"Ye {money(it.amount)}/mahina hai, jo aapki set ki limit ({money(expensive_limit)}) se upar hai.",
                )
            )
            flagged.add(idx)

    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    rows.sort(key=lambda r: order[r.severity])
    return res


def default_savings(rows: list[SwitchRow]) -> float:
    return sum(r.current - r.new for r in rows if r.apply and r.current is not None and r.new is not None)


# =====================================================================
# 3) 30-din ka personal checklist (findings se)
# =====================================================================
def build_checklist(
    findings: list[Finding], rows: list[SwitchRow], missing: list[str], has_items: bool
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    kinds = {f.kind for f in findings if f.severity in ("high", "medium")}

    if any("pichhle mahine ke units" in m.lower() for m in missing):
        out.append(("Din 1-3", "Pichhle mahine ka bill dekhkar uske **units note karein** (spike check ke liye)."))
    if any("slab" in m.lower() for m in missing):
        out.append(("Din 1-3", "Bijli company ki website/bill se **slab ki limit** dekhkar app me daalein."))

    for r in rows:
        if r.severity == "high" and r.action == "Cancel":
            out.append(("Din 1-3", f"**{r.item}** ka UPI AutoPay/mandate check karke band karein."))
    for r in rows:
        if r.severity == "medium" and r.action == "Cancel":
            out.append(("Hafta 1", f"**{r.item}** kya hai pata karein; pehchaan ka na ho to AutoPay band karein."))
        if r.severity == "low" and r.action == "Cancel":
            out.append(("Hafta 1", f"**{r.item}**: use ho raha hai ya nahi tay karein. Nahi to auto-renew band karein."))

    if "spike" in kinds:
        out.append(("Hafta 1", "AC/geyser ke **timing wale habits** shuru karein (neeche list me tick karein)."))
    if "slab" in kinds:
        out.append(("Hafta 1", "Roz ya hafte me **meter reading note karein** taaki slab limit ke andar rahein."))

    for r in rows:
        if r.action in ("Merge", "Downgrade", "Switch"):
            out.append(("Hafta 2", f"**{r.item}**: operator ki site par asli plan keemat compare karein, phir table me 'Naya kharch' bharein."))

    if has_items:
        out.append(("Hafta 4", "Bank/UPI statement dobara dekhein ki **band kiya hua charge dobara to nahi kata**."))
    out.append(("Hafta 4", "Agla bijli bill aate hi **units pichhle mahine se compare** karein."))

    order = {"Din 1-3": 0, "Hafta 1": 1, "Hafta 2": 2, "Hafta 3": 3, "Hafta 4": 4}
    out.sort(key=lambda x: order[x[0]])
    return out

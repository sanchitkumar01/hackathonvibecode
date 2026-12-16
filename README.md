# 💸 BillBachao AI

Ghar ke bijli bill, recharges aur hidden auto-debits ke extra kharch pakdein.

- ⚡ **Bijli bill (PDF)**: unit spike, fixed charges, slab limit check
- 📱 **Recharges / DTH / OTT / UPI auto-debits**: duplicate, mehenge aur anjaan auto-debit pakadta hai
- 🔄 **Interactive switch plan**: table edit karein, bachat turant dekhein
- ✅ **30-day checklist**: bijli bachane ke habits aur auto-debit band karne ke steps

Koi AI ya API key nahi chahiye. Sab kuch Python rules (regex) se chalta hai, aur data kahin bheja nahi jaata.

## Local me chalayein

```bash
pip install -r requirements.txt
streamlit run app.py
```

## GitHub par push

```bash
git init
git add .
git commit -m "BillBachao AI"
git branch -M main
git remote add origin https://github.com/<your-username>/billbachao-ai.git
git push -u origin main
```

## Streamlit Community Cloud par deploy

1. [share.streamlit.io](https://share.streamlit.io) par GitHub se login karein.
2. **Create app** → **Deploy a public app from GitHub** chunein.
3. Repository: `<your-username>/billbachao-ai`, Branch: `main`, Main file path: `app.py`.
4. **Deploy** dabayein. Kisi secret ki zarurat nahi hai.

## Files

| File | Kaam |
|---|---|
| `app.py` | Streamlit UI |
| `engine.py` | Bill/list analysis ke rules (regex) |
| `styles.css` | Animations aur look |
| `.streamlit/config.toml` | Dark theme |
| `requirements.txt` | Dependencies |

## Dhyan dein

Ye sirf jaankari aur salah hai, financial advice nahi. Jo detail input me nahi hoti, app uska andaza nahi lagata, "details missing" me bata deta hai.

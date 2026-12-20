# Запускати після склеювання датасету (змінна full), інакше береться df.
# Кожен блок "# %%" = окрема комірка

# %% 0. Підготовка
import numpy as np, pandas as pd
from IPython.display import display

pd.set_option("display.max_rows", 300)
pd.set_option("display.max_colwidth", 80)
pd.set_option("display.float_format", lambda x: f"{x:,.2f}")

u = (full if "full" in globals() else df).copy()
for c in ["dealdate", "expectedclosedate", "actual_closedate", "reversal_date"]:
    u[c] = pd.to_datetime(u[c], errors="coerce")
for c in ["amount", "feeamt", "periodcounts", "discont_interest", "reversal_amount", "full_reversal", "erp_without_fee"]:
    u[c] = pd.to_numeric(u[c], errors="coerce")

if "product" not in u.columns:
    low = u["installmentschemename"].fillna("").str.strip().str.lower()
    u["product"] = np.select(
        [low.str.startswith("cash to"), low.str.startswith("cash inst"), low.str.startswith("post"),
         low.str.startswith("rozetka"), low.str.contains("instal_pos|instal pos", regex=True)],
        ["Cash TO", "Cash Inst", "POST", "Rozetka", "POS_ (Скибочка)"], default="НЕ КЛАСИФІКОВАНО")
if "state" not in u.columns:
    u["state"] = np.where(u["actual_closedate"].isna(), "ще відкрита", "закрита")

u["scheme_family"] = u["installmentschemename"].str.replace(r"[\s_]+\d+(?:-\d+)?$", "", regex=True)
u["fee_pct"] = (u["feeamt"] / u["amount"] * 100).round(2)
u["merchant_norm"] = u["merchantname"].fillna("н/д").str.strip().str.replace(r"[\s_-]*[A-Za-z]?\d{3,}$", "", regex=True)
print("Рядків:", f"{len(u):,}")

def uv(col, top=40, by=None):
    """Унікальні значення колонки: кількість, %, і (за потреби) розбивка за by."""
    s = u[col].fillna("(порожньо)")
    t = s.value_counts().rename("рядків").to_frame()
    t["%"] = t["рядків"] / len(u) * 100
    print(f"\n=== {col} | унікальних: {u[col].nunique(dropna=True)} | порожніх: {u[col].isna().mean()*100:.1f}% ===")
    if by:
        x = pd.crosstab(s, u[by])
        x["разом"] = x.sum(axis=1)
        display(x.sort_values("разом", ascending=False).head(top))
    else:
        display(t.head(top).round(2))

# %% 1. Статуси та стан угоди (для визначення "активна/закрита")
uv("status"); uv("dealstate"); uv("status", by="dealstate")
uv("state"); uv("state", by="product")

# %% 2. Продукти та схеми (для частки Cash Installment серед інших)
uv("product")
uv("scheme_family", top=60, by="product")
uv("installmentschemename", top=60)

# %% 3. Терміни (для розрахунку графіка погашення та залишку)
uv("periodcounts", top=40)
display(pd.crosstab(u["periodcounts"], u["product"]))

# %% 4. Комісії та відсотки (для оцінки доходу)
uv("fee_pct", top=25, by="product")
uv("discont_interest", top=30, by="product")
display(u.groupby("product")[["feeamt", "discont_interest"]].agg(lambda s: s.notna().mean() * 100).round(1)
        .rename(columns=lambda c: c + " заповнено %"))

# %% 5. Прапорці дострокового закриття та сторно
uv("erp_without_fee", by="product"); uv("full_reversal", by="product")
rv = u["reversal_amount"].notna()
print("Угод зі сторно за продуктом, %:"); display((rv.groupby(u["product"]).mean() * 100).round(2))

# %% 6. Клієнтські та мерчантські ознаки
uv("client_segment", by="product")
uv("merchantname_old", by="product")
uv("mcccode", top=40, by="product")
uv("merchant_norm", top=50, by="product")

# %% 7. Ключі для приєднання залишків (джерело даних і механізм приєднання)
key_cols = ["contractid", "dealid", "agr_no", "accountno", "ptsdealid", "target_acc_num"]
k = pd.DataFrame({"унікальних": [u[c].nunique() for c in key_cols],
                  "порожніх %": [u[c].isna().mean() * 100 for c in key_cols],
                  "дублікатів": [u[c].notna().sum() - u[c].nunique() for c in key_cols]}, index=key_cols)
display(k.round(2))
print("Приклади значень ключів:")
display(u[key_cols].dropna(how="all").head(8))
print("Довжина і формат agr_no за продуктами:")
display(u.assign(agr_len=u["agr_no"].str.len(), agr_has_card=u["agr_no"].str.contains("_CARD", na=False))
        .groupby("product")[["agr_len", "agr_has_card"]].agg(["min", "max", "mean"]).round(2))
display(u.groupby("product")["target_acc_num"].apply(lambda s: s.notna().mean() * 100).round(1).rename("target_acc_num заповнено %"))

# %% 8. Місяці та роки (покриття, "хвіст" старих угод)
u["deal_year"] = u["dealdate"].dt.year
u["close_ym"] = u["actual_closedate"].dt.to_period("M").astype(str)
uv("deal_year", by="state")
uv("close_ym", top=40)

# %% 9. Експорт для довідки та питань до команди
with pd.ExcelWriter("unique_values_catalog.xlsx") as xw:
    for col in ["status", "dealstate", "product", "scheme_family", "installmentschemename", "periodcounts", "fee_pct",
                "discont_interest", "erp_without_fee", "full_reversal", "client_segment", "merchantname_old", "mcccode", "merchant_norm"]:
        t = u[col].fillna("(порожньо)").value_counts().rename("рядків").to_frame()
        t["%"] = (t["рядків"] / len(u) * 100).round(3)
        t.to_excel(xw, sheet_name=col[:30])
print("Збережено unique_values_catalog.xlsx")

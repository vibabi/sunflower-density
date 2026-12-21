# Запускати в тому ж ноутбуці після комірки 4 (потрібні data, START, END, np, pd, display)
# Кожен блок "# %%" = окрема комірка

# %% 0. Підготовка: групи, продукти, дати
A = data["cohort"].str.startswith("A")
B = ~A
for c in ["dealdate", "expectedclosedate", "actual_closedate", "reversal_date"]:
    data[c] = pd.to_datetime(data[c], errors="coerce")
data["periodcounts_n"] = pd.to_numeric(data["periodcounts"], errors="coerce")
data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

low = data["installmentschemename"].fillna("").str.strip().str.lower()
data["product"] = np.select(
    [low.str.startswith("cash to"), low.str.startswith("cash inst"), low.str.startswith("post"),
     low.str.startswith("rozetka"), low.str.contains("instal_pos|instal pos", regex=True)],
    ["Cash TO", "Cash Inst", "POST", "Rozetka", "POS_ (Скибочка)"], default="НЕ КЛАСИФІКОВАНО")

# %% 1. Дублі dealid та agr_no: у яких колонках дублі відрізняються
dups = data[data["dealid"].duplicated(keep=False)].sort_values("dealid")
diff_cols = {}
for _, g in dups.groupby("dealid"):
    for c in g.columns:
        if g[c].astype(str).nunique() > 1:
            diff_cols[c] = diff_cols.get(c, 0) + 1
print("Унікальних dealid-дублів:", dups["dealid"].nunique(), "| рядків:", len(dups), "| з них у групі B:", int((~dups['cohort'].str.startswith('A')).sum()))
print("Колонки, якими відрізняються дублі (кількість угод):", diff_cols)
show = ["dealid", "dealdate", "amount", "actual_closedate", "status", "dealstate", "accountno", "installmentschemename", "cohort"]
display(dups[show].head(30))

ag = data[data["agr_no"].duplicated(keep=False)].sort_values("agr_no")
print("\nРядків із повторним agr_no:", len(ag), "| унікальних agr_no у них:", ag["agr_no"].nunique())
display(ag[["agr_no"] + show].head(20))

# %% 2. Статуси та стани: status, dealstate, дата закриття
display(pd.crosstab(data["status"], data["dealstate"], margins=True))
display(pd.crosstab(data["dealstate"], data["actual_closedate"].notna().map({True: "є дата закриття", False: "немає дати"}), margins=True))
odd1 = data[(data["status"] == "закрыта") & data["actual_closedate"].isna()]
odd2 = data[(data["status"] == "открыта") & data["actual_closedate"].notna()]
print("Статус 'закрыта', але немає дати закриття:", len(odd1), "| статус 'открыта', але є дата:", len(odd2))
display(odd1[show].head(10))
display(data[~data["dealstate"].isin([0, 3])][show + ["expectedclosedate"]].head(20))

# %% 3. Угоди без назви схеми та merchantname_old = 'POS'
nul = data[data["installmentschemename"].isna()]
print("Без назви схеми:", len(nul), "| у групі B:", int((~nul["cohort"].str.startswith("A")).sum()))
display(nul[["dealid", "dealdate", "amount", "merchantname_old", "merchantname", "periodcounts", "status", "feeamt", "discont_interest", "cohort"]].head(15))
display(pd.crosstab(data["merchantname_old"].fillna("(порожньо)"),
                    data["installmentschemename"].isna().map({True: "схема порожня", False: "схема є"})))

# %% 4. Значення, які є лише у старих угодах (група B)
def only_b(col):
    vals = set(data.loc[B, col].dropna()) - set(data.loc[A, col].dropna())
    return data[data[col].isin(vals)][col].value_counts()

for c in ["client_segment", "periodcounts", "merchantname_old", "mcccode", "installmentschemename"]:
    s = only_b(c)
    print(f"\n{c}: значень лише у B = {len(s)}, рядків = {int(s.sum())}")
    display(s.head(30))
display(pd.crosstab(data["client_segment"].fillna("(порожньо)"), data["cohort"]))

# %% 5. Продукти за групами та станами, неклассифіковані
display(pd.crosstab(data["product"], [data["cohort"], data["state"]], margins=True, margins_name="разом"))
display(data.loc[data["product"] == "НЕ КЛАСИФІКОВАНО", "installmentschemename"].value_counts(dropna=False))
display(data.groupby(["cohort", "product"]).agg(deals=("dealid", "size"), amount_mln=("amount", lambda s: s.sum() / 1e6),
                                                avg=("amount", "mean"), median=("amount", "median"),
                                                avg_term=("periodcounts_n", "mean")).round(2))

# %% 6. Клієнти: рахунок та ptsdealid
accA, accB = set(data.loc[A, "accountno"]), set(data.loc[B, "accountno"])
print("Клієнтів у вибірці:", f"{len(accA | accB):,}", "| у групі A:", f"{len(accA):,}", "| у групі B:", f"{len(accB):,}",
      "| лише в B:", f"{len(accB - accA):,}", "| в обох:", f"{len(accA & accB):,}")
print("ptsdealid порожній:", int(data["ptsdealid"].isna().sum()),
      "| унікальних пар (accountno, ptsdealid):", data[["accountno", "ptsdealid"]].drop_duplicates().shape[0],
      "| унікальних accountno:", data["accountno"].nunique())
display(data[data["ptsdealid"].isna()][["dealid", "accountno", "dealdate", "amount", "installmentschemename", "cohort"]])

# %% 7. Сторно у старих угодах
rv = data[data["reversal_amount"].notna()].copy()
rv["reversal_before_period"] = rv["reversal_date"] < START
display(pd.crosstab(rv["cohort"], rv["reversal_before_period"].map({True: "сторно до початку періоду", False: "сторно у періоді"}), margins=True))
display(rv[rv["reversal_before_period"]][["dealid", "dealdate", "reversal_date", "amount", "reversal_amount", "full_reversal", "status", "state"]].head(10))
print("Сторно > суми угоди:", int((rv["reversal_amount"] > rv["amount"]).sum()),
      "| повних сторно:", int((rv["full_reversal"] == 1).sum()), "| часткових:", int((rv["full_reversal"] != 1).sum()))
print("Сторно у відкритих угодах:", int((rv["state"] == "3. ще відкрита").sum()))

# %% 8. Цілісність дат: старі та нові угоди
mp = (data["expectedclosedate"].dt.year - data["dealdate"].dt.year) * 12 + data["expectedclosedate"].dt.month - data["dealdate"].dt.month
data["term_diff"] = mp - data["periodcounts_n"]
print("Розбіжність терміну (план закриття ≠ periodcounts), % угод:")
display((data["term_diff"].ne(0).groupby(data["cohort"]).mean() * 100).round(2))
print("Закриття раніше оформлення:", int((data["actual_closedate"] < data["dealdate"]).sum()))
stale = data[(data["state"] == "3. ще відкрита") & (data["expectedclosedate"] < START)]
print("Відкриті, а планове закриття було до початку періоду:", len(stale), "| сума, млн:", round(stale["amount"].sum() / 1e6, 2))
display(stale.groupby(stale["expectedclosedate"].dt.year).agg(deals=("dealid", "size"), amount=("amount", "sum")))
display(stale.groupby("product").size().rename("deals").to_frame())

# %% 9. Закриття: помісячно, лише за датою (не залежить від статусу)
closed = data[data["actual_closedate"].between(START, END - pd.Timedelta(days=1))]
t = closed.groupby([closed["actual_closedate"].dt.to_period("M").astype(str), "cohort"]).size().unstack(fill_value=0)
t["разом"] = t.sum(axis=1)
display(t)
print("Закриттів за період:", f"{len(closed):,}", "| з них угод, оформлених раніше (B):", f"{int((~closed['cohort'].str.startswith('A')).sum()):,}")

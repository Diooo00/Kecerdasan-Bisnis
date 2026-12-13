"""Dashboard BI Olist - Streamlit.
Jalankan:  streamlit run app.py
Data: taruh 8 CSV Olist di folder `olist_dataset/` (di samping app.py) atau ubah path di sidebar.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

NEU, ACC, RED = "#6f8aa6", "#f47230", "#d6403f"
st.set_page_config(page_title="BI Olist", page_icon="📊", layout="wide")

# ------------------------------------------------------------------ data
FILES = {
    "orders": "olist_orders_dataset", "items": "olist_order_items_dataset",
    "pay": "olist_order_payments_dataset", "rev": "olist_order_reviews_dataset",
    "cust": "olist_customers_dataset", "sell": "olist_sellers_dataset",
    "prod": "olist_products_dataset", "trans": "product_category_name_translation",
}
DATES_O = ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
           "order_delivered_customer_date", "order_estimated_delivery_date"]


@st.cache_data(show_spinner="Memuat CSV...")
def load(data_dir: str):
    d = Path(data_dir)
    rd = lambda k, **kw: pd.read_csv(d / f"{FILES[k]}.csv", **kw)
    return {
        "orders": rd("orders", parse_dates=DATES_O),
        "items": rd("items", parse_dates=["shipping_limit_date"]),
        "pay": rd("pay"),
        "rev": rd("rev", parse_dates=["review_creation_date", "review_answer_timestamp"]),
        "cust": rd("cust"), "sell": rd("sell"), "prod": rd("prod"),
        "trans": rd("trans", encoding="utf-8-sig"),
    }


@st.cache_data(show_spinner="Membangun model bintang...")
def build(data_dir: str, late_mode: str):
    r = load(data_dir)
    orders, items, rev, cust, sell, prod, trans, pay = (r[k] for k in ["orders", "items", "rev", "cust", "sell", "prod", "trans", "pay"])
    deliv = orders.order_status.eq("delivered")

    rev_clean = (rev.sort_values(["order_id", "review_creation_date", "review_answer_timestamp"])
                    .drop_duplicates("order_id", keep="last"))
    rej = pd.concat([
        orders[deliv & orders.order_delivered_customer_date.isna()].assign(alasan="delivered tanpa tanggal terima"),
        orders[~deliv & orders.order_delivered_customer_date.notna()].assign(alasan="non-delivered punya tanggal terima"),
    ])[["order_id", "order_status", "alasan"]]
    bad = set(rej.order_id)

    p = prod.merge(trans, on="product_category_name", how="left")
    p["category_pt"] = p.product_category_name.fillna("tidak_diketahui")
    p["category_en"] = p.product_category_name_english.fillna("tidak_diketahui")
    p["volume_cm3"] = p.product_length_cm * p.product_height_cm * p.product_width_cm

    cust_o = cust.merge(orders[["customer_id", "order_purchase_timestamp"]], on="customer_id").sort_values("order_purchase_timestamp")
    dim_customer = (cust_o.drop_duplicates("customer_unique_id", keep="last")
                    [["customer_unique_id", "customer_city", "customer_state"]]
                    .rename(columns={"customer_city": "city", "customer_state": "state"}).reset_index(drop=True))
    dim_customer.insert(0, "customer_key", np.arange(1, len(dim_customer) + 1))
    dim_seller = sell.rename(columns={"seller_city": "city", "seller_state": "state"})[["seller_id", "city", "state"]].reset_index(drop=True)
    dim_seller.insert(0, "seller_key", np.arange(1, len(dim_seller) + 1))
    dim_product = p[["product_id", "category_pt", "category_en"]].reset_index(drop=True)
    dim_product.insert(0, "product_key", np.arange(1, len(dim_product) + 1))

    o = orders.merge(cust[["customer_id", "customer_unique_id"]], on="customer_id", how="left")
    ok = ~o.order_id.isin(bad)
    terima = o.order_delivered_customer_date.where(o.order_status.eq("delivered") & ok)
    est = o.order_estimated_delivery_date
    late = (terima.dt.normalize() > est.dt.normalize()) if late_mode == "date" else (terima > est)
    o["delivery_days"] = (terima - o.order_purchase_timestamp).dt.total_seconds() / 86400
    o["delay_days"] = (terima - est).dt.total_seconds() / 86400
    o["is_late"] = np.where(terima.notna(), late.astype(float), np.nan)

    f = (items.merge(o, on="order_id")
         .merge(dim_customer[["customer_key", "customer_unique_id"]], on="customer_unique_id")
         .merge(dim_seller[["seller_key", "seller_id"]], on="seller_id")
         .merge(dim_product[["product_key", "product_id", "category_en"]], on="product_id"))
    od = (f.groupby("order_id").agg(status=("order_status", "first"), tgl=("order_purchase_timestamp", "first"),
          gmv=("price", "sum"), ongkir=("freight_value", "sum"), delivery_days=("delivery_days", "first"),
          delay_days=("delay_days", "first"), is_late=("is_late", "first"), customer_key=("customer_key", "first"),
          seller_key=("seller_key", "first")).reset_index())
    od["bulan"] = od.tgl.dt.to_period("M").astype(str)
    od = od.merge(dim_customer[["customer_key", "state"]], on="customer_key", how="left")
    od = od.merge(rev_clean[["order_id", "review_score"]], on="order_id", how="left")
    od["valid"] = (od.status == "delivered") & ~od.order_id.isin(bad)

    # kualitas data
    rvc = rev.groupby("order_id").size()
    mutu = {
        "pelanggan unik (customer_unique_id)": cust.customer_unique_id.nunique(),
        "customer_id (per pesanan)": cust.customer_id.nunique(),
        "pelanggan dengan >1 customer_id": int((cust.groupby("customer_unique_id").customer_id.nunique() > 1).sum()),
        "pesanan dengan >1 ulasan": int((rvc > 1).sum()),
        "pesanan tanpa ulasan": int((~orders.order_id.isin(rev.order_id)).sum()),
        "pesanan tanpa item": int((~orders.order_id.isin(items.order_id)).sum()),
        "produk tanpa kategori": int(prod.product_category_name.isna().sum()),
        "kategori tanpa terjemahan": int((~prod.product_category_name.dropna().drop_duplicates().isin(trans.product_category_name)).sum()),
        "delivered tanpa tanggal terima": int((deliv & orders.order_delivered_customer_date.isna()).sum()),
        "non-delivered dengan tanggal terima": int((~deliv & orders.order_delivered_customer_date.notna()).sum()),
        "pembayaran <= 0": int((pay.payment_value <= 0).sum()),
        "pembayaran not_defined": int((pay.payment_type == "not_defined").sum()),
    }
    d = orders[deliv & orders.order_delivered_customer_date.notna() & ~orders.order_id.isin(bad)]
    a = d.order_delivered_customer_date > d.order_estimated_delivery_date
    b = d.order_delivered_customer_date.dt.normalize() > d.order_estimated_delivery_date.dt.normalize()
    defs = pd.DataFrame({"pesanan_terlambat": [int(a.sum()), int(b.sum())], "persen": [a.mean() * 100, b.mean() * 100],
                         "dasar": [len(d)] * 2}, index=["Cap waktu penuh", "Tanggal saja"])
    recon = {"baris fact = baris order_items": len(f) == len(items),
             "total price = sumber": bool(np.isclose(f.price.sum(), items.price.sum())),
             "total freight = sumber": bool(np.isclose(f.freight_value.sum(), items.freight_value.sum())),
             "kunci (order_id, item) unik": not f.duplicated(["order_id", "order_item_id"]).any()}
    return {"od": od, "fact": f[["order_id", "order_item_id", "customer_key", "seller_key", "product_key", "price", "freight_value", "category_en"]],
            "dims": {"dim_customer": dim_customer, "dim_seller": dim_seller, "dim_product": dim_product},
            "rej": rej, "mutu": pd.Series(mutu, name="jumlah"), "defs": defs, "recon": recon,
            "n_rev": (len(rev), len(rev_clean)), "orders": orders}


def kpi(dv):
    td = dv[dv.is_late.notna()]
    return {"GMV": dv.gmv.sum(), "AOV": dv.gmv.mean(), "ontime": (1 - td.is_late.mean()) * 100,
            "med": td.delivery_days.median(), "mean": td.delivery_days.mean(),
            "skor": dv.review_score.mean(), "ongkir": dv.ongkir.sum() / dv.gmv.sum() * 100}


def fmt_brl(v): return f"R$ {v:,.0f}".replace(",", ".")
def fmt_n(v, d=2): return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def style(fig, h=320):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      title_font_size=14, showlegend=False)
    fig.update_xaxes(showgrid=False); fig.update_yaxes(gridcolor="rgba(128,128,128,.2)")
    return fig


# ------------------------------------------------------------------ sidebar
st.sidebar.title("📊 BI Olist")
data_dir = st.sidebar.text_input("Folder data CSV", "olist_dataset")
if not Path(data_dir).exists():
    st.error(f"Folder `{data_dir}` tidak ditemukan. Taruh 8 CSV Olist di sana atau ubah path di sidebar.")
    st.stop()
late_label = st.sidebar.radio("Definisi 'terlambat'", ["Cap waktu penuh (8,11%)", "Tanggal saja (6,77%)"],
                              help="Keputusan definisi belum final di laporan; ubah untuk melihat dampaknya pada KPI.")
late_mode = "timestamp" if late_label.startswith("Cap") else "date"
M = build(data_dir, late_mode)
od = M["od"]

page = st.sidebar.radio("Halaman", ["1. Dashboard Eksekutif", "2. Analisis & Hipotesis (H1-H3)", "3. Profiling Data",
                                    "4. Mutu Data & Pembersihan", "5. Model Bintang", "6. Definisi 'Terlambat'"])
bulan_all = sorted(od.bulan.unique())
b1, b2 = st.sidebar.select_slider("Periode", options=bulan_all, value=(bulan_all[0], bulan_all[-1]))
states = sorted(od.state.dropna().unique())
sel_states = st.sidebar.multiselect("Negara bagian pelanggan", states, placeholder="Semua")
st.sidebar.caption("Target dan ambang KPI adalah **usulan [ASUMSI]** dari laporan, bukan fakta data.")

f = od[od.bulan.between(b1, b2)]
if sel_states: f = f[f.state.isin(sel_states)]
dv = f[f.valid]

# ------------------------------------------------------------------ halaman 1
if page.startswith("1"):
    st.title("Dashboard Eksekutif - Olist")
    st.caption(f"Periode {b1} s.d. {b2} (bulan awal 2016 dan akhir 2018 parsial) | penjualan = pesanan `delivered` dengan tanggal terima valid ({len(dv):,} pesanan)".replace(",", "."))
    k = kpi(dv); k["skor"] = f.review_score.mean()

    def stat(nama, v, hijau, kuning, tinggi_baik=True):
        ok = v >= hijau if tinggi_baik else v <= hijau
        mid = v >= kuning if tinggi_baik else v <= kuning
        return "🟢" if ok else ("🟡" if mid else "🔴")

    c = st.columns(6)
    c[0].metric("GMV", fmt_brl(k["GMV"]))
    c[1].metric("AOV", f"R$ {fmt_n(k['AOV'])}", help="Target [ASUMSI] >= 137")
    c[2].metric(f"{stat('', k['ontime'], 95, 90)} On-Time", f"{fmt_n(k['ontime'], 1)}%", help="Hijau >=95, kuning 90-95 [ASUMSI]")
    c[3].metric(f"{stat('', k['med'], 10, 13, False)} Lama kirim (median)", f"{fmt_n(k['med'], 1)} hari", help=f"Rata-rata {fmt_n(k['mean'], 1)} hari; median dipakai karena distribusi miring")
    c[4].metric(f"{stat('', k['skor'], 4.3, 4.0)} Skor ulasan", fmt_n(k["skor"]), help="Rata-rata semua ulasan pesanan pada filter. Hijau >=4,3 [ASUMSI]")
    c[5].metric(f"{stat('', k['ongkir'], 16, 18, False)} Rasio ongkir", f"{fmt_n(k['ongkir'], 1)}%", help="Hijau <=16% [ASUMSI]")

    g = dv.groupby("bulan").agg(GMV=("gmv", "sum"), pesanan=("order_id", "size"), skor=("review_score", "mean"),
                                late=("is_late", "mean"))
    g = g[(g.index >= "2017-01") & (g.index <= "2018-08")]   # baris baru
    g["On-Time (%)"] = (1 - g.late) * 100
    t1, t2, t3 = st.tabs(["Monitoring (tren)", "Analisis (penyebab)", "Manajemen (ringkasan)"])
    with t1:
        a, b, c3 = st.columns(3)
        a.plotly_chart(style(px.line(g, y="GMV", title="GMV bulanan (R$)").update_traces(line_color=NEU)), width="stretch")
        fig = style(px.line(g, y="On-Time (%)", title="On-Time Delivery Rate (%)").update_traces(line_color=NEU))
        fig.add_hline(y=90, line_dash="dash", line_color="#999", annotation_text="ambang merah 90%")
        b.plotly_chart(fig, width="stretch")
        c3.plotly_chart(style(px.line(g, y="skor", title="Skor ulasan rata-rata").update_traces(line_color=NEU)), width="stretch")
    with t2:
        a, b = st.columns(2)
        s = dv.groupby("state").agg(late=("is_late", "mean"), n=("order_id", "size"))
        s = s[s.n >= 100].sort_values("late")
        fig = style(go.Figure(go.Bar(x=s.late * 100, y=s.index, orientation="h", marker_color=[RED if v >= .12 else NEU for v in s.late])), 520)
        fig.update_layout(title="Pesanan terlambat per negara bagian (%), n >= 100")
        a.plotly_chart(fig, width="stretch")
        x = dv[dv.is_late.notna() & dv.review_score.notna()].copy()
        x["kelompok"] = pd.cut(x.delay_days, [-1e9, 0, 3, 7, 1e9], labels=["Tepat waktu", "Telat 0-3 hr", "Telat 3-7 hr", "Telat >7 hr"])
        h = x.groupby("kelompok", observed=True).review_score.mean()
        fig = style(go.Figure(go.Bar(x=h.index.astype(str), y=h.values, marker_color=[NEU, ACC, ACC, RED],
                                     text=[f"{v:.2f}" for v in h.values], textposition="outside")), 520)
        fig.update_layout(title="Skor ulasan menurut keterlambatan", yaxis_range=[0, 5])
        b.plotly_chart(fig, width="stretch")
    with t3:
        tbl = pd.DataFrame([
            ["GMV", fmt_brl(k["GMV"]), "-", "-"],
            ["AOV", f"R$ {fmt_n(k['AOV'])}", ">= 137", stat("", k["AOV"], 137, 125)],
            ["On-Time Rate", f"{fmt_n(k['ontime'], 1)}%", ">= 95%", stat("", k["ontime"], 95, 90)],
            ["Lama kirim median", f"{fmt_n(k['med'], 1)} hari", "<= 10 hari", stat("", k["med"], 10, 13, False)],
            ["Skor ulasan", fmt_n(k["skor"]), ">= 4,3", stat("", k["skor"], 4.3, 4.0)],
            ["Rasio ongkir", f"{fmt_n(k['ongkir'], 1)}%", "<= 16%", stat("", k["ongkir"], 16, 18, False)],
        ], columns=["KPI", "Nilai", "Target [ASUMSI]", "Status"])
        st.dataframe(tbl, hide_index=True, width="stretch")
        tl = dv[dv.is_late == 1]
        st.info(f"**Nilai penjualan pada pesanan terlambat:** {fmt_brl(tl.gmv.sum())} "
                f"({fmt_n(tl.gmv.sum() / max(dv.gmv.sum(), 1) * 100, 1)}% dari GMV). "
                "Ini angka historis, bukan estimasi kerugian.")

# ------------------------------------------------------------------ halaman 2
elif page.startswith("2"):
    st.title("Analisis & Uji Hipotesis")
    st.caption("Semua hasil adalah **korelasi pengamatan**, bukan bukti sebab-akibat.")
    x = od[od.valid & od.is_late.notna()].copy()
    h1, h2, h3, h4 = st.tabs(["H1 Keterlambatan → skor", "H2 Wilayah & penjual", "H3 Kategori produk", "H4 Konsistensi definisi"])
    with h1:
        r = x.groupby("is_late").review_score.agg(["mean", "count"]); r.index = ["Tepat waktu", "Terlambat"]
        c = st.columns(3)
        c[0].metric("Skor tepat waktu", fmt_n(r.loc["Tepat waktu", "mean"]))
        c[1].metric("Skor terlambat", fmt_n(r.loc["Terlambat", "mean"]), delta=f"{r.loc['Terlambat','mean']-r.loc['Tepat waktu','mean']:.2f}")
        bint = x.dropna(subset=["review_score"]).groupby("is_late").review_score.apply(lambda s: (s == 1).mean() * 100)
        c[2].metric("Bintang 1 (terlambat vs tepat)", f"{bint[1.0]:.1f}% vs {bint[0.0]:.1f}%")
        xs = x.dropna(subset=["review_score"])
        dist = xs.groupby(["is_late", "review_score"]).size().groupby(level=0).transform(lambda s: s / s.sum() * 100).reset_index(name="%")
        dist["grup"] = dist.is_late.map({0.0: "Tepat waktu", 1.0: "Terlambat"})
        fig = px.bar(dist, x="review_score", y="%", color="grup", barmode="group", color_discrete_map={"Tepat waktu": NEU, "Terlambat": RED},
                     title="Distribusi skor ulasan (%)")
        st.plotly_chart(style(fig).update_layout(showlegend=True), width="stretch")
    with h2:
        a, b = st.columns(2)
        s = x.groupby("state").is_late.agg(["mean", "size"]); s = s[s["size"] >= 500].sort_values("mean")
        fig = style(go.Figure(go.Bar(x=s["mean"] * 100, y=s.index, orientation="h", marker_color=[RED if v >= .12 else NEU for v in s["mean"]])), 480)
        fig.update_layout(title="Terlambat per negara bagian (%), n >= 500"); a.plotly_chart(fig, width="stretch")
        sp = x.groupby("seller_key").is_late.agg(["mean", "size"]); sp = sp[sp["size"] >= 30]
        fig = style(px.histogram(sp, x=sp["mean"] * 100, nbins=30, title=f"Sebaran % terlambat per penjual ({len(sp)} penjual, n >= 30)").update_traces(marker_color=NEU), 480)
        b.plotly_chart(fig, width="stretch")
        q = (sp["mean"].quantile([.25, .5, .75, .9]) * 100).round(1)
        st.write("Kuantil % terlambat per penjual:", q.rename({.25: "P25", .5: "P50", .75: "P75", .9: "P90"}).to_dict())
    with h3:
        ci = M["fact"][["order_id", "category_en"]].merge(od.loc[od.valid, ["order_id", "review_score"]], on="order_id").dropna()
        g = ci.groupby("category_en").review_score.agg(["mean", "size"]); g = g[g["size"] >= 500].sort_values("mean")
        sel = pd.concat([g.head(8), g.tail(5)])
        fig = style(go.Figure(go.Bar(x=sel["mean"], y=sel.index, orientation="h",
                                     marker_color=[RED if i < 2 else (ACC if i < 5 else NEU) for i in range(len(sel))])), 480)
        fig.update_layout(title="Skor ulasan per kategori (terendah dan tertinggi, n >= 500)", xaxis_range=[0, 5])
        st.plotly_chart(fig, width="stretch")
    with h4:
        st.markdown("Definisi 'terlambat' yang berbeda menghasilkan angka berbeda. Lihat halaman **6** untuk perbandingan lengkap.")
        st.dataframe(M["defs"].round(2), width="stretch")

# ------------------------------------------------------------------ halaman 3
elif page.startswith("3"):
    st.title("Profiling Data")
    R = load(data_dir)
    st.dataframe(pd.DataFrame({"baris": {k: len(v) for k, v in R.items()}, "kolom": {k: v.shape[1] for k, v in R.items()}}), width="stretch")
    miss = [{"tabel": n, "kolom": c, "hilang (%)": round(v, 2)} for n, df in R.items() for c, v in (df.isna().mean() * 100).items() if v > 0]
    st.subheader("Nilai hilang"); st.dataframe(pd.DataFrame(miss), hide_index=True, width="stretch")
    o = R["orders"]
    a, b = st.columns(2)
    pm = o.groupby(o.order_purchase_timestamp.dt.to_period("M").astype(str)).size().reset_index(name="pesanan")
    a.plotly_chart(style(px.bar(pm, x="order_purchase_timestamp", y="pesanan", title="Pesanan per bulan (awal 2016 dan akhir 2018 parsial)").update_traces(marker_color=NEU)), width="stretch")
    sc = o.order_status.value_counts().reset_index(); sc.columns = ["status", "jumlah"]
    b.plotly_chart(style(px.bar(sc, x="jumlah", y="status", orientation="h", title="Status pesanan").update_traces(marker_color=NEU)), width="stretch")
    st.caption(f"Rentang tanggal beli: {o.order_purchase_timestamp.min():%d %b %Y} sampai {o.order_purchase_timestamp.max():%d %b %Y}")

# ------------------------------------------------------------------ halaman 4
elif page.startswith("4"):
    st.title("Mutu Data & Pembersihan")
    st.subheader("Temuan uji mutu"); st.dataframe(M["mutu"].to_frame(), width="stretch")
    st.subheader("Aturan pembersihan: sebelum dan sesudah")
    nr = M["n_rev"]
    st.dataframe(pd.DataFrame([
        ["Ulasan (baris)", str(nr[0]), str(nr[1]), "Ambil ulasan terbaru per pesanan"],
        ["Pesanan anomali tanggal", str(len(M["rej"])), str(len(M["rej"])), "Dicatat di tabel penolakan, tidak diperbaiki buatan"],
        ["Produk tanpa kategori", str(int(M["mutu"]["produk tanpa kategori"])), "0 (diisi)", "Diisi `tidak_diketahui`"],
        ["Pembayaran janggal", str(int(M["mutu"]["pembayaran <= 0"] + M["mutu"]["pembayaran not_defined"])), "ditandai (flag)", "Flag, tidak dihapus"],
    ], columns=["Item", "Sebelum", "Sesudah", "Aturan"]), hide_index=True, width="stretch")
    st.subheader("Tabel penolakan"); st.dataframe(M["rej"], hide_index=True, width="stretch")

# ------------------------------------------------------------------ halaman 5
elif page.startswith("5"):
    st.title("Model Bintang")
    st.markdown("""
```
                dim_date (beli / terima / estimasi)
                      |
dim_customer --- fact_order_item --- dim_seller
                      |
                 dim_product         (+ dim_order_status, fact_review terpisah)
```
Grain `fact_order_item` = **satu baris per item pesanan**. Ulasan dan pembayaran dipisah agar tidak terjadi *fan-out* (penghitungan ganda).""")
    st.subheader("Uji rekonsiliasi & integritas")
    st.dataframe(pd.Series({k: "YA" if v else "TIDAK" for k, v in M["recon"].items()}, name="lolos").to_frame(), width="stretch")
    t = st.selectbox("Pratinjau tabel", ["fact_order_item"] + list(M["dims"]))
    df = M["fact"] if t == "fact_order_item" else M["dims"][t]
    st.caption(f"{len(df):,} baris".replace(",", ".")); st.dataframe(df.head(200), width="stretch")

# ------------------------------------------------------------------ halaman 6
else:
    st.title("Perbandingan Definisi 'Terlambat'")
    st.dataframe(M["defs"].round(2), width="stretch")
    d = M["defs"]
    st.warning(f"Selisih {int(d.pesanan_terlambat.iloc[0] - d.pesanan_terlambat.iloc[1]):,} pesanan "
               f"({d.persen.iloc[0] - d.persen.iloc[1]:.2f} poin persen) hanya karena definisi. Kelompok perlu menyepakati satu definisi dan mencatatnya di laporan.".replace(",", "."))
    st.caption("Ubah definisi di sidebar untuk melihat seluruh KPI dan grafik ikut berubah.")

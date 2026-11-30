import streamlit as st
import pandas as pd
import os
import io
from datetime import date
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib.backends.backend_pdf import PdfPages
import plotly.express as px

# --- GOOGLE SHEETS CONFIG - FILL ON YOUR COMPUTER ONLY ---
# DO NOT SHARE THIS FILE WITH KEYS
SHEET_ID = "PASTE_YOUR_SHEET_ID_HERE"
KEY_FILE = "service_account.json"      # <-- Must be in same folder as app.py
USE_GOOGLE_SHEETS = False

# Try to connect to Google Sheets
gs_client = None
gs_sheet = None
if USE_GOOGLE_SHEETS and os.path.exists(KEY_FILE) and SHEET_ID != "PASTE_YOUR_SHEET_ID_HERE":
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        scope = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_file(KEY_FILE, scopes=scope)
        gs_client = gspread.authorize(creds)
        gs_sheet = gs_client.open_by_key(SHEET_ID)
    except Exception as e:
        gs_client = None
        gs_sheet = None

def sheets_available():
    return gs_sheet is not None

def load_from_sheets():
    # Reads Production Log tab from Google Sheets
    try:
        ws = gs_sheet.worksheet("Production Log")
        records = ws.get_all_records()
        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)
    except Exception:
        return pd.DataFrame()

def save_to_sheets(row_dict):
    # Appends one row to Production Log tab
    try:
        ws = gs_sheet.worksheet("Production Log")
        ws.append_row([
            row_dict["Date"], row_dict["Line"], row_dict["Product"], row_dict["Shift"],
            row_dict["Produced"], row_dict["Waste"], row_dict["Downtime (mins)"],
            row_dict["Reason"], row_dict["Status"], row_dict["Confirmed_By"]
        ])
        return True
    except Exception:
        return False

def update_sheets_from_df(df_full):
    # Overwrites Production Log tab with full DataFrame (used after Manager confirms)
    try:
        ws = gs_sheet.worksheet("Production Log")
        ws.clear()
        ws.append_row(["Date","Line","Product","Shift","Produced","Waste","Downtime (mins)","Reason","Status","Confirmed_By"])
        for _, r in df_full.iterrows():
            ws.append_row([str(r["Date"]), r["Line"], r["Product"], r["Shift"], int(r["Produced"]), int(r["Waste"]), int(r["Downtime (mins)"]), r["Reason"], r.get("Status","Pending"), r.get("Confirmed_By","")])
        return True
    except Exception:
        return False

st.set_page_config(page_title="OOD Production Dashboard", page_icon="🏭", layout="wide")

# --- LOGIN SYSTEM ---
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False
    st.session_state["username"] = ""
    st.session_state["role"] = ""

# CHANGE THESE PASSWORDS BEFORE DEMO - on your computer only
USERS = {
    "admin": {"password": "admin123", "role": "Admin"},
    "operator1": {"password": "1234", "role": "Operator"},
    "manager": {"password": "manager123", "role": "Manager"},
}

if not st.session_state["logged_in"]:
    st.title("🔐 OOD Production Dashboard - Login")
    st.caption("Demo for Beverage Plant - Built by Owaa Olang")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    if st.button("Login"):
        if username in USERS and USERS[username]["password"] == password:
            st.session_state["logged_in"] = True
            st.session_state["username"] = username
            st.session_state["role"] = USERS[username]["role"]
            st.rerun()
        else:
            st.error("Wrong username or password")
    st.stop()

ROLE = st.session_state["role"]

st.sidebar.write(f"Logged in as: **{st.session_state['username']}**")
st.sidebar.write(f"Role: **{ROLE}**")
if sheets_available():
    st.sidebar.success("✅ Connected to Google Sheets")
else:
    st.sidebar.warning("⚠️ Sheets not connected - using local CSV")
if st.sidebar.button("🚪 Logout"):
    st.session_state["logged_in"] = False
    st.rerun()

# --- OOD THEME - ONE SIDEBAR ONLY ---
st.markdown("""
<style>
    .stApp { background-color: #FFFFFF; }
    h1 { color: #F40009 !important; }
    h2, h3 { color: #1E1E1E !important; }
    [data-testid="stMetricValue"] { color: #F40009 !important; font-size: 32px !important; }
    [data-testid="stMetricLabel"] { color: #1E1E1E !important; }
    .stButton>button, .stDownloadButton>button {
        background-color: #F40009; color: white; border-radius: 10px; border: none;
    }
    [data-testid="stSidebar"] { background-color: #F40009 !important; }
    [data-testid="stSidebar"] * { color: white !important; }
    [data-testid="stSidebar"] input { background-color: white !important; color: black !important; }
</style>
""", unsafe_allow_html=True)

# --- DAILY DATA ENTRY - ONE FORM ONLY ---
DATA_FILE = "production_log.csv"

st.header("📝 Enter Daily Production Data")
st.info("Operators: Enter ONLY your Line and Shift. Do NOT type Waste % - it is calculated automatically.")

with st.form("entry_form", clear_on_submit=True):
    col1, col2 = st.columns(2)
    with col1:
        entry_date = st.date_input("Date", value=date.today())
        shift = st.selectbox("Shift", ["Morning (06:00 - 18:00)", "Night (18:00 - 06:00)"])
        line = st.selectbox("Production Line", ["Line 1 - PET", "Line 2 - Glass", "Line 3 - Cans"])
    with col2:
        if line == "Line 1 - PET":
            product = st.selectbox("Product", ["Cola 500ml PET", "Orange 500ml PET", "Lemon-Lime 500ml PET", "Cola 1.5L PET"])
        elif line == "Line 2 - Glass":
            product = st.selectbox("Product", ["Cola 300ml Glass", "Orange 300ml Glass", "Lemon-Lime 300ml Glass", "Malt 300ml Glass"])
        else:
            product = st.selectbox("Product", ["Cola 330ml Can", "Orange 330ml Can", "Lemon-Lime 330ml Can"])
        produced = st.number_input("Total Produced (Bottles/Cans)", min_value=0, step=100)
        waste = st.number_input("Waste Bottles/Cans", min_value=0, step=10)
        downtime = st.number_input("Downtime (Mins)", min_value=0, step=5)
        reason = st.selectbox("Main Downtime Reason", ["None", "Power Cut", "Filler Jam / Breakdown", "Changeover", "No Material / Shortage", "Labeller Issue", "Quality Hold"])
    submitted = st.form_submit_button("✅ Save Entry")

if submitted:
    if produced == 0:
        st.error("Produced cannot be 0")
    elif waste > produced:
        st.error("Waste cannot be more than Produced")
    elif entry_date > date.today():
        st.error("Date cannot be in the future")
    else:
        csv_shift = "Day" if "Morning" in shift else "Night"
        new_dict = {
            "Date": str(entry_date), "Line": line, "Product": product, "Shift": csv_shift,
            "Produced": produced, "Waste": waste, "Downtime (mins)": downtime,
            "Reason": reason, "Status": "Pending", "Confirmed_By": ""
        }
        new_row = pd.DataFrame([new_dict])
        # Check duplicate - from Sheets if available, else CSV
        if sheets_available():
            old = load_from_sheets()
        elif os.path.exists(DATA_FILE):
            old = pd.read_csv(DATA_FILE)
        else:
            old = pd.DataFrame()
        duplicate = False
        if not old.empty and "Date" in old.columns:
            duplicate = ((old["Date"].astype(str) == str(entry_date)) & (old["Shift"] == csv_shift) & (old["Line"] == line)).any()
        if duplicate:
            st.warning("Duplicate entry! Already exists.")
        else:
            # Save to Sheets + local backup
            if sheets_available():
                save_to_sheets(new_dict)
            if os.path.exists(DATA_FILE):
                new_row.to_csv(DATA_FILE, mode="a", header=False, index=False)
            else:
                new_row.to_csv(DATA_FILE, index=False)
            st.success("Saved! Waiting for Manager")

# --- OPERATOR STOP HERE ---
if ROLE == "Operator":
    st.info("✅ Entry saved! Your entry is waiting for Manager to confirm.")
    st.stop()

# --- MANAGER / ADMIN REVIEW ---
st.subheader("✅ Manager Review - Edit & Confirm")
if sheets_available():
    df_review = load_from_sheets()
elif os.path.exists(DATA_FILE):
    df_review = pd.read_csv(DATA_FILE)
else:
    df_review = pd.DataFrame()

if not df_review.empty:
    if "Status" not in df_review.columns:
        df_review["Status"] = "Pending"
    if "Confirmed_By" not in df_review.columns:
        df_review["Confirmed_By"] = ""
    pending_df = df_review[df_review["Status"] == "Pending"].copy()
    if pending_df.empty:
        st.success("All entries confirmed! Nothing pending 🎉")
    else:
        st.info(f"{len(pending_df)} entries waiting for confirmation")
        edited_pending = st.data_editor(
            pending_df, num_rows="fixed", use_container_width=True, key="manager_editor",
            column_config={
                "Date": st.column_config.TextColumn("Date", disabled=True),
                "Line": st.column_config.TextColumn("Line", disabled=True),
                "Shift": st.column_config.TextColumn("Shift", disabled=True),
                "Product": st.column_config.TextColumn("Product", disabled=True),
                "Status": st.column_config.TextColumn("Status", disabled=True),
                "Confirmed_By": st.column_config.TextColumn("Confirmed_By", disabled=True),
                "Produced": st.column_config.NumberColumn("Produced", format="%d"),
                "Waste": st.column_config.NumberColumn("Waste", format="%d"),
                "Downtime (mins)": st.column_config.NumberColumn("Downtime (mins)", format="%d"),
            }
        )
        if st.button("✅ Confirm Selected Entries", type="primary"):
    # FIX: Force text columns to text BEFORE writing name into them
            for col in ["Status", "Confirmed_By", "Confirmed_Date"]:
                if col in df_review.columns:
                    df_review[col] = df_review[col].astype("object")

            for idx, row in edited_pending.iterrows():
                df_review.loc[idx, ["Produced", "Waste", "Downtime (mins)"]] = row[["Produced", "Waste", "Downtime (mins)"]]
                df_review.loc[idx, "Status"] = "Confirmed"
                df_review.loc[idx, "Confirmed_By"] = st.session_state['username']
                df_review.loc[idx, "Confirmed_Date"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
            df_review.to_csv(DATA_FILE, index=False)
            if sheets_available():
                update_sheets_from_df(df_review)
            st.success("Confirmed! Entries are now locked.")
            st.rerun()
    confirmed_count = (df_review["Status"] == "Confirmed").sum()
    st.caption(f"✅ Confirmed: {confirmed_count} | 🟡 Pending: {len(pending_df)}")
else:
    st.info("No entries yet.")

# --- DASHBOARD ---
st.markdown("<h1>🏭 OOD Production & Waste Dashboard</h1>", unsafe_allow_html=True)
st.markdown("**Taste the data. Find where the waste is. | Demo for Beverage Plant**")

uploaded = st.file_uploader("Upload production_log.csv", type="csv")
if uploaded is not None:
    df = pd.read_csv(uploaded, on_bad_lines='skip')
elif sheets_available() and not load_from_sheets().empty:
    df = load_from_sheets()
elif os.path.exists(DATA_FILE):
    df = pd.read_csv(DATA_FILE, on_bad_lines='skip')
else:
    st.warning("No data yet. Enter data above or upload a CSV.")
    st.stop()

df.columns = [c.strip() for c in df.columns]
rename_map = {"Waste_Bottles": "Waste", "Waste_Units": "Waste", "Downtime_Reason": "Reason", "Downtime_Mins": "Downtime (mins)", "Produced_Bottles": "Produced", "Produced_Units": "Produced"}
df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

for col in ["Produced", "Waste", "Downtime (mins)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors='coerce')
df = df.dropna(subset=[c for c in ["Produced", "Waste"] if c in df.columns])
if df.empty:
    st.warning("No valid rows after cleaning.")
    st.stop()

if ROLE == "Admin":
    cost_per_min = st.sidebar.number_input("Cost per minute of downtime (UGX)", value=5000, min_value=0, step=500)
else:
    cost_per_min = 5000
df['Cost (UGX)'] = df['Downtime (mins)'] * cost_per_min

st.sidebar.header("Filters")
df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
df = df.dropna(subset=['Date'])
min_date = df['Date'].min().date()
max_date = df['Date'].max().date()
st.sidebar.write("Start Date")
start_date = st.sidebar.date_input("Start", value=min_date, min_value=min_date, max_value=max_date, label_visibility="collapsed")
st.sidebar.write("End Date")
end_date = st.sidebar.date_input("End", value=max_date, min_value=min_date, max_value=max_date, label_visibility="collapsed")
st.sidebar.markdown("### Production")
morning = st.sidebar.number_input("Morning Shift Cartons", value=25000)
night = st.sidebar.number_input("Night Shift Cartons", value=30000)
bottles_per_carton = st.sidebar.number_input("Bottles per Carton", value=24)
cost_per_bottle = st.sidebar.number_input("Cost per Bottle (UGX)", value=1200)
df = df[(df['Date'].dt.date >= start_date) & (df['Date'].dt.date <= end_date)]

all_lines = sorted(df['Line'].dropna().unique().tolist())
selected_lines = st.sidebar.multiselect("Select Production Line", options=all_lines, default=all_lines)
df = df[df['Line'].isin(selected_lines)]

total_cartons_per_day = morning + night
num_days = df['Date'].nunique() if len(df) > 0 else 1
total_cartons = total_cartons_per_day * num_days
total_bottles = total_cartons * bottles_per_carton
production_value = total_bottles * cost_per_bottle
total_waste_cost = df['Cost (UGX)'].sum()
waste_pct = (total_waste_cost / (production_value + total_waste_cost) * 100) if production_value > 0 else 0
df['Waste_Pct'] = (df['Waste'] / df['Produced'] * 100).round(2)
df['Downtime_Mins'] = df['Downtime (mins)']

overall_waste = df['Waste_Pct'].mean()
line2_data = df[df['Line'].str.contains("Line 2", na=False)]
line2_waste = line2_data['Waste_Pct'].mean() if not line2_data.empty else 0
if line2_waste > 1.5:
    st.error(f"⚠️ ALERT: Line 2 - Glass Waste is {line2_waste:.2f}% — ABOVE 1.5% TARGET! Check Bottle-Filling immediately.")
elif overall_waste > 1.5:
    st.warning(f"⚠️ WARNING: Overall Waste is {overall_waste:.2f}% — Above Target")
else:
    st.success(f"✅ All Good: Waste is {overall_waste:.2f}% — Within Target")

line_filter = st.selectbox("Select Line", ["All Lines"] + list(df['Line'].unique()))
reason_filter = st.selectbox("Select Downtime Reason", ["All Reasons"] + list(df['Reason'].unique()))
if line_filter != "All Lines":
    df = df[df['Line'] == line_filter]
if reason_filter != "All Reasons":
    df = df[df['Reason'] == reason_filter]
stage = st.selectbox("Select Waste Stage", ["All Stages"] + list(df['Reason'].unique()))
if stage != "All Stages":
    df = df[df['Reason'] == stage]

st.subheader("Waste by Stage - Where is money lost?")
st.bar_chart(df.groupby('Reason')['Waste'].sum(), color="#F40009")

st.subheader("⏱️ Downtime by Day - All Days of the Week")
df['Day'] = df['Date'].dt.day_name()
day_order = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
daily_downtime = df.groupby(['Day','Reason'])['Downtime_Mins'].sum().reset_index()
daily_downtime['Day'] = pd.Categorical(daily_downtime['Day'], categories=day_order, ordered=True)
daily_downtime = daily_downtime.sort_values('Day')
fig_downtime = px.bar(daily_downtime, x='Day', y='Downtime_Mins', color='Reason', text='Downtime_Mins', title='Downtime by Day - Minutes on Top', category_orders={'Day': day_order})
fig_downtime.update_layout(yaxis_title='Downtime (mins)', xaxis_title='Day', uniformtext_minsize=10)
fig_downtime.update_traces(texttemplate='%{text}', textposition='outside')
st.plotly_chart(fig_downtime, width="stretch")

total_cost = df['Cost (UGX)'].sum()
cost_by_reason = df.groupby('Reason')['Cost (UGX)'].sum()
if waste_pct < 1.5:
    st.success(f"✅ Waste %: {waste_pct:.2f}% - EXCELLENT! Under Target")
else:
    st.error(f"🚨 Waste %: {waste_pct:.2f}% - OVER TARGET! Action Needed")
if ROLE == "Admin":
    st.metric("💰 Total Cost of Downtime (selected filters)", f"UGX {total_cost:,.0f}")
st.metric("Total Bottles Produced", f"{total_bottles:,}")
if ROLE == "Admin":
    st.metric("Total Production Value", f"UGX {production_value:,}")
    col1, col2 = st.columns(2)
    for col, (r, c) in zip([col1, col2], cost_by_reason.items()):
        with col:
            st.metric(f"🔴 {r}", f"UGX {c:,.0f}")
    cost_table = cost_by_reason.reset_index()
    cost_table.columns = ['Downtime Reason', 'Cost (UGX)']
    cost_table['Cost (UGX)'] = cost_table['Cost (UGX)'].apply(lambda x: f"UGX {x:,.0f}")
    st.dataframe(cost_table, width="stretch", hide_index=True)

total_downtime = df['Downtime_Mins'].sum()
top_reason = df.groupby('Reason')['Downtime_Mins'].sum().idxmax()
top_reason_mins = df.groupby('Reason')['Downtime_Mins'].sum().max()
worst_day = df.groupby('Day')['Downtime_Mins'].sum().idxmax()
worst_day_mins = df.groupby('Day')['Downtime_Mins'].sum().max()
st.markdown(f"Total downtime is **{total_downtime:,.0f} mins ({total_downtime/60:.1f} hours)**. Biggest cause is **{top_reason} — {top_reason_mins:,.0f} mins**. Worst day is **{worst_day} — {worst_day_mins:,.0f} mins**.")

st.markdown("---")
st.subheader("📅 Weekly & Monthly Summary")
df['Week'] = df['Date'].dt.to_period('W').apply(lambda r: r.start_time.date())
df['Month'] = df['Date'].dt.to_period('M').astype(str)
today = df['Date'].max()
week_start = today - pd.Timedelta(days=today.weekday())
month_start = today.replace(day=1)
week_df = df[df['Date'] >= week_start]
month_df = df[df['Date'] >= month_start]
if week_df.empty:
    week_df = df
if month_df.empty:
    month_df = df
w_prod = week_df['Produced'].sum(); w_waste = week_df['Waste'].sum(); w_down = week_df['Downtime (mins)'].sum()
w_pct = (w_waste / w_prod * 100) if w_prod > 0 else 0; w_money = w_waste * 1500
m_prod = month_df['Produced'].sum(); m_waste = month_df['Waste'].sum(); m_down = month_df['Downtime (mins)'].sum()
m_pct = (m_waste / m_prod * 100) if m_prod > 0 else 0; m_money = m_waste * 1500

st.subheader("📊 This Week")
if ROLE == "Admin":
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Production", f"{w_prod:.0f} bottles"); c2.metric("Waste %", f"{w_pct:.2f}%"); c3.metric("Money Lost", f"{w_money:.0f} UGX"); c4.metric("Downtime", f"{w_down:.0f} mins")
else:
    c1, c2, c3 = st.columns(3)
    c1.metric("Production", f"{w_prod:.0f} bottles"); c2.metric("Waste %", f"{w_pct:.2f}%"); c3.metric("Downtime", f"{w_down:.0f} mins")
st.subheader("📊 This Month")
if ROLE == "Admin":
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Production", f"{m_prod:.0f} bottles"); c6.metric("Waste %", f"{m_pct:.2f}%"); c7.metric("Money Lost", f"{m_money:.0f} UGX"); c8.metric("Downtime", f"{m_down:.0f} mins")
else:
    c5, c6, c7 = st.columns(3)
    c5.metric("Production", f"{m_prod:.0f} bottles"); c6.metric("Waste %", f"{m_pct:.2f}%"); c7.metric("Downtime", f"{m_down:.0f} mins")

df['Week'] = df['Date'].dt.strftime('%Y-W%U')
df['Month'] = df['Date'].dt.strftime('%Y-%m')
st.markdown("### 📊 Week by Week Trend")
weekly = df.groupby('Week').agg(Total_Produced=('Produced', 'sum'), Total_Waste=('Waste', 'sum')).reset_index()
weekly['waste %'] = (weekly['Total_Waste'] / weekly['Total_Produced'] * 100).round(2)
weekly['Money Lost (UGX)'] = (weekly['Total_Waste'] * 1500).astype(int)
weekly = weekly.sort_values('Week', ascending=False)
if ROLE == "Manager":
    st.dataframe(weekly.drop(columns=["Money Lost (UGX)"], errors="ignore"), width='stretch')
else:
    st.dataframe(weekly, width='stretch')
st.markdown("### 📊 Month by Month Trend")
monthly = df.groupby('Month').agg(Total_Produced=('Produced', 'sum'), Total_Waste=('Waste', 'sum')).reset_index()
monthly['Waste %'] = (monthly['Total_Waste'] / monthly['Total_Produced'] * 100).round(2)
monthly['Money Lost (UGX)'] = (monthly['Total_Waste'] * 1500).astype(int)
monthly = monthly.sort_values('Month', ascending=False)
if ROLE in ["Manager", "Admin", "CEO"]:
    if len(monthly) >= 2:
        curr_prod = monthly.iloc[0]["Total_Produced"]; prev_prod = monthly.iloc[1]["Total_Produced"]
        curr_money = monthly.iloc[0]["Money Lost (UGX)"]; prev_money = monthly.iloc[1]["Money Lost (UGX)"]
        growth_prod = (curr_prod - prev_prod) / prev_prod * 100 if prev_prod != 0 else 0
        growth_money = (curr_money - prev_money) / prev_money * 100 if prev_money != 0 else 0
        this_m = monthly.iloc[0]["Month"]; last_m = monthly.iloc[1]["Month"]
    else:
        growth_prod = 0; growth_money = 0; last_m = "prev"; this_m = "Curr"
    st.subheader("📈 Growth / Decline vs Last Month")
    g1, g2 = st.columns(2)
    g1.metric("Production Growth", f"{growth_prod:+.1f}%", delta=f"{this_m} vs {last_m}")
    g2.metric("Money Lost Growth", f"{growth_money:+.1f}%", delta=f"{this_m} vs {last_m}")
    latest_date = df['Date'].max()
    st.caption(f"Note: {latest_date.strftime('%B %Y')} is still incomplete (data up to {latest_date.strftime('%d %b')}). Compare daily average below for a fair view.")
    latest_period = df['Date'].max().to_period('M')
    latest_data = df[df['Date'].dt.to_period('M') == latest_period]
    days_so_far = latest_data['Date'].nunique()
    avg_daily_prod = latest_data['Produced'].sum() / days_so_far if days_so_far else 0
    projected_full_month = avg_daily_prod * latest_period.days_in_month
    prev_month_total = monthly.iloc[1]["Total_Produced"] if len(monthly) >= 2 else 0
    prev_month_name = monthly.iloc[1]["Month"] if len(monthly) >= 2 else "Prev"
    proj_vs_prev_pct = (projected_full_month - prev_month_total) / prev_month_total * 100 if prev_month_total else 0
    st.subheader("📅 Daily Average & Projection")
    d1, d2, d3 = st.columns(3)
    d1.metric("Avg Daily Production", f"{avg_daily_prod:,.0f}", f"over {days_so_far} days")
    d2.metric("Projected Full Month", f"{projected_full_month:,.0f}", delta=f"{proj_vs_prev_pct:+.1f}% vs {prev_month_name}")
    d3.metric("Days in Month", f"{latest_period.days_in_month} days", f"{days_so_far} days so far")
    latest_prod_so_far = latest_data['Produced'].sum()
    remaining_days = latest_period.days_in_month - days_so_far
    needed_to_beat = prev_month_total - latest_prod_so_far
    target_daily = needed_to_beat / remaining_days if remaining_days > 0 else 0
    if target_daily <= avg_daily_prod:
        st.success(f"✅ On track! Need only **{target_daily:,.0f} bottles/day** for the next **{remaining_days} days** to beat {prev_month_name} ({prev_month_total:,.0f} bottles). Current pace is {avg_daily_prod:,.0f}/day — you're ahead!")
    else:
        st.warning(f"🎯 TARGET: Need **{target_daily:,.0f} bottles/day** for the next **{remaining_days} days** to beat {prev_month_name} ({prev_month_total:,.0f} bottles). Current pace is {avg_daily_prod:,.0f}/day.")

st.markdown("**Daily Trend - Waste % by Line**")
daily_line = df.groupby(['Date', 'Line'])['Waste_Pct'].mean().reset_index()
daily_pivot = daily_line.pivot(index='Date', columns='Line', values='Waste_Pct')
st.line_chart(daily_pivot)

if ROLE == "Admin":
    line_waste = df.groupby('Line')['Waste_Pct'].mean()
    worst_line = line_waste.idxmax(); worst_line_waste = line_waste.max()
    target = st.slider(f"If {worst_line} improves to:", 0.0, float(worst_line_waste), float(worst_line_waste))
    avg_line_waste = line_waste.mean()
    new_overall = avg_line_waste - ((worst_line_waste - target) / len(line_waste))
    bottle_price = 900; total_wasted = df['Waste'].sum(); money_lost = total_wasted * bottle_price
    new_money_lost = money_lost * (new_overall / avg_line_waste) if avg_line_waste else 0
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Produced", f"{df['Produced'].sum():,}")
    if new_overall < 1.5:
        col2.success(f"✅ Waste %: {new_overall:.2f}% - EXCELLENT!")
    else:
        col2.error(f"🚨 Waste %: {new_overall:.2f}% - OVER TARGET!")
    col3.metric("💰 Money Lost", f"UGX {new_money_lost:,.0f}")

plt.rcParams['figure.facecolor'] = 'white'; plt.rcParams['axes.facecolor'] = 'white'
st.markdown("---"); st.subheader("📊 Waste Charts - Printable Version")
if ROLE == "Admin":
    st.markdown("### 💰 Money Lost by Line (UGX)")
    df['Money_Lost_Row'] = df['Waste'] * 900
    money_by_line = df.groupby('Line')['Money_Lost_Row'].sum().sort_values(ascending=False)
    fig2, ax2 = plt.subplots(figsize=(8, 4))
    colors2 = ['#E30613' if 'Line 2' in str(x) else '#1DB954' for x in money_by_line.index]
    bars2 = ax2.bar(money_by_line.index, money_by_line.values, color=colors2, edgecolor='black', linewidth=0.8)
    ax2.set_ylabel("UGX Lost"); ax2.set_title("Money Lost by Line - Line 2 is Eating the Money!", fontweight='bold')
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f}"))
    ax2.set_ylim(0, money_by_line.max() * 1.2); ax2.grid(axis='y', linestyle='--', alpha=0.4)
    for bar in bars2:
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 500000, f"{bar.get_height():,.0f}", ha='center', fontweight='bold', fontsize=9)
    st.pyplot(fig2)

st.markdown("### Total Produced vs Wasted (in Thousands)")
prod_waste = df.groupby('Line')[['Produced', 'Waste']].sum() / 1000
fig3, ax3 = plt.subplots(figsize=(8, 4))
prod_waste.plot(kind='bar', ax=ax3, color=['#0B5ED7', '#E30613'], edgecolor='black', linewidth=0.8)
ax3.set_ylabel("Bottles (in Thousands)"); ax3.set_title("Produced vs Wasted by Line - Wasted is tiny vs Produced", fontweight='bold')
ax3.grid(axis='y', linestyle='--', alpha=0.4); ax3.legend(["Produced (000s)", "Wasted (000s)"])
st.pyplot(fig3)

# --- PDF REPORTS ---
st.markdown("### 📥 Download Full Report as PDF")
st.caption("This SAVES to Downloads - no print window, no Ctrl+P!")

def add_header(fig):
    pdf_start_txt = pd.to_datetime(df['Date']).min().strftime("%d %b %Y")
    pdf_end_txt = pd.to_datetime(df['Date']).max().strftime("%d %b %Y")
    header_text = " OOD Production Dashboard | Waste & Downtime Report | " + pdf_start_txt + " to " + pdf_end_txt + " "
    fig.text(0.5, 0.96, header_text, ha='center', va='center', fontsize=10, fontweight='bold', color='white', bbox=dict(boxstyle="square,pad=0.6", facecolor="#E30613", edgecolor="#E30613"))
    fig.tight_layout(rect=[0, 0, 1, 0.93])

def add_ood_footer(pdf):
    try:
        import datetime as _dt
        pdf.set_y(-25)
        pdf.set_font('Arial','I',9)
        pdf.cell(0,6,'Generated: ' + _dt.datetime.now().strftime('%d %b %Y %H:%M') + ' | OOD Production Dashboard', ln=True, align='C')
        pdf.set_font('Arial','B',11)
        pdf.cell(0,7,'OOD - Tasty and Healthy', ln=True, align='C')
        pdf.set_font('Arial','',8)
        pdf.cell(0,5,'Tasty and Healthy - Quality You Can Trust', ln=True, align='C')
    except Exception as e:
        print('footer error', e)

def make_pdf():
    downtime_by_line = df.groupby('Line')['Downtime_Mins'].sum()
    waste_by_line = df.groupby('Line')['Waste'].sum()
    total_downtime = df['Downtime_Mins'].sum(); total_waste = df['Waste'].sum(); total_cost_local = df['Cost (UGX)'].sum()
    total_production = pd.to_numeric(df['Produced'], errors='coerce').sum(); cost_per_bottle_local = 1200; total_amount = total_production * cost_per_bottle_local
    cost_by_reason_local = df.groupby('Reason')['Cost (UGX)'].sum(); cost_by_line_local = df.groupby('Line')['Cost (UGX)'].sum().sort_values(ascending=False)
    start_date = pd.to_datetime(df['Date']).min().strftime('%d %b %Y'); end_date = pd.to_datetime(df['Date']).max().strftime('%d %b %Y'); date_range = f"{start_date} to {end_date}"
    top_line = cost_by_line_local.idxmax(); top_cost = cost_by_line_local.max(); top_pct = top_cost / total_cost_local * 100 if total_cost_local else 0
    top_downtime_line = downtime_by_line.idxmax(); top_waste_line = waste_by_line.idxmax(); top_reason = cost_by_reason_local.idxmax()
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        fig0, ax0 = plt.subplots(figsize=(8, 5)); ax0.axis('off')
        ax0.add_patch(plt.Rectangle((0, 0.75), 1, 0.25, color='#E30613', transform=ax0.transAxes, clip_on=False))
        ax0.text(0.5, 0.90, "OOD Production Dashboard", ha='center', va='center', fontsize=24, fontweight='bold', color='white', transform=ax0.transAxes)
        ax0.text(0.5, 0.80, "Waste & Downtime Report - Full Report", ha='center', va='center', fontsize=12, color='white', transform=ax0.transAxes)
        pdf_start = pd.to_datetime(df['Date']).min().strftime('%d %b %Y'); pdf_end = pd.to_datetime(df['Date']).max().strftime('%d %b %Y')
        ax0.text(0.5, 0.65, f"Date Range: {pdf_start} to {pdf_end}", ha='center', va='center', fontsize=13, fontweight='bold', transform=ax0.transAxes)
        ax0.text(0.5, 0.55, f"Total Downtime: {total_downtime:,.0f} mins | Total Cost: UGX {total_cost_local:,.0f}", ha='center', va='center', fontsize=12, transform=ax0.transAxes)
        ax0.text(0.5, 0.48, f"Total Waste: {total_waste:.0f} bottles", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.41, f"Total Production: {total_production:,.0f} bottles", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.34, f"Total Amount: UGX {total_amount:,.0f}", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.27, f"Most Affected Line: {downtime_by_line.idxmax()} ({downtime_by_line.max():.0f} mins)", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.20, f"Biggest Cause: {cost_by_reason_local.idxmax()} at UGX {cost_by_reason_local.max():,.0f}", ha='center', va='center', fontsize=14)
        pdf.savefig(fig0); plt.close(fig0)
        f1, a1 = plt.subplots(figsize=(8, 4)); c1 = ['#E30613' if 'Line 2' in str(x) else '#1DB954' for x in downtime_by_line.index]
        a1.bar(downtime_by_line.index, downtime_by_line.values, color=c1); a1.set_ylabel("Minutes"); a1.set_title(f"Downtime by Line - {top_downtime_line} is Most Affected!", fontweight='bold')
        a1.set_ylim(0, downtime_by_line.max()*1.2); a1.grid(axis='y', linestyle='--', alpha=0.4)
        for i, v in enumerate(downtime_by_line.values):
            a1.text(i, v+20, f"{v:,.0f} mins", ha='center', fontweight='bold')
        add_header(f1); pdf.savefig(f1); plt.close(f1)
        f2, a2 = plt.subplots(figsize=(8, 4)); c2 = ['#E30613' if x == top_reason else '#0B5ED7' for x in cost_by_reason_local.index]
        a2.bar(cost_by_reason_local.index, cost_by_reason_local.values, color=c2); a2.set_ylabel("UGX"); a2.set_title(f"Downtime by Reason - Top Cause: {top_reason} - {date_range}", fontweight='bold')
        a2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f}")); a2.set_ylim(0, cost_by_reason_local.max()*1.2); a2.grid(axis='y', linestyle='--', alpha=0.4)
        for i, v in enumerate(cost_by_reason_local.values):
            a2.text(i, v+100000, f"UGX {v:,.0f}", ha='center', fontweight='bold', fontsize=9)
        add_header(f2); pdf.savefig(f2); plt.close(f2)
        f3, a3 = plt.subplots(figsize=(8, 4)); c3 = ['#E30613' if 'Line 2' in str(x) else '#1DB954' for x in waste_by_line.index]
        a3.bar(waste_by_line.index, waste_by_line.values, color=c3, edgecolor='black'); a3.set_ylabel("Waste Bottles"); a3.set_title("Waste Bottles by Line - Line 2 Wastes Most!", fontweight='bold')
        a3.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f}")); a3.set_ylim(0, waste_by_line.max()*1.2); a3.grid(axis='y', linestyle='--', alpha=0.4)
        for i, v in enumerate(waste_by_line.values):
            a3.text(i, v+1000, f"{v:,.0f}", ha='center', fontweight='bold')
        add_header(f3); pdf.savefig(f3); plt.close(f3)
        total_cost = cost_by_line_local.sum(); top_line = cost_by_line_local.idxmax(); top_cost = cost_by_line_local.max(); top_pct = top_cost / total_cost * 100 if total_cost else 0
        f4, a4 = plt.subplots(figsize=(8, 4)); colors = ['#C62828' if x == top_line else '#2E7D32' for x in cost_by_line_local.index]
        cost_by_line_local.plot(kind='bar', ax=a4, color=colors); a4.set_title(f"Cost by Line - {top_line} Costs Most!", fontweight='bold'); a4.set_ylabel("Cost (UGX)")
        for i, v in enumerate(cost_by_line_local.values):
            a4.text(i, v + 500, f"{v:,.0f}", ha='center', fontsize=9, fontweight='bold')
        a4.set_xlabel(f"{top_line} = {top_pct:.0f}% of total cost — Priority Fix!", fontweight='bold', color='#C62828'); plt.tight_layout()
        add_header(f4); pdf.savefig(f4); plt.close(f4)
        f5, a5 = plt.subplots(figsize=(8, 4))
        prod_col = 'Produced'
        df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
        daily_prod = df.dropna(subset=['Date']).groupby('Date')[prod_col].sum()
        if daily_prod.empty:
            a5.text(0.5, 0.5, 'No data for Daily Trend', ha='center', va='center')
        else:
            daily_prod.plot(ax=a5, marker='o', linewidth=2, color='#1565C0'); a5.set_ylabel("Bottles Produced"); a5.set_xlabel("Date"); a5.grid(True, alpha=0.3)
        plt.xticks(rotation=45); plt.tight_layout(); f5.text(0.5, 0.02, f"Production Trend: {len(daily_prod)} days tracked. Watch for dips early.", ha='center', fontsize=9)
        add_header(f5); pdf.savefig(f5); plt.close(f5)
    buf.seek(0); return buf

pdf_start_file = pd.to_datetime(df['Date']).min().strftime("%d-%b-%Y")
pdf_end_file = pd.to_datetime(df['Date']).max().strftime("%d-%b-%Y")
pdf_file_name = "OOD_Full_Report_" + pdf_start_file + "_to_" + pdf_end_file + ".pdf"

def make_manager_pdf():
    start_date = pd.to_datetime(df['Date']).min().strftime('%d %b %Y'); end_date = pd.to_datetime(df['Date']).max().strftime('%d %b %Y'); date_range = f"{start_date} to {end_date}"
    total_downtime = df['Downtime_Mins'].sum(); total_waste = df['Waste'].sum(); total_production = pd.to_numeric(df['Produced'], errors='coerce').sum()
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        fig0, ax0 = plt.subplots(figsize=(8, 5)); ax0.axis('off')
        ax0.text(0.5, 0.9, 'OOD Production Dashboard', ha='center', va='center', fontsize=18, fontweight='bold')
        ax0.text(0.5, 0.8, 'Manager Edition - Charts & Trends Only', ha='center', va='center', fontsize=12)
        ax0.text(0.5, 0.65, f"Date Range: {date_range}", ha='center', va='center', fontsize=11)
        ax0.text(0.5, 0.55, f"Total Downtime: {total_downtime:.0f} mins", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.45, f"Total Waste: {total_waste:.0f} units", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.35, f"Total Production: {total_production:,.0f} bottles", ha='center', va='center', fontsize=14)
        ax0.text(0.5, 0.2, 'Production, Waste & Downtime Trends', ha='center', va='center', fontsize=12)
        pdf.savefig(fig0); plt.close(fig0)
        downtime_by_line = df.groupby('Line')['Downtime_Mins'].sum()
        fig1, ax1 = plt.subplots(figsize=(8, 5)); downtime_by_line.plot(kind='bar', ax=ax1, color='skyblue')
        ax1.set_title('Downtime by Line'); ax1.set_xlabel('Line'); ax1.set_ylabel('Downtime (Mins)'); ax1.tick_params(axis='x', rotation=45); plt.tight_layout(); pdf.savefig(fig1); plt.close(fig1)
        waste_by_line = df.groupby('Line')['Waste'].sum()
        fig3, ax3 = plt.subplots(figsize=(8, 5)); waste_by_line.plot(kind='bar', ax=ax3, color='orange')
        ax3.set_title('Waste by Line'); ax3.set_xlabel('Line'); ax3.set_ylabel('Waste'); ax3.tick_params(axis='x', rotation=45); plt.tight_layout(); pdf.savefig(fig3); plt.close(fig3)
        df['Date'] = pd.to_datetime(df['Date'])
        df_grouped = df.groupby('Date')['Produced'].sum()
        fig5, ax5 = plt.subplots(figsize=(8, 5)); df_grouped.plot(ax=ax5, color='green', marker='o')
        ax5.set_title('Production Trend Over Time'); ax5.set_xlabel('Date'); ax5.set_ylabel('Produced Units'); ax5.tick_params(axis='x', rotation=45); plt.tight_layout(); pdf.savefig(fig5); plt.close(fig5)
        daily = df.groupby(['Date','Line']).agg(Produced=('Produced','sum'), Waste=('Waste','sum')).reset_index()
        daily['Waste_Pct'] = (daily['Waste'] / daily['Produced'] * 100).fillna(0)
        fig6, ax6 = plt.subplots(figsize=(8, 5))
        for ln, g in daily.groupby('Line'):
            ax6.plot(g['Date'], g['Waste_Pct'], marker='o', label=ln)
        ax6.set_title('Daily Trend of Waste % by Line'); ax6.set_xlabel('Date'); ax6.set_ylabel('Waste %'); ax6.legend(); ax6.tick_params(axis='x', rotation=45); plt.tight_layout(); pdf.savefig(fig6); plt.close(fig6)
        totals = df.groupby('Line').agg(Produced=('Produced','sum'), Waste=('Waste','sum'))
        fig7, ax7 = plt.subplots(figsize=(8, 5)); x = range(len(totals)); w = 0.35
        ax7.bar([i - w/2 for i in x], totals['Produced'], width=w, label='Produced', color='green')
        ax7.bar([i + w/2 for i in x], totals['Waste'], width=w, label='Wasted', color='red')
        ax7.set_xticks(list(x)); ax7.set_xticklabels(totals.index, rotation=45, ha='right'); ax7.set_title('Total Produced Vs Wasted by Line'); ax7.set_ylabel('Units'); ax7.legend(); plt.tight_layout(); pdf.savefig(fig7); plt.close(fig7)
    buf.seek(0); return buf

if ROLE == "Admin":
    st.download_button(label="📥 DOWNLOAD MANAGER REPORT PDF - Charts & Trends Only", data=make_manager_pdf(), file_name="OOD_Manager_Charts_" + pdf_start_file + "_to_" + pdf_end_file + ".pdf", mime="application/pdf")
else:
    st.download_button(label="📥 DOWNLOAD MANAGER REPORT PDF - Charts & Trends Only", data=make_manager_pdf(), file_name="OOD_Manager_Charts_" + pdf_start_file + "_to_" + pdf_end_file + ".pdf", mime="application/pdf")

st.subheader("Why Are We Stopping?")
if 'Reason' in df.columns:
    down_col = 'Downtime_Mins'; reason_col = 'Reason'
    df[down_col] = pd.to_numeric(df[down_col], errors='coerce').fillna(0)
    reason_df = df.groupby(reason_col)[down_col].sum().reset_index()
    fig_reason = px.bar(reason_df, x=reason_col, y=down_col, title='Downtime Minutes by Reason', color=down_col)
    st.plotly_chart(fig_reason, use_container_width=True)
else:
    st.warning("Add a column called 'Downtime_Reason' to your data to unlock this chart.")

top_stage = df.groupby('Reason')['Waste'].sum().idxmax() if not df.empty else "No Data"
top_waste = df.groupby('Reason')['Waste'].sum().max(); total_waste = df['Waste'].sum(); top_share = (top_waste / total_waste * 100) if total_waste > 0 else 0
top_reason = df.groupby('Reason')['Downtime_Mins'].sum().idxmax() if not df.empty else "No Data"
top_downtime = df.groupby('Reason')['Downtime_Mins'].sum().max()
st.markdown(f"""
<div style="background-color:#FFFFFF; padding:15px; border-radius:10px; color:black; border-left: 8px solid #F40009; border: 1px solid #F40009;">
<b>💡 TOP INSIGHT:</b> Biggest waste is <b>{top_stage}</b> at <b>{top_waste:,.0f} bottles</b> — that's <b>{top_share:.1f}%</b> of all waste.<br>
Biggest downtime cause is <b>{top_reason}</b> at <b>{top_downtime:,.0f} mins</b>. Fix these two first.
</div>
""", unsafe_allow_html=True)

st.subheader("📉 Daily Production Trend - Total Bottles Produced")
st.caption("Production is stable at a round 300,000 bottles per day, while waste stays high. We are producing the same and still wasting 2.22%.")
st.line_chart(df.groupby('Date')['Produced'].sum(), color="#F40009")
st.download_button("Download Filtered CSV", df.to_csv(index=False), "filtered_production.csv")

from fpdf import FPDF
def generate_pdf():
    import os
    chart_data = df.groupby('Reason')['Cost (UGX)'].sum().sort_values(ascending=False)
    fig_c, ax_c = plt.subplots(figsize=(7, 3.5))
    colors_c = ['#E30613' if 'Power Cut' in str(x) else '#0B5ED7' for x in chart_data.index]
    ax_c.bar(chart_data.index, chart_data.values, color=colors_c, edgecolor='black')
    ax_c.set_ylabel("UGX"); ax_c.set_title("Cost by Reason - Power Cut is Biggest!", fontweight='bold'); ax_c.tick_params(axis='x', rotation=20); plt.tight_layout()
    chart_path = "temp_chart.png"; plt.savefig(chart_path); plt.close(fig_c)
    pdf = FPDF(); pdf.add_page()
    pdf.set_fill_color(244, 0, 0); pdf.rect(0, 0, 210, 35, 'F'); pdf.set_y(8); pdf.set_text_color(255, 255, 255); pdf.set_font("Arial", "B", 20)
    pdf.cell(0, 12, "OOD Production", ln=True, align="C"); pdf.set_font("Arial", "", 12); pdf.cell(0, 8, "Waste & Downtime Report", ln=True, align="C")
    pdf.set_text_color(0, 0, 0); pdf.set_y(45)
    df['Date'] = pd.to_datetime(df['Date']); start_date = df['Date'].min().strftime('%d %b %Y'); end_date = df['Date'].max().strftime('%d %b %Y')
    pdf.set_font("Arial", "B", 12); pdf.cell(0, 10, f"Date Range: {start_date} to {end_date}", ln=True)
    line_downtime = df.groupby('Line')['Downtime_Mins'].sum(); worst_line = line_downtime.idxmax(); worst_line_mins = line_downtime.max()
    pdf.set_font("Arial", "", 12); pdf.cell(0, 10, f"Total Downtime: {df['Downtime_Mins'].sum():,.0f} mins", ln=True)
    pdf.cell(0, 10, f"Total Cost: UGX {total_cost:,.0f}", ln=True); pdf.cell(0, 10, f"Most Affected Line: {worst_line} ({worst_line_mins:,.0f} mins)", ln=True); pdf.ln(5)
    pdf.set_font("Arial", "B", 14); pdf.cell(0, 10, "Cost by Reason:", ln=True); pdf.set_font("Arial", "", 12)
    for r, c in cost_by_reason.items():
        pdf.cell(0, 10, f"{r}: UGX {c:,.0f}", ln=True)
    pdf.add_page(); pdf.set_font("Arial", "B", 16); pdf.cell(0, 10, "Chart: Cost by Reason", ln=True); pdf.ln(5); pdf.image(chart_path, x=10, w=190); pdf.ln(5)
    pdf.set_font("Arial", "I", 11); pdf.multi_cell(0, 8, f"Biggest cause is {cost_by_reason.idxmax()} at UGX {cost_by_reason.max():,.0f}. Most affected line is {worst_line}. Total downtime is {df['Downtime_Mins'].sum():,.0f} mins from {start_date} to {end_date}."); pdf.ln(10)
    today_str = date.today().strftime('%d %b %Y')
    pdf.set_font("Arial", "B", 12); pdf.cell(0, 8, f"Total Bottles Produced: {total_bottles:,}", ln=True); pdf.cell(0, 8, f"Total Production Value: UGX {production_value:,}", ln=True); pdf.cell(0, 8, f"Waste Percentage: {waste_pct:.2f}%", ln=True); pdf.cell(0, 10, f"Prepared by: Owaa Olang Date: {today_str}", ln=True)
    pdf.set_font("Arial", "", 11); pdf.cell(0, 8, "OOD Production Dashboard - Kampala, Uganda", ln=True); pdf.ln(8)
    pdf.set_draw_color(244, 0, 0); y = pdf.get_y(); pdf.line(10, y, 200, y); pdf.ln(4); pdf.set_font("Arial", "I", 11); pdf.set_text_color(100, 100, 100); pdf.cell(0, 8, "Data-Driven Decisions.", ln=True, align="C")
    if os.path.exists(chart_path):
        os.remove(chart_path)
    add_ood_footer(pdf)
    return bytes(pdf.output())

pdf_bytes = generate_pdf()
buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
    df.to_excel(writer, index=False, sheet_name='Raw Data')
    df.groupby('Line')[['Produced', 'Waste', 'Downtime (mins)']].sum().to_excel(writer, sheet_name='Summary')
st.download_button(label="📥 Download CEO Report (Excel)", data=buffer.getvalue(), file_name="CEO_Production_Report.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if ROLE in ["Admin", "CEO"]:
    st.markdown("---")
    st.subheader("👑 CEO Print Centre - Tick What You Want To Print")
    st.caption("CEO ticks only what he wants, then downloads ONE PDF. No extra pages.")
    c_cover = st.checkbox("Cover Page - Totals & Summary", value=True)
    c_downtime = st.checkbox("Downtime by Line Chart", value=True)
    c_cost_reason = st.checkbox("Cost by Downtime Reason Chart", value=True)
    c_waste = st.checkbox("Waste Bottles by Line Chart", value=True)
    c_cost_line = st.checkbox("Cost by Line Chart", value=True)
    c_trend = st.checkbox("Daily Production Trend Chart", value=True)
    c_weekly = st.checkbox("Week by Week Table", value=True)
    c_monthly = st.checkbox("Month by Month Table", value=True)
    c_growth = st.checkbox("Growth + Daily Average & Projection", value=True)
    c_insight = st.checkbox("Top Insight Box", value=True)
    if st.button("👑 Build My CEO PDF"):
        buf = io.BytesIO()
        with PdfPages(buf) as pdf:
            if c_cover:
                fig0, ax0 = plt.subplots(figsize=(8, 5)); ax0.axis('off')
                ax0.add_patch(plt.Rectangle((0, 0.75), 1, 0.25, color='#E30613', transform=ax0.transAxes, clip_on=False))
                ax0.text(0.5, 0.90, "OOD Production Dashboard", ha='center', va='center', fontsize=24, fontweight='bold', color='white', transform=ax0.transAxes)
                ax0.text(0.5, 0.80, "CEO Report - What You Asked For", ha='center', va='center', fontsize=12, color='white', transform=ax0.transAxes)
                ax0.text(0.5, 0.65, f"Date Range: {pd.to_datetime(df['Date']).min().strftime('%d %b %Y')} to {pd.to_datetime(df['Date']).max().strftime('%d %b %Y')}", ha='center', va='center', fontsize=13, fontweight='bold', transform=ax0.transAxes)
                ax0.text(0.5, 0.55, f"Total Downtime: {df['Downtime_Mins'].sum():,.0f} mins | Total Cost: UGX {df['Cost (UGX)'].sum():,.0f}", ha='center', va='center', fontsize=12, transform=ax0.transAxes)
                ax0.text(0.5, 0.48, f"Total Waste: {df['Waste'].sum():.0f} bottles | Total Production: {df['Produced'].sum():,.0f} bottles", ha='center', va='center', fontsize=12, transform=ax0.transAxes)
                ax0.text(0.5, 0.35, f"Prepared for CEO by Owaa Olang", ha='center', va='center', fontsize=12, transform=ax0.transAxes)
                pdf.savefig(fig0); plt.close(fig0)
            if c_downtime:
                dl = df.groupby('Line')['Downtime_Mins'].sum()
                f1, a1 = plt.subplots(figsize=(8, 4)); a1.bar(dl.index, dl.values, color='#E30613'); a1.set_ylabel("Minutes"); a1.set_title("Downtime by Line", fontweight='bold'); a1.grid(axis='y', linestyle='--', alpha=0.4)
                for i, v in enumerate(dl.values):
                    a1.text(i, v+20, f"{v:,.0f}", ha='center', fontweight='bold')
                add_header(f1); pdf.savefig(f1); plt.close(f1)
            if c_cost_reason:
                cr = df.groupby('Reason')['Cost (UGX)'].sum()
                f2, a2 = plt.subplots(figsize=(8, 4)); a2.bar(cr.index, cr.values, color='#0B5ED7'); a2.set_ylabel("UGX"); a2.set_title("Cost by Reason", fontweight='bold')
                a2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f}")); a2.grid(axis='y', linestyle='--', alpha=0.4)
                add_header(f2); pdf.savefig(f2); plt.close(f2)
            if c_waste:
                wl = df.groupby('Line')['Waste'].sum()
                f3, a3 = plt.subplots(figsize=(8, 4)); a3.bar(wl.index, wl.values, color='#E30613', edgecolor='black'); a3.set_ylabel("Waste Bottles"); a3.set_title("Waste by Line", fontweight='bold'); a3.grid(axis='y', linestyle='--', alpha=0.4)
                add_header(f3); pdf.savefig(f3); plt.close(f3)
            if c_cost_line:
                cl = df.groupby('Line')['Cost (UGX)'].sum().sort_values(ascending=False)
                f4, a4 = plt.subplots(figsize=(8, 4)); cl.plot(kind='bar', ax=a4, color='#C62828'); a4.set_title("Cost by Line", fontweight='bold'); a4.set_ylabel("Cost (UGX)")
                add_header(f4); pdf.savefig(f4); plt.close(f4)
            if c_trend:
                f5, a5 = plt.subplots(figsize=(8, 4))
                daily_prod = df.groupby('Date')['Produced'].sum()
                daily_prod.plot(ax=a5, marker='o', color='#1565C0'); a5.set_ylabel("Bottles Produced"); a5.set_title("Daily Production Trend", fontweight='bold'); a5.grid(True, alpha=0.3)
                plt.xticks(rotation=45); plt.tight_layout(); add_header(f5); pdf.savefig(f5); plt.close(f5)
            if c_weekly:
                fw, aw = plt.subplots(figsize=(8, 5)); aw.axis('off')
                aw.set_title("Week by Week Trend", fontweight='bold', fontsize=14)
                txt = weekly.to_string(index=False)
                aw.text(0.05, 0.9, txt, va='top', ha='left', fontsize=8, family='monospace', transform=aw.transAxes)
                pdf.savefig(fw); plt.close(fw)
            if c_monthly:
                fm, am = plt.subplots(figsize=(8, 5)); am.axis('off')
                am.set_title("Month by Month Trend", fontweight='bold', fontsize=14)
                txt2 = monthly.to_string(index=False)
                am.text(0.05, 0.9, txt2, va='top', ha='left', fontsize=8, family='monospace', transform=am.transAxes)
                pdf.savefig(fm); plt.close(fm)
            if c_growth:
                fg, ag = plt.subplots(figsize=(8, 5)); ag.axis('off')
                ag.text(0.5, 0.90, "Growth / Decline vs Last Month", ha='center', fontsize=14, fontweight='bold', color='#F40009')
                ag.text(0.5, 0.80, f"Production Growth: {growth_prod:+.1f}%  |  Money Lost Growth: {growth_money:+.1f}%", ha='center', fontsize=12)
                ag.text(0.5, 0.70, f"{this_m} vs {last_m}", ha='center', fontsize=11)
                ag.text(0.5, 0.55, "Daily Average & Projection", ha='center', fontsize=14, fontweight='bold', color='#F40009')
                ag.text(0.5, 0.45, f"Avg Daily Production: {avg_daily_prod:,.0f} over {days_so_far} days", ha='center', fontsize=12)
                ag.text(0.5, 0.37, f"Projected Full Month: {projected_full_month:,.0f}  ({proj_vs_prev_pct:+.1f}% vs {prev_month_name})", ha='center', fontsize=12)
                ag.text(0.5, 0.29, f"Days in Month: {latest_period.days_in_month} days | {days_so_far} days so far", ha='center', fontsize=12)
                ag.text(0.5, 0.18, f"Target: Need {target_daily:,.0f} bottles/day for next {remaining_days} days to beat {prev_month_name}", ha='center', fontsize=11)
                pdf.savefig(fg); plt.close(fg)
            if c_insight:
                fi, ai = plt.subplots(figsize=(8, 4)); ai.axis('off')
                ai.text(0.5, 0.7, f"TOP INSIGHT", ha='center', fontsize=16, fontweight='bold', color='#F40009')
                ai.text(0.5, 0.5, f"Biggest waste: {top_stage} at {top_waste:,.0f} bottles ({top_share:.1f}% of all waste)\nBiggest downtime: {top_reason} at {top_downtime:,.0f} mins", ha='center', fontsize=12)
                pdf.savefig(fi); plt.close(fi)
        buf.seek(0)
        st.download_button(label="📥 DOWNLOAD MY CEO PDF NOW", data=buf, file_name=f"CEO_Custom_Report_{pdf_start_file}_to_{pdf_end_file}.pdf", mime="application/pdf")
st.divider()
st.markdown("<p style='text-align:center; color:grey; font-size:14px;'>Built by <b>Owaa Olang</b> | OOD Production Dashboard | Data-Driven Decisions</p>", unsafe_allow_html=True)
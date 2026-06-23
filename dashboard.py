"""
采购数据看板 — Streamlit 卡片式可视化
启动方式: streamlit run dashboard.py
"""
import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta, date
import os
import sys

# 数据库路径
DB_PATH = os.environ.get("DB_PATH", "procurement.db")

# 尝试从 config.py 加载（本地开发），失败则尝试 Streamlit secrets
try:
    from config import DB_PATH as _db_path
    DB_PATH = _db_path
except ImportError:
    pass

# ================================================================
# 云环境自动同步
# ================================================================
def auto_sync_if_needed():
    """如果数据库不存在，尝试从金蝶 ERP 同步数据"""
    if os.path.exists(DB_PATH):
        return

    # 从 Streamlit secrets 读取金蝶凭证
    base_url = st.secrets.get("BASE_URL", "")
    acctid = st.secrets.get("ACCTID", "")
    username = st.secrets.get("USERNAME", "")
    password = st.secrets.get("PASSWORD", "")

    if not all([base_url, acctid, username, password]):
        st.warning("数据库未初始化且未配置 Streamlit Secrets。请在 Streamlit Cloud 设置中配置凭证，或本地运行 fetch_data.py 同步数据。")
        return

    try:
        # 动态导入同步模块
        sys.path.insert(0, os.path.dirname(__file__))
        from kingdee_api import KingdeeClient
        from fetch_data import init_db, save_to_db

        with st.spinner("首次启动，正在从金蝶同步数据..."):
            client = KingdeeClient(base_url, acctid, username, password)
            if not client.login():
                st.error("金蝶登录失败，请检查 Secrets 中的凭证")
                return

            init_db()
            conn = sqlite3.connect(DB_PATH)

            tasks = [
                ("供应商", "suppliers", client.get_suppliers()),
                ("物料", "materials", client.get_materials()),
                ("采购订单", "purchase_orders",
                 client.query_all("PUR_PurchaseOrder",
                     "FBillNo,FDate,FSupplierId.FName,FSupplierId.FNumber,"
                     "FMaterialId.FName,FMaterialId.FNumber,FMaterialId.FSpecification,"
                     "FQty,FPrice,FAmount,"
                     "FDocumentStatus,FCloseStatus,"
                     "FPurchaserId.FName,FPurchaseDeptId.FName",
                     "FDate >= '2024-01-01'", "FDate DESC", 500)),
                ("采购入库单", "receive_bills",
                 client.query_all("PUR_ReceiveBill",
                     "FBillNo,FDate,FSupplierId.FName,FMaterialId.FName,FMaterialId.FNumber,"
                     "FStockQty,FAmount,FPrice,FStockId.FName,FStockOrgId.FName",
                     "FDate >= '2024-01-01'", "FDate DESC", 500)),
            ]

            for name, table, rows in tasks:
                count = save_to_db(table, rows, conn)
                conn.commit()
                conn.execute(
                    "INSERT INTO sync_log (form_name, rows_count, status, message, sync_time) VALUES (?,?,?,?,?)",
                    (name, count, "success", "", datetime.now().isoformat()),
                )
                conn.commit()

            conn.close()
            st.success(f"数据同步完成！")
            st.cache_data.clear()
            st.rerun()
    except Exception as e:
        st.error(f"自动同步失败: {e}")

# ================================================================
# 页面配置
# ================================================================
st.set_page_config(
    page_title="阶梯科技 — 采购数据看板",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ================================================================
# 自定义 CSS 卡片样式
# ================================================================
CARD_CSS = """
<style>
    /* 整体背景 */
    .main { background-color: #f5f6fa; }

    /* 卡片容器 */
    .card {
        background: #ffffff;
        border-radius: 12px;
        padding: 18px 20px;
        margin-bottom: 14px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        border: 1px solid #eef0f5;
        transition: box-shadow 0.2s;
    }
    .card:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.10); }

    /* KPI 卡片 */
    .kpi-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border-radius: 12px;
        padding: 16px 20px;
        text-align: center;
        box-shadow: 0 3px 10px rgba(102,126,234,0.25);
    }
    .kpi-card.green  { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); box-shadow: 0 3px 10px rgba(17,153,142,0.25); }
    .kpi-card.orange { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); box-shadow: 0 3px 10px rgba(245,87,108,0.25); }
    .kpi-card.blue   { background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); box-shadow: 0 3px 10px rgba(79,172,254,0.25); }
    .kpi-card.purple { background: linear-gradient(135deg, #a18cd1 0%, #fbc2eb 100%); box-shadow: 0 3px 10px rgba(161,140,209,0.25); }

    .kpi-label { font-size: 13px; opacity: 0.9; margin-bottom: 4px; }
    .kpi-value { font-size: 28px; font-weight: 700; letter-spacing: -0.5px; }
    .kpi-sub   { font-size: 11px; opacity: 0.7; margin-top: 2px; }

    /* 图表卡片标题 */
    .chart-title {
        font-size: 15px;
        font-weight: 600;
        color: #2c3e50;
        margin-bottom: 12px;
        padding-bottom: 8px;
        border-bottom: 2px solid #f0f0f5;
    }

    /* 侧边栏美化 */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a1a2e 0%, #16213e 100%);
    }
    section[data-testid="stSidebar"] * {
        color: #e0e0e0 !important;
    }
    section[data-testid="stSidebar"] h3 {
        color: #ffffff !important;
        font-weight: 700;
    }
    section[data-testid="stSidebar"] [data-testid="stRadio"] label {
        color: #cccccc !important;
    }
    section[data-testid="stSidebar"] .stSelectbox label {
        color: #cccccc !important;
    }

    /* 顶栏标题 */
    .header-title {
        font-size: 26px;
        font-weight: 800;
        color: #1a1a2e;
        margin-bottom: 4px;
    }
    .header-sub {
        font-size: 13px;
        color: #888;
        margin-bottom: 20px;
    }
</style>
"""

# ================================================================
# 数据加载
# ================================================================

@st.cache_data(ttl=300)
def load_data():
    """从 SQLite 加载全部数据"""
    conn = sqlite3.connect(DB_PATH)

    orders = pd.read_sql("SELECT * FROM purchase_orders", conn)
    receives = pd.read_sql("SELECT * FROM receive_bills", conn)
    suppliers = pd.read_sql("SELECT * FROM suppliers", conn)
    materials = pd.read_sql("SELECT * FROM materials", conn)
    sync_log = pd.read_sql("SELECT * FROM sync_log ORDER BY sync_time DESC LIMIT 1", conn)

    conn.close()

    # 类型转换
    for df in [orders, receives]:
        if not df.empty:
            df["bill_date"] = pd.to_datetime(df["bill_date"], errors="coerce")
            df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

    if not orders.empty:
        orders["price"] = pd.to_numeric(orders["price"], errors="coerce")

    return orders, receives, suppliers, materials, sync_log


def filter_by_period(df: pd.DataFrame, period: str, custom_start=None, custom_end=None) -> pd.DataFrame:
    """按时间周期筛选数据"""
    if df.empty or "bill_date" not in df.columns:
        return df

    today = pd.Timestamp.now().normalize()
    df = df[df["bill_date"].notna()].copy()

    if period == "今日":
        mask = df["bill_date"] >= today
    elif period == "昨日":
        yesterday = today - timedelta(days=1)
        mask = (df["bill_date"] >= yesterday) & (df["bill_date"] < today)
    elif period == "本周":
        monday = today - timedelta(days=today.weekday())
        mask = df["bill_date"] >= monday
    elif period == "本月":
        first_day = today.replace(day=1)
        mask = df["bill_date"] >= first_day
    elif period == "本季":
        quarter_start = today.replace(month=((today.month - 1) // 3) * 3 + 1, day=1)
        mask = df["bill_date"] >= quarter_start
    elif period == "本年":
        first_day = today.replace(month=1, day=1)
        mask = df["bill_date"] >= first_day
    elif period == "自定义":
        if custom_start and custom_end:
            mask = (df["bill_date"] >= pd.Timestamp(custom_start)) & \
                   (df["bill_date"] <= pd.Timestamp(custom_end) + timedelta(days=1))
        else:
            return df
    else:
        return df

    return df[mask]


def get_period_label(period: str, custom_start=None, custom_end=None) -> str:
    """生成时间范围标签"""
    if period == "自定义" and custom_start and custom_end:
        return f"{custom_start} ~ {custom_end}"
    return period


# ================================================================
# 辅助：趋势图的时间粒度
# ================================================================

def get_trend_group(df: pd.DataFrame, period: str) -> pd.DataFrame:
    """根据时间周期自动选择分组粒度"""
    if df.empty:
        return df

    if period in ("今日", "昨日"):
        df["period"] = df["bill_date"].dt.hour.astype(str) + "时"
    elif period == "本周":
        df["period"] = df["bill_date"].dt.day_name()
        day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        day_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    elif period in ("本月", "本季"):
        df["period"] = df["bill_date"].dt.day.astype(str) + "日"
    elif period == "本年":
        df["period"] = df["bill_date"].dt.month.astype(str) + "月"
    else:
        df["period"] = df["bill_date"].dt.to_period("M").astype(str)

    return df


# ================================================================
# 主页面
# ================================================================

def main():
    st.markdown(CARD_CSS, unsafe_allow_html=True)

    # 云环境自动同步
    auto_sync_if_needed()

    # ---- 加载数据 ----
    try:
        orders, receives, suppliers, materials, sync_log = load_data()
    except Exception as e:
        st.error(f"数据加载失败: {e}")
        st.stop()

    # ---- 侧边栏 ----
    with st.sidebar:
        st.markdown("### 📊 采购看板")
        st.markdown("---")

        st.markdown("#### ⏱ 时间范围")
        period = st.radio(
            "选择时间周期",
            ["今日", "昨日", "本周", "本月", "本季", "本年", "全部", "自定义"],
            label_visibility="collapsed",
        )

        custom_start, custom_end = None, None
        if period == "自定义":
            col1, col2 = st.columns(2)
            with col1:
                custom_start = st.date_input("开始", date.today() - timedelta(days=30))
            with col2:
                custom_end = st.date_input("结束", date.today())

        st.markdown("---")
        st.markdown("#### 📦 数据源")
        data_source = st.radio(
            "选择数据来源",
            ["采购订单", "采购入库单"],
            label_visibility="collapsed",
        )

        # 供应商筛选
        supplier_list = ["全部"]
        if not orders.empty and "supplier_name" in orders.columns:
            supplier_list += sorted(orders["supplier_name"].dropna().unique().tolist())
        elif not suppliers.empty:
            supplier_list += sorted(suppliers["name"].dropna().unique().tolist())

        st.markdown("---")
        st.markdown("#### 🏭 供应商")
        sel_supplier = st.selectbox("筛选供应商", supplier_list, label_visibility="collapsed")

        st.markdown("---")
        if st.button("🔄 刷新数据", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        # 最近同步
        if not sync_log.empty:
            last_sync = sync_log.iloc[0]["sync_time"]
            st.markdown(f"<small>最近同步: {last_sync[:19]}</small>", unsafe_allow_html=True)
        st.markdown("<small>数据来源: 金蝶云星空</small>", unsafe_allow_html=True)

    # ---- 选择数据源 ----
    df = orders if data_source == "采购订单" else receives
    df_source = df.copy()

    # 供应商筛选
    if sel_supplier != "全部" and "supplier_name" in df_source.columns:
        df_source = df_source[df_source["supplier_name"] == sel_supplier]

    # 时间筛选
    df_filtered = filter_by_period(df_source, period, custom_start, custom_end)
    period_label = get_period_label(period, custom_start, custom_end)

    # ---- 顶栏 ----
    st.markdown(
        f'<div class="header-title">📊 阶梯科技集团 — 采购数据看板</div>'
        f'<div class="header-sub">当前视图: {data_source} · {period_label} · '
        f'数据条数: {len(df_filtered):,}</div>',
        unsafe_allow_html=True,
    )

    # ================================================================
    # ROW 1: KPI 卡片
    # ================================================================
    col1, col2, col3, col4, col5 = st.columns(5)

    total_amount = df_filtered["amount"].sum() if not df_filtered.empty else 0
    order_count = len(df_filtered)
    supplier_count = df_filtered["supplier_name"].nunique() if not df_filtered.empty and "supplier_name" in df_filtered.columns else 0
    material_count = df_filtered["material_name"].nunique() if not df_filtered.empty and "material_name" in df_filtered.columns else 0
    last_sync = sync_log.iloc[0]["sync_time"][:19] if not sync_log.empty else "未同步"

    with col1:
        st.markdown(
            f'<div class="kpi-card">'
            f'<div class="kpi-label">采购总额</div>'
            f'<div class="kpi-value">¥{total_amount/10000:,.0f}<small>万</small></div>'
            f'<div class="kpi-sub">{period_label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f'<div class="kpi-card green">'
            f'<div class="kpi-label">{data_source}明细数</div>'
            f'<div class="kpi-value">{order_count:,}</div>'
            f'<div class="kpi-sub">{period_label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            f'<div class="kpi-card orange">'
            f'<div class="kpi-label">供应商数</div>'
            f'<div class="kpi-value">{supplier_count:,}</div>'
            f'<div class="kpi-sub">{period_label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col4:
        st.markdown(
            f'<div class="kpi-card blue">'
            f'<div class="kpi-label">物料数</div>'
            f'<div class="kpi-value">{material_count:,}</div>'
            f'<div class="kpi-sub">{period_label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col5:
        st.markdown(
            f'<div class="kpi-card purple">'
            f'<div class="kpi-label">最近同步</div>'
            f'<div class="kpi-value" style="font-size:18px;">{last_sync}</div>'
            f'<div class="kpi-sub">金蝶云星空</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # ================================================================
    # ROW 2: 趋势图表
    # ================================================================
    if not df_filtered.empty:
        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown('<div class="chart-title">📈 采购金额趋势</div>', unsafe_allow_html=True)

            df_trend = get_trend_group(df_filtered, period)
            if period == "本周":
                # 按周几排序
                day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                day_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
                mapping = dict(zip(day_order, day_cn))
                df_trend["period_cn"] = df_trend["period"].map(mapping)
                df_trend = df_trend.dropna(subset=["period_cn"])

            trend_amount = df_trend.groupby("period")["amount"].sum().reset_index()
            trend_amount.columns = ["时间", "金额"]

            if len(trend_amount) > 1:
                fig = px.area(
                    trend_amount, x="时间", y="金额",
                    color_discrete_sequence=["#667eea"],
                )
                fig.update_traces(
                    line=dict(width=2),
                    fillcolor="rgba(102,126,234,0.1)",
                )
                fig.update_layout(
                    height=280, margin=dict(l=10, r=10, t=10, b=10),
                    xaxis_title="", yaxis_title="",
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11),
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("数据不足，无法绘制趋势图")

        with col_right:
            st.markdown('<div class="chart-title">📊 订单数量趋势</div>', unsafe_allow_html=True)

            trend_count = df_trend.groupby("period").size().reset_index()
            trend_count.columns = ["时间", "数量"]

            if len(trend_count) > 1:
                fig = px.bar(
                    trend_count, x="时间", y="数量",
                    color_discrete_sequence=["#11998e"],
                )
                fig.update_layout(
                    height=280, margin=dict(l=10, r=10, t=10, b=10),
                    xaxis_title="", yaxis_title="",
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11),
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("数据不足，无法绘制趋势图")

        st.markdown("<br>", unsafe_allow_html=True)

        # ================================================================
        # ROW 3: 供应商 + 物料分析
        # ================================================================
        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown('<div class="chart-title">🏭 供应商采购金额 TOP 15</div>', unsafe_allow_html=True)

            if "supplier_name" in df_filtered.columns:
                supplier_amt = (
                    df_filtered.groupby("supplier_name")["amount"]
                    .sum().sort_values(ascending=False).head(15).reset_index()
                )
                supplier_amt.columns = ["供应商", "金额"]
                if not supplier_amt.empty:
                    fig = px.bar(
                        supplier_amt, x="金额", y="供应商", orientation="h",
                        color_discrete_sequence=["#667eea"],
                        text=supplier_amt["金额"].apply(lambda x: f"¥{x/10000:.0f}万"),
                    )
                    fig.update_traces(textposition="outside")
                    fig.update_layout(
                        height=350, margin=dict(l=10, r=40, t=10, b=10),
                        yaxis={"categoryorder": "total ascending"},
                        xaxis_title="", yaxis_title="",
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(size=11),
                    )
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                else:
                    st.info("无数据")
            else:
                st.info("该数据源无供应商字段")

        with col_right:
            st.markdown('<div class="chart-title">📦 物料采购金额 TOP 20</div>', unsafe_allow_html=True)

            if "material_name" in df_filtered.columns:
                material_amt = (
                    df_filtered.groupby("material_name")["amount"]
                    .sum().sort_values(ascending=False).head(20).reset_index()
                )
                material_amt.columns = ["物料", "金额"]
                if not material_amt.empty:
                    fig = px.bar(
                        material_amt, x="金额", y="物料", orientation="h",
                        color_discrete_sequence=["#f5576c"],
                    )
                    fig.update_layout(
                        height=350, margin=dict(l=10, r=10, t=10, b=10),
                        yaxis={"categoryorder": "total ascending"},
                        xaxis_title="", yaxis_title="",
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(size=11),
                    )
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                else:
                    st.info("无数据")
            else:
                st.info("该数据源无物料字段")

        st.markdown("<br>", unsafe_allow_html=True)

        # ================================================================
        # ROW 4: 状态分布 + 数量分析
        # ================================================================
        col_left, col_right = st.columns(2)

        with col_left:
            if data_source == "采购订单" and "doc_status" in df_filtered.columns:
                st.markdown('<div class="chart-title">📋 单据状态分布</div>', unsafe_allow_html=True)
                status = df_filtered["doc_status"].value_counts().reset_index()
                status.columns = ["状态", "数量"]
                fig = px.pie(status, names="状态", values="数量", hole=0.4,
                             color_discrete_sequence=px.colors.qualitative.Set2)
                fig.update_layout(
                    height=300, margin=dict(l=10, r=10, t=10, b=10),
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11),
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            elif "material_name" in df_filtered.columns:
                st.markdown('<div class="chart-title">📦 采购数量 TOP 物料</div>', unsafe_allow_html=True)
                material_qty = (
                    df_filtered.groupby("material_name")["qty"]
                    .sum().sort_values(ascending=False).head(20).reset_index()
                )
                material_qty.columns = ["物料", "数量"]
                if not material_qty.empty:
                    fig = px.bar(
                        material_qty, x="数量", y="物料", orientation="h",
                        color_discrete_sequence=["#4facfe"],
                    )
                    fig.update_layout(
                        height=300, margin=dict(l=10, r=10, t=10, b=10),
                        yaxis={"categoryorder": "total ascending"},
                        xaxis_title="", yaxis_title="",
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(size=11),
                    )
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        with col_right:
            if data_source == "采购订单" and "close_status" in df_filtered.columns:
                st.markdown('<div class="chart-title">🔒 关闭状态分布</div>', unsafe_allow_html=True)
                close = df_filtered["close_status"].value_counts().reset_index()
                close.columns = ["状态", "数量"]
                fig = px.pie(close, names="状态", values="数量", hole=0.4,
                             color_discrete_sequence=px.colors.qualitative.Pastel)
                fig.update_layout(
                    height=300, margin=dict(l=10, r=10, t=10, b=10),
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11),
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            elif "supplier_name" in df_filtered.columns:
                st.markdown('<div class="chart-title">🏭 供应商合作频次 TOP 15</div>', unsafe_allow_html=True)
                supplier_freq = (
                    df_filtered.groupby("supplier_name")["bill_no"]
                    .nunique().sort_values(ascending=False).head(15).reset_index()
                )
                supplier_freq.columns = ["供应商", "订单数"]
                if not supplier_freq.empty:
                    fig = px.bar(
                        supplier_freq, x="订单数", y="供应商", orientation="h",
                        color_discrete_sequence=["#f093fb"],
                        text="订单数",
                    )
                    fig.update_traces(textposition="outside")
                    fig.update_layout(
                        height=300, margin=dict(l=10, r=40, t=10, b=10),
                        yaxis={"categoryorder": "total ascending"},
                        xaxis_title="", yaxis_title="",
                        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(size=11),
                    )
                    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        st.markdown("<br>", unsafe_allow_html=True)

        # ================================================================
        # ROW 5: 数据明细
        # ================================================================
        st.markdown('<div class="chart-title">📋 数据明细</div>', unsafe_allow_html=True)

        col_s1, col_s2, col_s3 = st.columns([3, 2, 2])
        with col_s1:
            keyword = st.text_input("🔍 搜索供应商/物料/单号", placeholder="输入关键词...", label_visibility="collapsed")
        with col_s2:
            sort_col = st.selectbox("排序", ["日期降序", "日期升序", "金额降序", "金额升序"], label_visibility="collapsed")
        with col_s3:
            page_size = st.selectbox("每页", [20, 50, 100], label_visibility="collapsed")

        df_display = df_filtered.copy()

        if keyword:
            mask = (
                df_display["bill_no"].astype(str).str.contains(keyword, na=False)
            )
            if "supplier_name" in df_display.columns:
                mask |= df_display["supplier_name"].astype(str).str.contains(keyword, na=False)
            if "material_name" in df_display.columns:
                mask |= df_display["material_name"].astype(str).str.contains(keyword, na=False)
            df_display = df_display[mask]

        # 排序
        if sort_col == "日期降序":
            df_display = df_display.sort_values("bill_date", ascending=False)
        elif sort_col == "日期升序":
            df_display = df_display.sort_values("bill_date", ascending=True)
        elif sort_col == "金额降序":
            df_display = df_display.sort_values("amount", ascending=False)
        elif sort_col == "金额升序":
            df_display = df_display.sort_values("amount", ascending=True)

        # 显示列
        if data_source == "采购订单":
            display_cols = ["bill_no", "bill_date", "supplier_name", "material_name",
                           "material_spec", "qty", "price", "amount", "doc_status"]
            col_cn = ["单据编号", "日期", "供应商", "物料", "规格", "数量", "单价", "金额", "状态"]
        else:
            display_cols = ["bill_no", "bill_date", "supplier_name", "material_name",
                           "qty", "amount", "stock_name", "org_name"]
            col_cn = ["单据编号", "日期", "供应商", "物料", "数量", "金额", "仓库", "组织"]

        existing_cols = [c for c in display_cols if c in df_display.columns]
        df_display = df_display[existing_cols]
        df_display.columns = col_cn[:len(existing_cols)]

        if "日期" in df_display.columns:
            df_display["日期"] = df_display["日期"].dt.strftime("%Y-%m-%d")

        st.dataframe(
            df_display,
            use_container_width=True,
            height=400,
            hide_index=True,
        )

        # 导出
        col_dl1, col_dl2 = st.columns([1, 5])
        with col_dl1:
            csv = df_display.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "📥 导出 CSV",
                csv,
                f"采购数据_{data_source}_{datetime.now().strftime('%Y%m%d')}.csv",
                "text/csv",
            )
        with col_dl2:
            st.caption(f"共 {len(df_display):,} 条记录 · 筛选前 {len(df_filtered):,} 条")

    else:
        # 无数据时的占位
        st.info(f"💡 当前筛选条件下（{period_label}）无 {data_source} 数据，请尝试切换时间范围或数据源")

    # ---- 底部 ----
    st.markdown("---")
    st.caption("阶梯科技集团 · 采购数据看板 · 数据来源: 金蝶云星空 (erp.jie-ti.com)")


if __name__ == "__main__":
    main()
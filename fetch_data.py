"""
数据同步脚本 — 从金蝶云星空拉取采购数据到本地 SQLite
"""
import sqlite3
import json
import logging
from datetime import datetime, timedelta
from kingdee_api import KingdeeClient
from config import BASE_URL, ACCTID, USERNAME, PASSWORD, DB_PATH

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def init_db():
    """初始化本地数据库"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 采购订单
    cur.execute("""
        CREATE TABLE IF NOT EXISTS purchase_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_no TEXT,              -- 单据编号
            bill_date TEXT,            -- 日期
            supplier_name TEXT,        -- 供应商
            supplier_code TEXT,        -- 供应商编码
            material_name TEXT,        -- 物料名称
            material_code TEXT,        -- 物料编码
            material_spec TEXT,        -- 规格型号
            qty REAL,                  -- 数量
            price REAL,                -- 单价
            amount REAL,               -- 金额
            currency TEXT,             -- 币别
            doc_status TEXT,           -- 单据状态
            close_status TEXT,         -- 关闭状态
            purchaser TEXT,            -- 采购员
            dept TEXT,                 -- 部门
            raw_json TEXT,             -- 原始数据
            sync_time TEXT,            -- 同步时间
            UNIQUE(bill_no, material_code)
        )
    """)

    # 采购入库单
    cur.execute("""
        CREATE TABLE IF NOT EXISTS receive_bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_no TEXT,
            bill_date TEXT,
            supplier_name TEXT,
            material_name TEXT,
            material_code TEXT,
            qty REAL,
            amount REAL,
            stock_name TEXT,
            org_name TEXT,
            sync_time TEXT,
            UNIQUE(bill_no, material_code)
        )
    """)

    # 供应商
    cur.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT,
            short_name TEXT,
            trade TEXT,
            business_status TEXT,
            forbid_status TEXT,
            org_name TEXT,
            sync_time TEXT
        )
    """)

    # 物料
    cur.execute("""
        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT,
            spec TEXT,
            material_group TEXT,
            base_unit TEXT,
            erp_cls TEXT,
            forbid_status TEXT,
            sync_time TEXT
        )
    """)

    # 同步日志
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sync_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            form_name TEXT,
            rows_count INTEGER,
            status TEXT,
            message TEXT,
            sync_time TEXT
        )
    """)

    conn.commit()
    conn.close()
    log.info("✅ 数据库初始化完成")


def save_to_db(table: str, rows: list[dict], conn: sqlite3.Connection):
    """批量保存数据到数据库"""
    if not rows:
        return 0

    cur = conn.cursor()
    now = datetime.now().isoformat()
    count = 0

    for row in rows:
        row["sync_time"] = now
        row["raw_json"] = json.dumps(row, ensure_ascii=False)

        if table == "purchase_orders":
            cur.execute(
                """INSERT OR REPLACE INTO purchase_orders
                   (bill_no, bill_date, supplier_name, supplier_code, material_name,
                    material_code, material_spec, qty, price, amount, currency,
                    doc_status, close_status, purchaser, dept, raw_json, sync_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    row.get("FBillNo"), row.get("FDate"),
                    row.get("FSupplierId.FName"), row.get("FSupplierId.FNumber"),
                    row.get("FMaterialId.FName"), row.get("FMaterialId.FNumber"),
                    row.get("FMaterialId.FSpecification"),
                    row.get("FQty"), row.get("FPrice"), row.get("FAmount"),
                    None,  # currency field not available
                    row.get("FDocumentStatus"), row.get("FCloseStatus"),
                    row.get("FPurchaserId.FName"), row.get("FPurchaseDeptId.FName"),
                    row.get("raw_json"), row.get("sync_time"),
                ),
            )
        elif table == "receive_bills":
            cur.execute(
                """INSERT OR REPLACE INTO receive_bills
                   (bill_no, bill_date, supplier_name, material_name, material_code,
                    qty, amount, stock_name, org_name, sync_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    row.get("FBillNo"), row.get("FDate"),
                    row.get("FSupplierId.FName"),
                    row.get("FMaterialId.FName"), row.get("FMaterialId.FNumber"),
                    row.get("FStockQty"), row.get("FAmount"),
                    row.get("FStockId.FName"), row.get("FStockOrgId.FName"),
                    row.get("sync_time"),
                ),
            )
        elif table == "suppliers":
            cur.execute(
                """INSERT OR REPLACE INTO suppliers
                   (code, name, short_name, trade, business_status, forbid_status, org_name, sync_time)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    row.get("FNumber"), row.get("FName"), row.get("FShortName"),
                    row.get("FTrade"), row.get("FBusinessStatus"),
                    row.get("FForbidStatus"), row.get("FCreateOrgId.FName"),
                    row.get("sync_time"),
                ),
            )
        elif table == "materials":
            cur.execute(
                """INSERT OR REPLACE INTO materials
                   (code, name, spec, material_group, base_unit, erp_cls, forbid_status, sync_time)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    row.get("FNumber"), row.get("FName"), row.get("FSpecification"),
                    row.get("FMaterialGroup.FName"), row.get("FBaseUnitId.FName"),
                    row.get("FErpClsID"), row.get("FForbidStatus"),
                    row.get("sync_time"),
                ),
            )
        count += 1

    return count


def sync_all(date_from: str = "2024-01-01"):
    """全量同步采购数据"""
    client = KingdeeClient(BASE_URL, ACCTID, USERNAME, PASSWORD)
    if not client.login():
        log.error("❌ 登录失败，请检查 config.py 中的 ACCTID")
        return

    init_db()
    conn = sqlite3.connect(DB_PATH)

    tasks = [
        ("供应商", "suppliers", lambda: client.get_suppliers()),
        ("物料", "materials", lambda: client.get_materials()),
        ("采购订单", "purchase_orders",
         lambda: client.get_purchase_orders_full(date_from)),
        ("采购入库单", "receive_bills",
         lambda: client.query_all("PUR_ReceiveBill",
             "FBillNo,FDate,FSupplierId.FName,FMaterialId.FName,FMaterialId.FNumber,"
             "FStockQty,FAmount,FPrice,FStockId.FName,FStockOrgId.FName",
             f"FDate >= '{date_from}'", "FDate DESC", 500)),
    ]

    for name, table, fetcher in tasks:
        log.info(f"📥 正在同步: {name}...")
        try:
            rows = fetcher()
            count = save_to_db(table, rows, conn)
            conn.commit()
            log.info(f"  ✅ {name}: 同步 {count} 条")
            # 记录同步日志
            conn.execute(
                "INSERT INTO sync_log (form_name, rows_count, status, message, sync_time) VALUES (?,?,?,?,?)",
                (name, count, "success", "", datetime.now().isoformat()),
            )
            conn.commit()
        except Exception as e:
            log.error(f"  ❌ {name} 同步失败: {e}")
            conn.execute(
                "INSERT INTO sync_log (form_name, rows_count, status, message, sync_time) VALUES (?,?,?,?,?)",
                (name, 0, "error", str(e), datetime.now().isoformat()),
            )
            conn.commit()

    conn.close()
    log.info("🎉 全部同步完成！")


if __name__ == "__main__":
    sync_all("2024-01-01")
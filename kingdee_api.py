"""
金蝶云星空 API 客户端
"""
import requests
import json
import logging
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


class KingdeeClient:
    """金蝶云星空 Web API 客户端"""

    def __init__(self, base_url: str, acctid: str, username: str, password: str):
        self.base_url = base_url
        self.acctid = acctid
        self.username = username
        self.password = password
        self.session = requests.Session()
        self._logged_in = False

    # ================================================================
    # 登录 / 登出
    # ================================================================

    def login(self) -> bool:
        """登录金蝶云星空，获取会话 Cookie"""
        try:
            resp = self.session.post(
                f"{self.base_url}/Kingdee.BOS.WebApi.ServicesStub.AuthService.ValidateUser.common.kdsvc",
                json={
                    "acctid": self.acctid,
                    "username": self.username,
                    "password": self.password,
                    "lcid": 2052,  # 中文
                },
                timeout=30,
            )
            data = resp.json()
            if resp.status_code == 200 and data.get("LoginResultType") == 1:
                self._logged_in = True
                log.info("✅ 登录成功")
                return True
            else:
                log.error(f"❌ 登录失败: {data.get('Message', data)}")
                return False
        except Exception as e:
            log.error(f"❌ 登录异常: {e}")
            return False

    # ================================================================
    # 通用查询
    # ================================================================

    def query(
        self,
        form_id: str,
        fields: str = "",
        filters: str = "",
        order: str = "",
        limit: int = 500,
        start: int = 0,
    ) -> list[dict]:
        """
        查询业务单据列表

        参数:
            form_id:  表单标识，如 "PUR_PurchaseOrder"
            fields:   要查询的字段，逗号分隔，如 "FBillNo,FDate,FSupplierId.FName"
            filters:  过滤条件，如 "FDate >= '2025-01-01'"
            order:    排序，如 "FDate DESC"
            limit:    每页条数
            start:    起始行
        """
        if not self._logged_in:
            if not self.login():
                return []

        try:
            resp = self.session.post(
                f"{self.base_url}/Kingdee.BOS.WebApi.ServicesStub.DynamicFormService.ExecuteBillQuery.common.kdsvc",
                json={
                    "data": {
                        "FormId": form_id,
                        "FieldKeys": fields,
                        "FilterString": filters,
                        "OrderString": order,
                        "TopRowCount": 0,
                        "StartRow": start,
                        "Limit": limit,
                    }
                },
                timeout=60,
            )
            # 金蝶返回的是二维数组，每行按字段顺序排列
            raw = resp.json()
            return self._parse_bill_result(raw, fields)
        except Exception as e:
            log.error(f"❌ 查询 {form_id} 失败: {e}")
            return []

    def query_all(self, form_id: str, fields: str = "", filters: str = "",
                  order: str = "", page_size: int = 500) -> list[dict]:
        """分页查询全部数据"""
        all_rows = []
        start = 0
        while True:
            batch = self.query(form_id, fields, filters, order, page_size, start)
            if not batch:
                break
            all_rows.extend(batch)
            if len(batch) < page_size:
                break
            start += page_size
            log.info(f"  已获取 {len(all_rows)} 条...")
        return all_rows

    def _parse_bill_result(self, raw, field_keys: str) -> list[dict]:
        """解析金蝶返回的二维数组为字典列表（无表头行，按字段顺序排列）"""
        if not raw or not isinstance(raw, list) or len(raw) == 0:
            return []
        # 检测错误响应（字段不存在时返回 [[{...}]] 格式）
        if len(raw) == 1 and isinstance(raw[0], list) and len(raw[0]) >= 1 \
           and isinstance(raw[0][0], dict) and "Result" in raw[0][0]:
            err = raw[0][0].get("Result", {}).get("ResponseStatus", {}).get("Errors", [{}])
            msg = err[0].get("Message", "Unknown error") if err else "Unknown error"
            log.error(f"API 查询错误: {msg}")
            return []
        keys = [k.strip() for k in field_keys.split(",") if k.strip()]
        if not keys:
            return []
        rows = []
        for row in raw:
            record = {}
            for i, key in enumerate(keys):
                record[key] = row[i] if i < len(row) else None
            rows.append(record)
        return rows

    # ================================================================
    # 查看单据详情
    # ================================================================

    def view(self, form_id: str, bill_no: str) -> dict:
        """查看单张单据详情"""
        if not self._logged_in:
            if not self.login():
                return {}
        try:
            resp = self.session.post(
                f"{self.base_url}/Kingdee.BOS.WebApi.ServicesStub.DynamicFormService.View.common.kdsvc",
                json={
                    "data": {
                        "FormId": form_id,
                        "CreateOrgId": 0,
                        "Number": bill_no,
                        "Id": "",
                    }
                },
                timeout=30,
            )
            return resp.json()
        except Exception as e:
            log.error(f"❌ 查看 {form_id}/{bill_no} 失败: {e}")
            return {}

    # ================================================================
    # 采购专用快捷方法
    # ================================================================

    def get_purchase_orders(self, filters: str = "", limit: int = 500) -> list[dict]:
        """获取采购订单"""
        fields = (
            "FBillNo,FDate,FSupplierId.FName,FSupplierId.FNumber,"
            "FMaterialId.FName,FMaterialId.FNumber,FMaterialId.FSpecification,"
            "FQty,FPrice,FAmount,"
            "FDocumentStatus,FCloseStatus,FCancelStatus,"
            "FPurchaserId.FName,FPurchaseDeptId.FName"
        )
        return self.query("PUR_PurchaseOrder", fields, filters, "FDate DESC", limit)

    def get_receive_bills(self, filters: str = "", limit: int = 500) -> list[dict]:
        """获取采购入库单"""
        fields = (
            "FBillNo,FDate,FSupplierId.FName,"
            "FMaterialId.FName,FMaterialId.FNumber,"
            "FStockQty,FAmount,FPrice,FStockId.FName,FStockOrgId.FName"
        )
        return self.query("PUR_ReceiveBill", fields, filters, "FDate DESC", limit)

    def get_suppliers(self) -> list[dict]:
        """获取供应商列表"""
        fields = "FNumber,FName,FShortName,FTrade,FBusinessStatus,FForbidStatus,FCreateOrgId.FName,FUseOrgId.FName"
        return self.query_all("BD_Supplier", fields, "", "FNumber", 500)

    def get_materials(self) -> list[dict]:
        """获取物料列表"""
        fields = "FNumber,FName,FSpecification,FMaterialGroup.FName,FBaseUnitId.FName,FErpClsID,FForbidStatus"
        return self.query_all("BD_MATERIAL", fields, "", "FNumber", 500)

    def get_purchase_orders_full(self, date_from: str = "2025-01-01") -> list[dict]:
        """获取全部采购订单（分页）"""
        return self.query_all(
            "PUR_PurchaseOrder",
            "FBillNo,FDate,FSupplierId.FName,FSupplierId.FNumber,"
            "FMaterialId.FName,FMaterialId.FNumber,FMaterialId.FSpecification,"
            "FQty,FPrice,FAmount,"
            "FDocumentStatus,FCloseStatus,"
            "FPurchaserId.FName,FPurchaseDeptId.FName",
            f"FDate >= '{date_from}'",
            "FDate DESC",
        )


# ================================================================
# 快速测试
# ================================================================
if __name__ == "__main__":
    from config import BASE_URL, ACCTID, USERNAME, PASSWORD

    client = KingdeeClient(BASE_URL, ACCTID, USERNAME, PASSWORD)
    if client.login():
        orders = client.get_purchase_orders(limit=10)
        print(f"获取到 {len(orders)} 条采购订单")
        for o in orders[:3]:
            print(json.dumps(o, ensure_ascii=False, indent=2))
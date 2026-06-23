"""
快速测试脚本 — 只需填写 acctid 即可测试
"""
import requests
import json
import sys

BASE_URL = "http://erp.jie-ti.com/k3cloud"
USERNAME = "夏秀轩"
PASSWORD = "Xxx123456"

def test_login(acctid):
    """测试账套ID是否有效"""
    print(f"\n🔍 测试账套ID: {acctid}")
    try:
        resp = requests.post(
            f"{BASE_URL}/Kingdee.BOS.WebApi.ServicesStub.AuthService.Login.common.kdsvc",
            json={
                "acctid": acctid,
                "username": USERNAME,
                "password": PASSWORD,
                "lcid": 2052,
            },
            timeout=15,
        )
        data = resp.json()
        print(f"   状态码: {resp.status_code}")
        print(f"   响应: {json.dumps(data, ensure_ascii=False, indent=2)[:500]}")
        return resp.status_code == 200 and "LoginSuccess" in str(data)
    except Exception as e:
        print(f"   失败: {e}")
        return False


def try_find_acctid():
    """尝试从登录页面推断账套ID"""
    print("🔍 尝试从服务器获取账套信息...\n")

    # 尝试访问各种可能的端点
    endpoints = [
        "/Kingdee.BOS.WebApi.ServicesStub.AuthService.GetAccountList.common.kdsvc",
        "/k3cloud/Kingdee.BOS.WebApi.ServicesStub.AuthService.GetAccountList.common.kdsvc",
    ]

    for ep in endpoints:
        try:
            url = f"http://erp.jie-ti.com{ep}"
            resp = requests.get(url, timeout=10)
            print(f"  GET {ep}: {resp.status_code}")
            if resp.status_code == 200:
                print(f"    响应: {resp.text[:300]}")
        except Exception as e:
            print(f"  GET {ep}: {e}")

    # 尝试获取登录页
    print("\n  尝试获取 HTML5 登录页...")
    try:
        resp = requests.get(f"{BASE_URL}/html5/", timeout=10)
        print(f"  状态码: {resp.status_code}")
        # 查找 acctid
        import re
        for pattern in [r'acctid["\']?\s*[=:]\s*["\']?([^"&\'\s,}]+)', r'数据中心[ID|id]*["\']?\s*[=:]\s*["\']?([^"&\'\s,}]+)']:
            matches = re.findall(pattern, resp.text)
            if matches:
                print(f"  找到可能的ID: {matches}")
    except Exception as e:
        print(f"  失败: {e}")


if __name__ == "__main__":
    # 如果命令行传了 acctid
    if len(sys.argv) > 1:
        test_login(sys.argv[1])
    else:
        try_find_acctid()
        print("\n" + "=" * 60)
        print("💡 请到浏览器中登录金蝶云星空，在地址栏找到 acctid=xxxxx")
        print("   然后运行: python test_connection.py <你的acctid>")
        print("=" * 60)
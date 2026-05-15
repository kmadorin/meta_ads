SNIPPET = '''import os
import hmac
import hashlib

META_GRAPH_API_VERSION = "v24.0"
META_GRAPH_API_BASE = f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"


async def make_api_request(endpoint, access_token, params=None, method="GET"):
    if not access_token:
        return {"error": {"message": "No access token provided", "code": 190}}

    app_secret = os.environ.get("META_APP_SECRET")
    if app_secret:
        appsecret_proof = hmac.new(
            app_secret.encode("utf-8"),
            access_token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        params = params or {}
        params["appsecret_proof"] = appsecret_proof
    return {"ok": True}
'''

"""Read publishable template metadata without exposing market credentials or templates."""
import json
from console.utils.restful_client import apiException, get_market_client


@apiException
def market_template_candidates(market):
    client = get_market_client(market.access_key, market.url)
    # The legacy SDK rejects versions=null on a newly created template. Read the
    # owned-template response directly and return only the selection metadata.
    response = client.get_app_temp_list(market_domain=market.domain, page=1, page_size=-1, _preload_content=False)
    try:
        body = json.loads(response.data)
    finally:
        response.release_conn()
    return [{"id": app["appKeyID"], "name": app["name"], "status": app.get("status", ""),
             "versions": [version["appVersion"] for version in app.get("versions") or []]}
            for app in body.get("apps") or []]

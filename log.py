import datetime
import json
import os
import runpy
import sys
import traceback
import requests

WEB_LOG_FILE = os.environ.get("NEXUS_WEB_LOG", "nexus_web_requests.log")
MASK_SENSITIVE = os.environ.get("NEXUS_MASK_WEB", "0") == "1"

_log_fp = open(WEB_LOG_FILE, "a", encoding="utf-8", buffering=1)
_orig_request = requests.Session.request


def write_web_log(kind: str, payload: dict):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    line = json.dumps({"ts": ts, "kind": kind, **payload}, ensure_ascii=False)
    _log_fp.write(line + "\n")
    _log_fp.flush()


def sanitize_body(body):
    if not MASK_SENSITIVE or body is None:
        return body
    if isinstance(body, dict):
        masked = {}
        for k, v in body.items():
            if k.lower() in ("password", "pw", "key", "token", "t", "secret", "sig", "email"):
                masked[k] = "<MASKED>"
            else:
                masked[k] = sanitize_body(v)
        return masked
    return body


def hooked_session_request(self, method, url, *args, **kwargs):
    req_json = kwargs.get("json")
    req_data = kwargs.get("data")
    req_headers = kwargs.get("headers")

    write_web_log(
        "REQUEST",
        {
            "method": str(method).upper(),
            "url": str(url),
            "headers": req_headers,
            "json": sanitize_body(req_json),
            "data": "<MASKED>" if MASK_SENSITIVE and req_data is not None else req_data,
        },
    )

    try:
        resp = _orig_request(self, method, url, *args, **kwargs)
    except Exception as exc:
        write_web_log(
            "REQUEST_ERROR",
            {
                "method": str(method).upper(),
                "url": str(url),
                "error": repr(exc),
            },
        )
        raise

    # Yanıt gövdesini tüketmeden güvenli şekilde okumaya çalış
    body_preview = None
    try:
        raw_text = resp.text
        body_preview = raw_text[:2000] + ("...(truncated)" if len(raw_text) > 2000 else "")
    except Exception:
        body_preview = "<unreadable>"

    write_web_log(
        "RESPONSE",
        {
            "method": str(method).upper(),
            "url": str(resp.url),
            "status": resp.status_code,
            "elapsed_ms": round(resp.elapsed.total_seconds() * 1000, 1),
            "body": body_preview,
        },
    )
    return resp


def main():
    if len(sys.argv) < 2:
        print("Kullanım: python -u nexus_web_sniffer.py <nexus_betigi.py> [argümanlar...]")
        sys.exit(1)

    target = sys.argv[1]
    if not os.path.exists(target):
        print(f"Hedef dosya bulunamadı: {target}")
        sys.exit(1)

    sys.argv = sys.argv[1:]
    target_dir = os.path.dirname(os.path.abspath(target))
    if target_dir not in sys.path:
        sys.path.insert(0, target_dir)

    requests.Session.request = hooked_session_request

    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit:
        raise
    except Exception:
        write_web_log("UNHANDLED_EXCEPTION", {"traceback": traceback.format_exc().strip()})
        raise
    finally:
        requests.Session.request = _orig_request
        _log_fp.close()


if __name__ == "__main__":
    main()

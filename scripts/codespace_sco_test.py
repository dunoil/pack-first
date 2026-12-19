"""Five SCO wiring checks for Pack First. Stdlib only.

Checks: backend version, dataset load attempt via bulkupload,
productinventories count, salesorders count, supplier data presence.
Prints one JSON object per check so results are machine readable.
"""
import base64
import json
import os
import time
import urllib.request
import urllib.error
import uuid
from pathlib import Path

BASE = os.environ.get("SCO_BASE", "http://localhost:52773")
AUTH = base64.b64encode(b"superuser:SYS").decode()
DATASET = Path("/tmp/sc-contest/dataset")


def call(method, path, body=None, ctype="application/json", timeout=60):
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Authorization", "Basic " + AUTH)
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, data=data, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
    except Exception as e:  # connection refused while booting, etc.
        return 0, {}, f"{type(e).__name__}: {e}"


def report(name, **kw):
    print(json.dumps({"check": name, **kw}), flush=True)


def main():
    # Check 1: backend version, wait for boot up to 12 minutes.
    deadline = time.time() + 720
    status, body = 0, ""
    while time.time() < deadline:
        status, _, body = call("GET", "/api/SC/scdata/v1/backend-version", timeout=15)
        if status == 200:
            break
        print(f"waiting for SCO api, status={status}", flush=True)
        time.sleep(15)
    report("backend_version", status=status, body=body[:300])

    # Data model discovery.
    status, _, body = call("GET", "/api/SC/scmodel/v1/objects", timeout=30)
    report("model_objects", status=status, bytes=len(body), head=body[:200])

    # Check 2: dataset load attempt, one bulkupload per CSV.
    uploads = {}
    if DATASET.is_dir():
        for csv_file in sorted(DATASET.glob("*.csv")):
            boundary = uuid.uuid4().hex
            payload = (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{csv_file.name}"\r\n'
                "Content-Type: text/csv\r\n\r\n"
            ).encode() + csv_file.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            status, _, body = call(
                "POST", "/api/SC/scdata/v1/bulkupload", payload,
                ctype=f"multipart/form-data; boundary={boundary}", timeout=120,
            )
            uploads[csv_file.name] = {"status": status, "body": body[:200]}
            print(f"upload {csv_file.name}: {status}", flush=True)
    report("bulkupload", uploads=uploads)
    time.sleep(30)

    # Checks 3 to 5: counts with pagination safe reads.
    for name, path in [
        ("productinventories", "/api/SC/scdata/v1/productinventories?pageSize=1000&pageIndex=0"),
        ("salesorders", "/api/SC/scdata/v1/salesorders?pageSize=1000&pageIndex=0"),
        ("salesorderlines", "/api/SC/scdata/v1/salesorderlines?pageSize=1000&pageIndex=0"),
        ("suppliers", "/api/SC/scdata/v1/suppliers?pageSize=1000&pageIndex=0"),
        ("products", "/api/SC/scdata/v1/products?pageSize=1000&pageIndex=0"),
    ]:
        status, headers, body = call("GET", path, timeout=60)
        count = None
        try:
            parsed = json.loads(body)
            if isinstance(parsed, list):
                count = len(parsed)
            elif isinstance(parsed, dict):
                for key in ("data", "results", "items", "records"):
                    if isinstance(parsed.get(key), list):
                        count = len(parsed[key])
                        break
        except Exception:
            pass
        report(name, status=status, count=count,
               return_count=headers.get("returnCount") or headers.get("ReturnCount"),
               head=body[:300])


if __name__ == "__main__":
    main()

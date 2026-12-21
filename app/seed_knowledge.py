"""Upload data/curriculum.md into the Meko datapack knowledge base.

Usage (after registering a Meko account and creating a datapack):
    MEKO_API_KEY=... MEKO_DATAPACK_ID=... python3 app/seed_knowledge.py
"""
from __future__ import annotations

import base64
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

from meko_client import MekoClient, find_first

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    api_key = os.environ.get("MEKO_API_KEY", "").strip()
    datapack_id = os.environ.get("MEKO_DATAPACK_ID", "").strip()
    if not api_key or not datapack_id:
        print("Set MEKO_API_KEY and MEKO_DATAPACK_ID first (see docs/).")
        return 2
    path = ROOT / "data" / "curriculum.md"
    data = path.read_bytes()
    client = MekoClient(api_key, datapack_id,
                        os.environ.get("MEKO_MCP_URL",
                                       "https://mcp.mekodata.ai/mcp"))
    conv = client.call_tool("conversation_create", {
        "agent_id": "diagnostic-agent",
        "session_id": "studytrace-seed-knowledge",
        "title": "StudyTrace curriculum seed"})
    from meko_client import find_first as _ff
    conv_id = _ff(conv, {"conversation_id", "id"})
    result = client.call_tool("knowledgebase_upload_document", {
        "filename": path.name,
        "size": len(data),
        "content_hash": hashlib.sha256(data).hexdigest(),
        "content_head_base64": base64.b64encode(data[:3072]).decode(),
        "agent_id": "diagnostic-agent",
        "conversation_id": conv_id,
    })
    if find_first(result, {"already_uploaded"}):
        print("Curriculum already in the datapack knowledge base.")
        return 0
    # Meko returns a presigned S3 POST: url + form fields; the file part
    # must come last in the multipart body.
    import json as _json
    from meko_client import extract_texts
    payload = {}
    for text in extract_texts(result):
        try:
            payload = _json.loads(text)
            break
        except Exception:
            continue
    url, fields = payload.get("url"), payload.get("fields", {})
    if not url:
        print(f"No upload URL in Meko response: {result}")
        return 1
    boundary = "----studytrace" + hashlib.sha256(data).hexdigest()[:16]
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{k}"\r\n\r\n{v}\r\n').encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="file"; filename="{path.name}"\r\n'
             "Content-Type: text/markdown\r\n\r\n").encode() + data
    body += f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        print(f"Uploaded curriculum.md (HTTP {resp.status}); Meko will index it.")
    key = payload.get("key")
    if key:
        status = client.call_tool("knowledgebase_document_status", {
            "document_key": key, "agent_id": "diagnostic-agent",
            "conversation_id": conv_id})
        print(f"Indexing status: {status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

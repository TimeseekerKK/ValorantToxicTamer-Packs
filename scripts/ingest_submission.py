"""Extract and validate a quote pack from an approved GitHub Discussion submission."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from validate_pack import MAX_PACK_BYTES, validate_pack_payload

SECTION_RE = re.compile(r"(?ms)^#{2,3}\s+语录包\s+JSON\s+内容\s*\r?\n(.*?)(?=^#{2,3}\s+|\Z)")
FENCE_RE = re.compile(r"(?s)```(?:json)?\s*\r?\n(.*?)```")


def extract_json_text(body: str) -> str:
    section_match = SECTION_RE.search(body)
    scope = section_match.group(1).strip() if section_match else body.strip()
    fence_match = FENCE_RE.search(scope)
    candidate = fence_match.group(1).strip() if fence_match else scope
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end != -1 and end > start:
        return candidate[start : end + 1].strip()
    raise ValueError("未能从 Discussion 正文中找到有效的语录包 JSON 内容，请确认已粘贴完整的 .vttpack.json 内容。")


def generate_auto_pack_id(payload: dict, discussion_number: str = "") -> str:
    canonical = json.dumps(payload.get("categories", []), ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]
    digits = re.sub(r"[^0-9]", "", discussion_number)
    if digits:
        return f"pack-d{digits}-{digest}"
    return f"pack-{digest}"


REQUIRED_CONFIRMATIONS = (
    "我已核对全部消息内容,不含色情涉政或广告引流,后果自负",
    "我同意将本语录包以 CC0-1.0 方式公开共享供社区玩家自由导入与使用",
)


def verify_confirmations(body: str) -> None:
    for line in REQUIRED_CONFIRMATIONS:
        pattern = re.compile(rf"(?im)^\s*-\s*\[x\]\s*{re.escape(line)}\s*$")
        if not pattern.search(body):
            raise ValueError(f"投稿正文缺少已勾选的确认项：{line}")


def ingest_submission(
    body: str,
    packs_dir: Path,
    *,
    allow_custom_id: bool = False,
    discussion_number: str = "",
) -> Path:
    verify_confirmations(body)
    raw_text = extract_json_text(body)
    if len(raw_text.encode("utf-8")) > MAX_PACK_BYTES:
        raise ValueError("投稿语录包 JSON 超过 1 MiB 大小上限。")
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"语录包 JSON 解析失败：{exc}") from exc

    if isinstance(payload, dict) and isinstance(payload.get("meta"), dict):
        if not allow_custom_id or not str(payload["meta"].get("id", "")).strip():
            payload["meta"]["id"] = generate_auto_pack_id(payload, discussion_number)

    normalized = validate_pack_payload(payload)
    if not normalized["meta"]["updated_at"]:
        normalized["meta"]["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    pack_id = normalized["meta"]["id"]
    packs_dir.mkdir(parents=True, exist_ok=True)
    target = packs_dir / f"{pack_id}.vttpack.json"
    serialized = json.dumps(normalized, ensure_ascii=False, indent=2) + "\n"
    if len(serialized.encode("utf-8")) > MAX_PACK_BYTES:
        raise ValueError("格式化后的语录包超过 1 MiB 上限。")
    target.write_text(serialized, encoding="utf-8")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest an approved quote pack Discussion into packs/."
    )
    parser.add_argument("--body-file", type=Path, help="Path to file containing the Discussion body.")
    parser.add_argument("--packs", type=Path, default=Path("packs"))
    args = parser.parse_args()

    if args.body_file:
        body = args.body_file.read_text(encoding="utf-8")
    else:
        body = os.environ.get("SUBMISSION_BODY", "")
    if not body.strip():
        print("投稿正文为空。", file=sys.stderr)
        return 1

    author = os.environ.get("SUBMISSION_AUTHOR", "").strip()
    repo_owner = os.environ.get("REPO_OWNER", "").strip()
    discussion_number = os.environ.get("DISCUSSION_NUMBER", "").strip()
    allow_custom_id = bool(author and repo_owner and author.casefold() == repo_owner.casefold())

    target = ingest_submission(
        body,
        args.packs,
        allow_custom_id=allow_custom_id,
        discussion_number=discussion_number,
    )
    pack = json.loads(target.read_text(encoding="utf-8"))
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as fh:
            fh.write(f"pack_id={pack['meta']['id']}\n")
            fh.write(f"pack_name={pack['meta']['name']}\n")
            fh.write(f"pack_path={target.as_posix()}\n")
    print(f"Ingested {target.as_posix()} ({pack['meta']['name']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

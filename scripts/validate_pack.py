"""Validate ValorantToxicTamer quote packs (*.vttpack.json)."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unicodedata

PACK_FORMAT = "vtt-pack"
PACK_SCHEMA = 1
MAX_PACK_BYTES = 1024 * 1024
MAX_PACK_CATEGORIES = 20
MAX_PACK_MESSAGES = 2000
MAX_PACK_TAGS = 5
PACK_ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_-]{0,62}[a-z0-9])?$")

# Basic high-confidence abuse/spam keyword pre-check (case-insensitive).
BLOCKED_PATTERNS = [
    re.compile(r"(?:nmsl|cnm|sb玩意|操你妈|草泥马|滚蛋妈|你妈死了|死全家)", re.IGNORECASE),
    re.compile(r"(?:加v|加微|vx[:：\s]*[a-z0-9_-]{4,}|代练|陪玩接单|外挂|透视自瞄)", re.IGNORECASE),
]


def _has_forbidden_chars(text: str, allow_format: bool = False) -> bool:
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in {"Cc", "Cs", "Zl", "Zp"}:
            return True
        if not allow_format and cat in {"Cf", "Co", "Cn"}:
            return True
    return False


def validate_single_line(value: object, min_len: int, max_len: int, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} 必须是字符串")
    if value.strip() != value:
        raise ValueError(f"{field} 不能包含首尾空白")
    if not (min_len <= len(value) <= max_len):
        raise ValueError(f"{field} 长度需在 {min_len}–{max_len} 字符之间")
    if _has_forbidden_chars(value, allow_format=False):
        raise ValueError(f"{field} 包含非法控制或格式字符")
    return value


def validate_message(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("消息必须是非空单行文本")
    if _has_forbidden_chars(value, allow_format=True):
        raise ValueError("消息不能包含控制字符或换行分隔符")
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(value):
            raise ValueError(f"消息触发内容合规拦截规则：{value[:32]}")
    return value


def validate_pack_payload(payload: object, expected_id: str | None = None) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("语录包根节点必须是 JSON 对象")
    if payload.get("format") != PACK_FORMAT:
        raise ValueError("format 必须为 vtt-pack")
    if type(payload.get("schema")) is not int or payload["schema"] != PACK_SCHEMA:
        raise ValueError("schema 必须为整数 1")

    meta = payload.get("meta")
    if not isinstance(meta, dict):
        raise ValueError("缺少 meta 对象")
    pack_id = meta.get("id")
    if not isinstance(pack_id, str) or not PACK_ID_RE.fullmatch(pack_id):
        raise ValueError("meta.id 需为 1-64 位小写字母、数字、连字符或下划线，且不能以符号开头或结尾")
    if expected_id is not None and pack_id != expected_id:
        raise ValueError(f"meta.id ({pack_id}) 与文件名 ({expected_id}) 不一致")

    name = validate_single_line(meta.get("name"), 1, 40, "meta.name")
    author = validate_single_line(meta.get("author"), 1, 32, "meta.author")
    description = validate_single_line(meta.get("description", ""), 0, 200, "meta.description")
    pack_version = validate_single_line(meta.get("pack_version", "1.0.0"), 1, 24, "meta.pack_version")
    if any(ch.isspace() for ch in pack_version):
        raise ValueError("meta.pack_version 不能包含空格")
    updated_at = meta.get("updated_at", "")
    if updated_at:
        validate_single_line(updated_at, 1, 32, "meta.updated_at")
    license_name = meta.get("license", "CC0-1.0")
    if license_name:
        validate_single_line(license_name, 1, 32, "meta.license")

    for text in (name, author, description):
        for pattern in BLOCKED_PATTERNS:
            if pattern.search(text):
                raise ValueError("元信息触发内容合规拦截规则")

    raw_tags = meta.get("tags", [])
    if not isinstance(raw_tags, list) or len(raw_tags) > MAX_PACK_TAGS:
        raise ValueError("meta.tags 必须是数组且最多包含 5 个标签")
    seen_tags = set()
    tags = []
    for raw_tag in raw_tags:
        tag = validate_single_line(raw_tag, 1, 16, "tag")
        folded = tag.casefold()
        if folded in seen_tags:
            raise ValueError(f"存在重复标签：{tag}")
        seen_tags.add(folded)
        tags.append(tag)

    raw_categories = payload.get("categories")
    if not isinstance(raw_categories, list) or not (1 <= len(raw_categories) <= MAX_PACK_CATEGORIES):
        raise ValueError("categories 需包含 1–20 个分类")

    seen_categories = set()
    total_messages = 0
    categories = []
    for cat in raw_categories:
        if not isinstance(cat, dict):
            raise ValueError("每个分类必须是对象")
        cat_name = validate_single_line(cat.get("name"), 1, 40, "category.name")
        if cat_name == "全部消息":
            raise ValueError("分类名不能使用内置名称「全部消息」")
        folded = cat_name.casefold()
        if folded in seen_categories:
            raise ValueError(f"存在重复分类名：{cat_name}")
        seen_categories.add(folded)
        raw_messages = cat.get("messages")
        if not isinstance(raw_messages, list) or not raw_messages:
            raise ValueError(f"分类「{cat_name}」不能为空")
        total_messages += len(raw_messages)
        if total_messages > MAX_PACK_MESSAGES:
            raise ValueError("单个语录包最多包含 2000 条消息")
        messages = [validate_message(m) for m in raw_messages]
        categories.append({"name": cat_name, "messages": messages})

    raw_wheel = payload.get("recommended_wheel", [])
    if not isinstance(raw_wheel, list) or len(raw_wheel) > 6:
        raise ValueError("recommended_wheel 最多包含 6 个分类")
    seen_wheel = set()
    wheel = []
    for item in raw_wheel:
        if not isinstance(item, str):
            raise ValueError("recommended_wheel 项必须是字符串")
        folded = item.casefold()
        if folded not in seen_categories or folded in seen_wheel:
            raise ValueError(f"recommended_wheel 引用了无效或重复的分类：{item}")
        seen_wheel.add(folded)
        wheel.append(item)

    return {
        "format": PACK_FORMAT,
        "schema": PACK_SCHEMA,
        "meta": {
            "id": pack_id,
            "name": name,
            "author": author,
            "description": description,
            "tags": tags,
            "pack_version": pack_version,
            "updated_at": updated_at,
            "license": license_name or "CC0-1.0",
        },
        "categories": categories,
        "recommended_wheel": wheel,
    }


def validate_pack_file(path: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) > MAX_PACK_BYTES:
        raise ValueError(f"{path.name} 超过 1 MiB 上限")
    if not path.name.endswith(".vttpack.json"):
        raise ValueError(f"{path.name} 必须以 .vttpack.json 结尾")
    expected_id = path.name[: -len(".vttpack.json")]
    data = json.loads(raw.decode("utf-8-sig"))
    return validate_pack_payload(data, expected_id=expected_id)


def main(argv: list[str]) -> int:
    targets = [Path(arg) for arg in argv[1:]] if len(argv) > 1 else sorted(Path("packs").glob("*.vttpack.json"))
    if not targets:
        print("未找到任何 .vttpack.json 语录包文件。", file=sys.stderr)
        return 1
    seen_ids = set()
    for path in targets:
        pack = validate_pack_file(path)
        pid = pack["meta"]["id"]
        if pid in seen_ids:
            raise ValueError(f"重复的语录包 ID：{pid}")
        seen_ids.add(pid)
        total = sum(len(c["messages"]) for c in pack["categories"])
        print(f"OK  {path.name}  ({pack['meta']['name']} · {len(pack['categories'])} 类 / {total} 条)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

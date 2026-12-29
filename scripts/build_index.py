"""Build static GitHub Pages output (index.json + packs/*.vttpack.json)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

from validate_pack import validate_pack_file


INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ValorantToxicTamer 社区语录广场数据源</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; max-width: 720px; margin: 48px auto; padding: 0 20px; line-height: 1.7; color: #18202b; }
    code { background: #f2f4f7; padding: 2px 6px; border-radius: 4px; }
    a { color: #e13242; text-decoration: none; }
    a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <h1>ValorantToxicTamer 社区语录广场数据源</h1>
  <p>本站点用于向 ValorantToxicTamer 客户端提供静态语录包索引与文件下载，请在软件左侧栏打开 <strong>「语录广场」</strong> 浏览、预览并合并导入。</p>
  <ul>
    <li>静态目录索引：<a href="./index.json"><code>index.json</code></a></li>
    <li>投稿与维护仓库：<a href="https://github.com/TimeseekerKK/ValorantToxicTamer-Packs">TimeseekerKK/ValorantToxicTamer-Packs</a></li>
    <li>主程序项目：<a href="https://github.com/TimeseekerKK/ValorantToxicTamer">TimeseekerKK/ValorantToxicTamer</a></li>
  </ul>
</body>
</html>
"""


def build_site(packs_dir: Path, out_dir: Path) -> dict:
    pack_files = sorted(packs_dir.glob("*.vttpack.json"))
    out_packs = out_dir / "packs"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_packs.mkdir(parents=True, exist_ok=True)

    entries = []
    seen_ids = set()
    for path in pack_files:
        pack = validate_pack_file(path)
        meta = pack["meta"]
        pack_id = meta["id"]
        if pack_id in seen_ids:
            raise ValueError(f"重复的语录包 ID：{pack_id}")
        seen_ids.add(pack_id)

        raw_bytes = path.read_bytes()
        digest = f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"
        shutil.copyfile(path, out_packs / path.name)

        categories = pack["categories"]
        samples = []
        for cat in categories:
            for msg in cat["messages"]:
                samples.append(msg)
                if len(samples) >= 7:
                    break
            if len(samples) >= 7:
                break

        entries.append(
            {
                "id": pack_id,
                "name": meta["name"],
                "author": meta["author"],
                "description": meta.get("description", ""),
                "tags": meta.get("tags", []),
                "pack_version": meta.get("pack_version", "1.0.0"),
                "updated_at": meta.get("updated_at", ""),
                "category_count": len(categories),
                "message_count": sum(len(c["messages"]) for c in categories),
                "category_names": [c["name"] for c in categories],
                "sample_messages": samples,
                "path": f"packs/{path.name}",
                "size": len(raw_bytes),
                "sha256": digest,
            }
        )

    entries.sort(key=lambda item: (item["updated_at"], item["id"]), reverse=True)
    index = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "packs": entries,
    }
    (out_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description="Build GitHub Pages static site for quote packs.")
    parser.add_argument("--packs", type=Path, default=Path("packs"))
    parser.add_argument("--out", type=Path, default=Path("dist"))
    args = parser.parse_args()
    index = build_site(args.packs, args.out)
    print(f"Built {len(index['packs'])} pack(s) into {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

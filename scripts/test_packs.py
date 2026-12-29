"""Unit tests for quote pack validation, index generation, and Discussion ingestion."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_index import build_site
from ingest_submission import ingest_submission
from validate_pack import validate_pack_file, validate_pack_payload


def sample_pack(pack_id: str = "demo-pack") -> dict:
    return {
        "format": "vtt-pack",
        "schema": 1,
        "meta": {
            "id": pack_id,
            "name": "优雅示例包",
            "author": "TimeseekerKK",
            "description": "测试用合规语录包",
            "tags": ["优雅回怼", "整活玩梗"],
            "pack_version": "1.0.0",
            "updated_at": "2026-12-29",
            "license": "CC0-1.0",
        },
        "categories": [
            {
                "name": "优雅回怼",
                "messages": [
                    "你这枪法很有艺术感",
                    "别急，下把看你发挥",
                    "听君一席话如听一席话",
                    "这波我给满分",
                    "先冷静两回合",
                    "观战视角确实清楚",
                ],
            },
            {"name": "整活玩梗", "messages": ["经济局全靠信仰", "鼠标垫太滑了"]},
        ],
        "recommended_wheel": ["优雅回怼", "整活玩梗"],
    }


class PackScriptsTest(unittest.TestCase):
    def test_validate_rejects_bad_content_and_accepts_valid(self) -> None:
        pack = validate_pack_payload(sample_pack(), expected_id="demo-pack")
        self.assertEqual(pack["meta"]["id"], "demo-pack")

        bad = sample_pack()
        bad["categories"][0]["messages"].append("加微 vx:abc12345 接代练")
        with self.assertRaises(ValueError):
            validate_pack_payload(bad)

        bad_id = sample_pack("-bad")
        with self.assertRaises(ValueError):
            validate_pack_payload(bad_id)

    def test_build_site_outputs_verified_index_and_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packs_dir = root / "packs"
            out_dir = root / "dist"
            packs_dir.mkdir()
            pack_path = packs_dir / "demo-pack.vttpack.json"
            pack_path.write_text(
                json.dumps(sample_pack(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            index = build_site(packs_dir, out_dir)
            self.assertEqual(index["schema"], 1)
            self.assertEqual(len(index["packs"]), 1)
            entry = index["packs"][0]
            copied = out_dir / entry["path"]
            self.assertTrue(copied.is_file())
            raw = copied.read_bytes()
            self.assertEqual(entry["size"], len(raw))
            self.assertEqual(entry["sha256"], f"sha256:{hashlib.sha256(raw).hexdigest()}")
            self.assertEqual(len(entry["sample_messages"]), 7)
            self.assertTrue((out_dir / ".nojekyll").is_file())
            self.assertTrue((out_dir / "index.html").is_file())

    def test_ingest_discussion_extracts_compact_and_pretty_json(self) -> None:
        compact_json = json.dumps(sample_pack("from-discussion"), ensure_ascii=False)
        body = (
            "## 语录包信息\n\n"
            "- 名称：优雅示例包\n"
            "- 作者：TimeseekerKK\n\n"
            "## 合规与授权确认\n\n"
            "- [x] 我已核对全部消息内容,不含色情涉政或广告引流,后果自负\n"
            "- [x] 我同意将本语录包以 CC0-1.0 方式公开共享供社区玩家自由导入与使用\n\n"
            "## 语录包 JSON 内容\n\n```json\n"
            f"{compact_json}\n"
            "```\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            packs_dir = Path(tmp) / "packs"
            auto_written = ingest_submission(
                body, packs_dir, allow_custom_id=False, discussion_number="12"
            )
            self.assertTrue(auto_written.name.startswith("pack-d12-"))
            self.assertNotEqual(auto_written.name, "from-discussion.vttpack.json")
            auto_validated = validate_pack_file(auto_written)
            self.assertTrue(auto_validated["meta"]["id"].startswith("pack-d12-"))

            owner_written = ingest_submission(
                body, packs_dir, allow_custom_id=True, discussion_number="13"
            )
            self.assertEqual(owner_written.name, "from-discussion.vttpack.json")
            validated = validate_pack_file(owner_written)
            self.assertEqual(validated["meta"]["id"], "from-discussion")

            unchecked = body.replace("- [x] 我已核对", "- [ ] 我已核对")
            with self.assertRaises(ValueError):
                ingest_submission(unchecked, packs_dir, allow_custom_id=True, discussion_number="14")

            # Tolerate leftover placeholder hint line inside the json code fence.
            messy_body = body.replace(
                f"```json\n{compact_json}",
                f"```json\n请删除本行并按 Ctrl + V 粘贴客户端已复制的语录包 JSON 内容\n{compact_json}\n大佬求过审",
            )
            messy_written = ingest_submission(
                messy_body, packs_dir, allow_custom_id=False, discussion_number="15"
            )
            self.assertTrue(messy_written.name.startswith("pack-d15-"))
            validate_pack_file(messy_written)


if __name__ == "__main__":
    unittest.main()

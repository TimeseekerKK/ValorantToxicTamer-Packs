# ValorantToxicTamer 社区语录广场（数据包仓库）

本仓库为 [ValorantToxicTamer](https://github.com/TimeseekerKK/ValorantToxicTamer) 的独立社区语录包托管与 GitHub Pages 发布仓库，与主程序源码解耦。

- **在线目录地址**：`https://timeseekerkk.github.io/ValorantToxicTamer-Packs/index.json`
- **默认授权**：本仓库收录的社区语录包默认采用 `CC0-1.0` 公共领域贡献协议，详情见 [POLICY.md](POLICY.md)。

## 如何投稿

1. 在 ValorantToxicTamer 客户端打开左侧栏 **「语录广场 → 投稿与分享」**。
2. 勾选想要分享的分类，填写包名、作者署名、简介与标签（推荐预设标签：`优雅回怼`、`整活玩梗`）。
3. 点击 **「前往 GitHub 投稿」**，客户端会自动复制通过本地校验的语录包 JSON 并打开预填好的 Issue 投稿表单。
4. 粘贴语录包 JSON，勾选合规与授权声明后提交 Issue。
5. 维护者审阅通过并打上 `approved` 标签后，GitHub Actions 会自动校验、合入 `packs/` 并同步上线至 GitHub Pages。

熟悉 Git 的用户也可以直接向 `packs/<id>.vttpack.json` 提交 Pull Request，PR 检查通过并合并后同样自动上线。

## 本地校验与构建

```bash
python -B -X utf8 -m unittest -v scripts/test_packs.py
python -B -X utf8 scripts/build_index.py --out dist
```

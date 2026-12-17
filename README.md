# liminal-feishu-docs

把本地 Markdown 周报和实验计划连同图片、表格写入飞书云文档的 Codex 技能。

> $liminal-feishu-docs 把 4 月 13 日的实验计划追加到我指定的飞书文档末尾，保留原图和表格。

Codex 会先按文件名和日期列出候选，确认飞书链接与插入位置，写入前检查重复内容，保存后回读核对。只想看看候选时，可以说“只扫描，不写入”。

## 安装

新安装时运行以下命令，然后重启 Codex。如果已经安装同名技能，请先保留自己的路径配置和定制内容。

```sh
git clone https://github.com/LIJiawei-ai/liminal-feishu-docs.git \
  "${CODEX_HOME:-$HOME/.codex}/skills/liminal-feishu-docs"
```

- **本地扫描**使用 Python 3.9 或更高版本，无需第三方 Python 包。
- **图文预览**需要 [Pandoc](https://pandoc.org/installing.html)，已用 3.8 测试。macOS 可用 `brew install pandoc`。
- **写入飞书**需要 Codex 能操作飞书连接器或已登录的浏览器，且账号能编辑目标文档。Python 脚本只负责本地扫描与预览，不会自行上传。

## 用示例试跑

下面的命令只读取[两份虚构样例](examples)，在当前目录的 `work/feishu` 下生成预览。打开返回的 `preview` 地址即可检查排版。

```sh
SKILL_DIR="${CODEX_HOME:-$HOME/.codex}/skills/liminal-feishu-docs"
python3 "$SKILL_DIR/scripts/prepare.py" --root "$SKILL_DIR/examples" scan
python3 "$SKILL_DIR/scripts/prepare.py" --root "$SKILL_DIR/examples" \
  prepare "docs-expri0413/后续实验路线_20260413.md" --out work/feishu
```

## 使用自己的文档

在对话中告诉 Codex 文档库路径，或在启动 Codex 的环境里设置 `LIMINAL_FEISHU_DOCS_ROOT`。脚本按 `--root`、环境变量、当前目录下的 `docs/` 依次确定文档库。

| 类型 | 文档库下的目录 | 支持的文件名前缀 |
| --- | --- | --- |
| 周报 | `docs_YYYYMMDD/` | 周报、研究周报、工作周报、组会周报 |
| 实验计划 | `docs-expriMMDD/` | 实验计划、实验路线、实验方案，也可加“后续” |

例如 `docs_20260412/研究周报_2026-04-06_04-12.md`。脚本只扫描归档目录的直接子文件，排除草稿、备份、模板及提示词。实验计划目录使用 `expri` 这一拼写，建议在文件名里写完整年月日以区分年份。

图片按 Markdown 文件所在目录解析，可使用文档库内的 PNG、JPEG、GIF 和 WebP，例如 `![采样结果](figures/result.png)`。缺失图片、远程图片和库外路径会触发提示。预览内嵌图片，命令输出含本地路径，请勿将私人预览或日志提交到公开仓库。

完整操作流程见 [SKILL.md](SKILL.md)。

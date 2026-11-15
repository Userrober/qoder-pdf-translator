# qoder-pdf-translator

把英文 PDF（论文/技术文档）翻译成**保留原版排版、图表、公式**的中文 PDF，输出**左右对照版**与纯中文版。

核心思路：用 [BabelDOC](https://github.com/funstory-ai/BabelDOC) 做 PDF 解析与排版还原，翻译引擎接你自己的 **Qoder 订阅**（通过 [waygate-qoder](https://github.com/zhanghaojie513/waygate-qoder) 反代成本机 OpenAI 兼容 API），无需第三方付费 key。

> 实测：21 页综述全文翻译 **约 100 秒**（Qwen3.8-Flash + 并发 16）。

## 特性

- **排版级还原**：原文版式、图、表、公式、引用标号原位保留，左右对照
- **用自己的 Qoder 订阅**：qoc 直连 Qoder 网关（COSY 签名），不启动 CLI 子进程，快
- **国内网络友好**：自动处理 NO_PROXY、布局模型/字体镜像下载
- **多引擎可选**：qoc 直连（推荐）/ qoder-proxy CLI / 任意 OpenAI 兼容 API
- **零 key 备选**：`self_translate.py` 由助手逐段翻译，完全不依赖外部 API

## 架构

```
PDF ──> BabelDOC（解析 + 布局识别 + 排版还原）
            │  OpenAI 兼容请求
            ▼
        qoc 反代 (127.0.0.1:8789)  ──COSY签名──> Qoder 网关 ──> Qoder 模型
            │
            ▼
        左右对照 PDF + 纯中文 PDF
```

## 安装

需要 Node.js ≥ 20、[uv](https://docs.astral.sh/uv/)。

```bash
./setup.sh
```

自动安装 BabelDOC、waygate-qoder（qoc），并应用必要的 `stream=False` 补丁（见下）。

## 使用

```bash
# 1. 配置 API（推荐 qoc 方案）
cp .env.example .env       # 编辑 .env

# 2. Qoder 登录（浏览器选账号授权，令牌存 ~/.waygate/，自动续期）
qoc login

# 3. 起反代（后台）
qoc --port 8789 &

# 4. 翻译
./translate.sh /path/to/paper.pdf --qps 16
```

输出默认在输入 PDF 同目录：
- `paper.zh.dual.pdf` —— **左右对照**（原文 | 译文）
- `paper.zh.mono.pdf` —— 纯中文版

常用选项：`--out DIR`（输出目录）、`--model qmodel_38max`（换更强模型）、`--pages 1-5`（指定页）、`--no-mono`（只要对照版）、`--alternating`（交替页对照）。

## 三种翻译引擎

| 方案 | 配置 | 速度 | 说明 |
|------|------|------|------|
| **A. qoc 直连**（推荐） | `BASE_URL=http://127.0.0.1:8789/v1` `MODEL=qfmodel` | ⚡ ~0.7s/请求 | 用自己的 Qoder 订阅，直连网关 |
| B. qoder-proxy CLI | `BASE_URL=http://127.0.0.1:3000/v1` | 🐢 慢 | 每请求 spawn CLI 子进程 |
| C. 任意 OpenAI 兼容 | 如 DashScope / USTC 等 | 快 | 填对应 BASE_URL/KEY/MODEL |

qoc 模型 ID：`qfmodel`(Qwen3.8-Flash·快)、`qmodel_38max`(Qwen3.8-Max)、`auto`、`dmodel`(DeepSeek-V4-Pro)、`gmodel`(GLM-5.3) 等（`qoc models` 查看）。

## 已解决的环境坑

| 坑 | 处理 |
|----|------|
| `NO_PROXY` 含 `[::1]` 使 httpx 崩溃 | `translate_pdf.py` 启动即清理 |
| 布局模型 github/hf 被墙 | 自动从 hf-mirror.com 下载 |
| 字体默认源被墙 | 强制走 modelscope |
| qoc 默认返 SSE 致 BabelDOC 报错 | `apply_babeldoc_patch.py` 加 `stream=False` |
| qoder-proxy CLI 1.1.89 不兼容 | 用 1.1.80 + 剥离 QODER_AGENT_SDK_* 环境变量 |

> **注意**：重装 BabelDOC 后需重跑 `python apply_babeldoc_patch.py`（用 BabelDOC 的 venv python）。

## 零 key 备选模式

`self_translate.py`：BabelDOC 抽出待译单元 → 助手（LLM）逐段译成 `translations.json` → 回填渲染。完全不依赖外部 API，但需助手介入翻译。

```bash
BD_PY=~/.local/share/uv/tools/babeldoc/bin/python
$BD_PY self_translate.py extract paper.pdf --work ./work   # 抽单元
# 助手翻译 work/units.json → work/translations.json
$BD_PY self_translate.py render paper.pdf --work ./work --out ./out
```

## 文件

- `translate.sh` / `translate_pdf.py` —— 主入口（BabelDOC + OpenAI 兼容 API）
- `self_translate.py` —— 零 key 助手翻译模式
- `apply_babeldoc_patch.py` —— BabelDOC stream=False 补丁（幂等）
- `setup.sh` —— 一键安装依赖
- `.env.example` —— 配置模板

## 免责声明

仅供个人学习研究。qoc / qoder-proxy 为第三方开源反代，使用须遵守 Qoder 服务条款（个人账号、本机使用、不公网部署/共享/转售）。上游接口可能变更。翻译消耗你的 Qoder 订阅额度或对应 API 额度。

## License

MIT
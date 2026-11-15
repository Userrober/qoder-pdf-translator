#!/usr/bin/env python3
"""PDF 双语翻译流水线（BabelDOC 引擎，保留原版排版/图表/公式）。

下次用法（一条命令）:
    ./translate.sh /path/to/paper.pdf
或:
    <babeldoc-venv-python> translate_pdf.py /path/to/paper.pdf --out ./out

翻译引擎默认走 OpenAI 兼容 API（Qwen/DashScope 等），配置从同目录 .env 读取:
    OPENAI_API_KEY=sk-xxx
    OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
    OPENAI_MODEL=qwen-max

已内置处理的坑:
  1. NO_PROXY 含 [::1] 导致 httpx 崩溃 -> 启动即清理
  2. 布局模型/字体默认从 github/huggingface 下载被墙 -> 强制 modelscope/hf-mirror
  3. DashScope 内容审查头 -> send_dashscope_header=True
资源缓存于 ~/.cache/babeldoc（模型已预缓存；字体按需从 modelscope 下载）。
"""
import os
import sys

# ---- 坑1: 必须在导入 httpx/babeldoc 之前清理 NO_PROXY 的 IPv6 项 ----
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
os.environ["no_proxy"] = "localhost,127.0.0.1"

import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_env():
    """读取同目录 .env（无第三方依赖）。已存在的环境变量优先。"""
    envf = HERE / ".env"
    if envf.exists():
        for line in envf.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            os.environ.setdefault(k, v)


def force_cn_upstream():
    """坑2: 强制字体/cmap 资源走 modelscope（国内可达），避开被墙源。"""
    import babeldoc.assets.assets as A

    async def _font(client=None, exclude_upstream=None):
        return await A.get_font_metadata(client, "modelscope")

    async def _model(client=None):
        return await A.get_font_metadata(client, "modelscope")

    A.get_fastest_upstream_for_font = _font
    A.get_fastest_upstream = _model


def ensure_layout_model():
    """确保布局模型已缓存；缺失则从 hf-mirror 下载。"""
    from babeldoc.assets.assets import get_cache_file_path, verify_file
    from babeldoc.assets.embedding_assets_metadata import (
        DOCLAYOUT_YOLO_DOCSTRUCTBENCH_IMGSZ1024ONNX_SHA3_256 as SHA,
    )

    name = "doclayout_yolo_docstructbench_imgsz1024.onnx"
    path = get_cache_file_path(name, "models")
    if verify_file(path, SHA):
        return
    print(f"[setup] 布局模型缺失，从 hf-mirror 下载 -> {path}", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    url = (
        "https://hf-mirror.com/wybxc/DocLayout-YOLO-DocStructBench-onnx/"
        "resolve/main/doclayout_yolo_docstructbench_imgsz1024.onnx?download=true"
    )
    import urllib.request

    urllib.request.urlretrieve(url, path)
    if not verify_file(path, SHA):
        raise RuntimeError("布局模型下载后校验失败")


def build_translator(args):
    from babeldoc.translator.translator import OpenAITranslator

    key = os.environ.get("OPENAI_API_KEY")
    base = os.environ.get("OPENAI_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    model = args.model or os.environ.get("OPENAI_MODEL", "qwen-max")
    if not key:
        sys.exit(
            "[错误] 未配置 OPENAI_API_KEY。请在 pdf-translator/.env 填写 "
            "OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL（参考 .env.example）。"
        )
    is_dashscope = "dashscope" in base
    return OpenAITranslator(
        lang_in=args.lang_in,
        lang_out=args.lang_out,
        model=model,
        base_url=base,
        api_key=key,
        ignore_cache=args.ignore_cache,
        send_dashscope_header=is_dashscope,
    )


def main():
    ap = argparse.ArgumentParser(description="PDF 双语翻译（BabelDOC，保留排版）")
    ap.add_argument("pdf", help="输入 PDF 路径")
    ap.add_argument("--out", default=None, help="输出目录（默认与输入同目录）")
    ap.add_argument("--model", default=None, help="翻译模型（默认读 .env OPENAI_MODEL）")
    ap.add_argument("--lang-in", default="en")
    ap.add_argument("--lang-out", default="zh")
    ap.add_argument("--pages", default=None, help="页码范围，如 1-5,8")
    ap.add_argument("--qps", type=int, default=4)
    ap.add_argument("--no-mono", action="store_true", help="只输出双语对照版")
    ap.add_argument("--no-dual", action="store_true", help="只输出纯译文版")
    ap.add_argument("--alternating", action="store_true", help="双语用交替页而非并排")
    ap.add_argument("--ignore-cache", action="store_true")
    args = ap.parse_args()

    load_env()
    force_cn_upstream()
    ensure_layout_model()

    from babeldoc.format.pdf.translation_config import TranslationConfig, WatermarkOutputMode
    from babeldoc.format.pdf import high_level

    pdf = Path(args.pdf).expanduser().resolve()
    if not pdf.exists():
        sys.exit(f"[错误] 找不到 PDF: {pdf}")
    out = Path(args.out).expanduser().resolve() if args.out else pdf.parent
    out.mkdir(parents=True, exist_ok=True)

    translator = build_translator(args)
    cfg = TranslationConfig(
        translator=translator,
        input_file=str(pdf),
        lang_in=args.lang_in,
        lang_out=args.lang_out,
        doc_layout_model=None,
        output_dir=str(out),
        pages=args.pages,
        qps=args.qps,
        pool_max_workers=args.qps,
        use_rich_pbar=False,
        no_mono=args.no_mono,
        no_dual=args.no_dual,
        use_alternating_pages_dual=args.alternating,
        watermark_output_mode=WatermarkOutputMode.NoWatermark,
        auto_extract_glossary=True,
    )
    print(f"[run] 翻译 {pdf.name} -> {out}（模型 {translator.model}）", flush=True)
    result = high_level.translate(cfg)
    print(result)
    print("\n[完成] 输出文件:")
    for p in [result.dual_pdf_path, result.mono_pdf_path]:
        if p:
            print("  ", p)


if __name__ == "__main__":
    main()
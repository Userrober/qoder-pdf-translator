#!/usr/bin/env python3
"""无 API key 的 PDF 自翻译流水线（助手当翻译引擎）。

工作流（三步）:
  1. extract : 用收集器 translator 跑 BabelDOC，抽出待译原子单元 -> units.json
  2. 翻译    : 助手把 units.json 的英文单元译成中文，写入 translations.json
               （{英文单元: 中文译文}；保留 <b>/<style>/{vN} 标签与占位符；参考文献可不译）
  3. render  : 用 SelfTranslator 回填译文，BabelDOC 渲染左右对照 PDF

用法:
  <babeldoc-venv-python> self_translate.py extract <pdf> --work DIR
  <babeldoc-venv-python> self_translate.py render  <pdf> --work DIR --out DIR
"""
import os
import sys

os.environ["NO_PROXY"] = "localhost,127.0.0.1"
os.environ["no_proxy"] = "localhost,127.0.0.1"

import argparse
import json
from pathlib import Path

M1 = "Now translate the following text:"
M2 = "## Here is the input:"


def force_cn_upstream():
    import babeldoc.assets.assets as A

    async def _font(client=None, exclude_upstream=None):
        return await A.get_font_metadata(client, "modelscope")

    async def _model(client=None):
        return await A.get_font_metadata(client, "modelscope")

    A.get_fastest_upstream_for_font = _font
    A.get_fastest_upstream = _model


def ensure_layout_model():
    from babeldoc.assets.assets import get_cache_file_path, verify_file
    from babeldoc.assets.embedding_assets_metadata import (
        DOCLAYOUT_YOLO_DOCSTRUCTBENCH_IMGSZ1024ONNX_SHA3_256 as SHA,
    )
    name = "doclayout_yolo_docstructbench_imgsz1024.onnx"
    path = get_cache_file_path(name, "models")
    if verify_file(path, SHA):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    import urllib.request
    url = ("https://hf-mirror.com/wybxc/DocLayout-YOLO-DocStructBench-onnx/"
           "resolve/main/doclayout_yolo_docstructbench_imgsz1024.onnx?download=true")
    urllib.request.urlretrieve(url, path)


class Collector:
    """收集 BabelDOC 传来的提示词（mix-in 到 BaseTranslator）。"""
    def _collect(self, text):
        if isinstance(text, str):
            self.segs.append(text)
        return text


def make_translator_classes():
    from babeldoc.translator.translator import BaseTranslator

    class CollectorTranslator(BaseTranslator):
        name = "collector"
        def __init__(self):
            super().__init__("en", "zh", True)
            self.segs = []
        def do_translate(self, text, rate_limit_params=None):
            if isinstance(text, str): self.segs.append(text)
            return text
        def do_llm_translate(self, text, rate_limit_params=None):
            if isinstance(text, str): self.segs.append(text)
            return text

    class SelfTranslator(BaseTranslator):
        name = "selftrans"
        def __init__(self, mapping):
            super().__init__("en", "zh", True)
            self.mapping = mapping
            self.miss = []
        def _tr(self, unit):
            if unit in self.mapping:
                return self.mapping[unit]
            self.miss.append(unit)
            return unit
        def do_translate(self, text, rate_limit_params=None):
            if not isinstance(text, str): return text
            return self._tr(text)
        def do_llm_translate(self, text, rate_limit_params=None):
            if text is None: return None
            if M2 in text:  # Structure Rules: 批量 JSON
                try:
                    arr = json.loads(text.split(M2, 1)[1].strip())
                    out = [{"id": it["id"], "output": self._tr(it["input"])}
                           for it in arr if isinstance(it, dict) and "input" in it]
                    return json.dumps(out, ensure_ascii=False)
                except Exception:
                    return text
            if M1 in text:  # Rules: 单段
                return self._tr(text.split(M1, 1)[1].strip())
            return self._tr(text)

    return CollectorTranslator, SelfTranslator


def extract_units(segs):
    units = []
    for p in segs:
        if not isinstance(p, str):
            continue
        if M2 in p:
            try:
                for it in json.loads(p.split(M2, 1)[1].strip()):
                    if isinstance(it, dict) and isinstance(it.get("input"), str):
                        units.append(it["input"])
            except Exception:
                pass
        elif M1 in p:
            units.append(p.split(M1, 1)[1].strip())
    return list(dict.fromkeys(u for u in units if u.strip()))


def make_config(translator, pdf, out, no_mono=True):
    from babeldoc.format.pdf.translation_config import TranslationConfig, WatermarkOutputMode
    return TranslationConfig(
        translator=translator, input_file=str(pdf), lang_in="en", lang_out="zh",
        doc_layout_model=None, output_dir=str(out), qps=8, pool_max_workers=8,
        use_rich_pbar=False, no_mono=no_mono, auto_extract_glossary=False,
        watermark_output_mode=WatermarkOutputMode.NoWatermark,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["extract", "render"])
    ap.add_argument("pdf")
    ap.add_argument("--work", default="./selfwork")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    force_cn_upstream()
    ensure_layout_model()
    from babeldoc.format.pdf import high_level

    pdf = Path(args.pdf).expanduser().resolve()
    work = Path(args.work).expanduser().resolve()
    work.mkdir(parents=True, exist_ok=True)
    CollectorTranslator, SelfTranslator = make_translator_classes()

    if args.mode == "extract":
        t = CollectorTranslator()
        high_level.translate(make_config(t, pdf, work))
        segs = list(dict.fromkeys(s for s in t.segs if isinstance(s, str)))
        (work / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
        units = extract_units(segs)
        (work / "units.json").write_text(json.dumps(units, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[extract] prompts={len(segs)} units={len(units)} chars={sum(len(u) for u in units)} -> {work/'units.json'}")
    else:
        mapping = json.loads((work / "translations.json").read_text(encoding="utf-8"))
        t = SelfTranslator(mapping)
        out = Path(args.out).expanduser().resolve() if args.out else pdf.parent
        out.mkdir(parents=True, exist_ok=True)
        res = high_level.translate(make_config(t, pdf, out, no_mono=False))
        print(res)
        print(f"[render] mapping={len(mapping)} missing={len(t.miss)}")
        if t.miss:
            (work / "missing.json").write_text(json.dumps(t.miss, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""给 BabelDOC 的 OpenAI translator 打 stream=False 补丁（幂等）。

背景：waygate-qoder(qoc) 等反代在请求未显式带 stream:false 时默认返回 SSE 流，
BabelDOC 的 OpenAI SDK 会把 SSE 当成字符串，报 'str' object has no attribute 'usage'。
本脚本在两处 client.chat.completions.create() 调用中显式加入 stream=False。

用法：在装有 BabelDOC 的 Python 环境里运行
    python apply_babeldoc_patch.py
重装 BabelDOC 后需重新运行。
"""
import importlib.util
import pathlib
import re
import sys


def main():
    spec = importlib.util.find_spec("babeldoc")
    if spec is None or not spec.submodule_search_locations:
        sys.exit("未找到 babeldoc，请先安装：uv tool install --python 3.12 BabelDOC")
    f = pathlib.Path(spec.submodule_search_locations[0]) / "translator" / "translator.py"
    src = f.read_text(encoding="utf-8")
    if "stream=False" in src:
        print(f"已是补丁版本，无需修改：{f}")
        return
    pattern = re.compile(r"(extra_body=self\.extra_body,\n)(\s*)\)")
    new, n = pattern.subn(r"\1\2    stream=False,\n\2)", src)
    if n == 0:
        sys.exit("未匹配到 create() 调用，BabelDOC 版本可能已变化，请手动检查 translator.py")
    f.write_text(new, encoding="utf-8")
    print(f"已为 {n} 处 create() 调用加入 stream=False：{f}")


if __name__ == "__main__":
    main()
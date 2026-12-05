#!/usr/bin/env python3
"""用 netfetch.fetch 覆盖 mirror.py 的 fetch 再运行。

这样换抓取通道只需要改 netfetch.py，不必整份重写 mirror.py 的解析逻辑。
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from netfetch import fetch  # noqa: E402

spec = importlib.util.spec_from_file_location("mirror_impl", HERE / "mirror.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

mod.fetch = fetch  # 覆盖
mod.main()

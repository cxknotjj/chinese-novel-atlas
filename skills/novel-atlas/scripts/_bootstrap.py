"""_bootstrap.py — 让入口脚本兼容 novel_atlas 的两种分发形态。

仓库里 novel_atlas 是普通包目录；平台上传的 skill 包受「两级目录」限制，
包会被压成同目录下的 novel_atlas.zip。zipimport 需要显式把 zip 加进
sys.path，所以入口脚本在 import novel_atlas 之前先 import 本模块。

仓库场景没有 zip，本模块是空操作。
"""

import sys
from pathlib import Path

_zip = Path(__file__).resolve().with_name("novel_atlas.zip")
if _zip.exists() and str(_zip) not in sys.path:
    sys.path.insert(0, str(_zip))

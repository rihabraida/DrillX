"""Generate an offline synthetic sampling demo with no acquisition files."""

import re
import sys
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "static"


def build():
    def read(name):
        return (STATIC / name).read_text(encoding="utf-8-sig")

    names = ["screening-core", "sampling-core", "log-viewer", "sampling"]
    code = "\n".join(read(name + ".mjs") for name in names)
    code = re.sub(r"^(import .*|export \{.*);$", "", code, flags=re.MULTILINE)
    code = re.sub(r"^export ", "", code, flags=re.MULTILINE)
    code = code.replace("new URLSearchParams(location.search)", "new URLSearchParams('demo=1')")
    assert "new URLSearchParams('demo=1')" in code
    page = read("sampling.html")
    page = page.replace('href="/"', 'href="#"')
    page = page.replace("← Diagraphie", "Démo • Offline")
    page = page.replace('<link rel="stylesheet" href="/sampling.css" />',
                        "<style>" + read("sampling.css") + "</style>")
    return page.replace('<script type="module" src="/sampling.mjs"></script>',
                        '<script type="module">' + code + '</script>')


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(build(), encoding="utf-8")

"""Bundle the course slides and their local media into a single offline HTML file."""
from base64 import b64encode
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
NAME = "Adventure_Assistant.html"


def build():
    html = (HERE / NAME).read_bytes()
    refs = set(re.findall(rb'"(media/[A-Za-z0-9_.-]+\.(?:png|mp4))"', html))
    if not refs:
        raise ValueError("No presentation media found")
    for ref in sorted(refs):
        data = (HERE / ref.decode("ascii")).read_bytes()
        mime = b"image/png" if ref.endswith(b".png") else b"video/mp4"
        html = html.replace(b'"' + ref + b'"', b'"data:' + mime + b';base64,' + b64encode(data) + b'"')
    return html


if __name__ == "__main__":
    output = HERE.parents[1] / "artifacts" / "demo" / "standalone" / NAME
    content = build()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content)
    print(output)

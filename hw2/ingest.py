"""Reproducible PDF/HTML ingestion and tokenizer-measured chunk comparison."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import statistics
import unicodedata
from urllib.request import urlopen

from bs4 import BeautifulSoup
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/hw2"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
TARGET = 300
OVERLAP = 40


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def normalize(text):
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    # A discretionary soft hyphen explicitly permits joining a broken word.
    text = re.sub(r"\u00ad\s*\n\s*", "", text).replace("\u00ad", "")
    return re.sub(r"\s+", " ", text).strip()


def html_blocks(path):
    soup = BeautifulSoup(path.read_bytes().decode("utf-8-sig"), "html.parser")
    for tag in soup.select("script, style, nav, footer, aside, [role=navigation]"):
        tag.decompose()
    body = soup.find("article") or soup.find("main") or soup.body or soup
    blocks = []
    flags = set()
    section, anchor, fallback = "Document", None, True
    for tag in body.find_all(re.compile(r"^(h[1-6]|p|li|tr|caption)$")):
        if tag.name == "p" and tag.find_parent(["li", "td", "th"]):
            continue
        if tag.name == "li" and tag.find_parent("li"):
            flags.add("nested_list_flattened")
            continue
        kind = "paragraph"
        text = tag.get_text(" ", strip=True)
        if re.fullmatch(r"h[1-6]", tag.name):
            section = normalize(text)
            anchor = tag.get("id")
            fallback = False
            kind = "heading"
        elif tag.name == "li":
            kind = "list_item"
        elif tag.name == "tr":
            kind = "table_row"
            cells = tag.find_all(["td", "th"], recursive=False)
            table = tag.find_parent("table")
            headers = table.select("thead th") if table else []
            if tag.find_parent("thead"):
                text = " | ".join(cell.get_text(" ", strip=True) for cell in cells)
            elif headers and len(headers) == len(cells):
                text = " | ".join(f"{h.get_text(' ', strip=True)} = {c.get_text(' ', strip=True)}"
                                  for h, c in zip(headers, cells))
            else:
                flags.add("ambiguous_table_headers")
                text = " | ".join(cell.get_text(" ", strip=True) for cell in cells)
            if any(cell.has_attr("rowspan") or cell.has_attr("colspan") for cell in cells):
                flags.add("ambiguous_table_spans")
        text = normalize(text)
        if text:
            blocks.append(dict(text=text, kind=kind, section=section, anchor=anchor,
                               fallback_section=fallback, page=None))
    return blocks, sorted(flags), []


def pdf_blocks(path):
    import pymupdf

    blocks, removed = [], []
    flags = {"pdf_reading_order_requires_review", "pdf_table_associations_unverified"}
    with pymupdf.open(path) as document:
        pages = []
        for page in document:
            entries = []
            for block in page.get_text("dict", sort=False)["blocks"]:
                if block["type"] != 0:
                    continue
                for line in block["lines"]:
                    spans = line["spans"]
                    text = "".join(span["text"] for span in spans)
                    if normalize(text):
                        entries.append(dict(text=text, bbox=list(line["bbox"]),
                                            size=max(span["size"] for span in spans)))
            pages.append((page.rect.height, entries))
        edges = Counter()
        for height, entries in pages:
            edges.update({normalize(e["text"]) for e in entries
                          if e["bbox"][1] < 45 or e["bbox"][3] > height - 45})
        repeated = {text for text, count in edges.items() if count >= 2 and count >= len(pages) * .6}
        for number, (height, entries) in enumerate(pages, 1):
            section, fallback = f"PDF page {number}", True
            blocks.append(dict(text=f"[PDF_PAGE={number}]", kind="page_marker", section=section,
                               anchor=None, fallback_section=True, page=number))
            if sum(len(normalize(e["text"])) for e in entries) < 40:
                flags.add("sparse_or_unreadable_page")
            # Native PDF content order retains contiguous column blocks. Coordinates
            # stay attached for review where content order or maps are ambiguous.
            sizes = Counter()
            for e in entries:
                sizes[round(e["size"], 1)] += len(e["text"])
            body_size = sizes.most_common(1)[0][0] if sizes else 0
            paragraph = []
            def flush():
                if paragraph:
                    blocks.append(dict(text=normalize("\n".join(e["text"] for e in paragraph)),
                                       kind="list_item" if re.match(r"^[-•*]\s", paragraph[0]["text"].strip()) else "paragraph",
                                       section=section, anchor=None,
                                       fallback_section=fallback, page=number,
                                       bboxes=[e["bbox"] for e in paragraph]))
                    paragraph.clear()
            previous = None
            for e in entries:
                clean = normalize(e["text"])
                if "\ufffd" in clean or "\x00" in clean:
                    flags.add("unreadable_characters")
                edge = e["bbox"][1] < 45 or e["bbox"][3] > height - 45
                if edge and clean in repeated:
                    flush()
                    removed.append(dict(page=number, text=clean, reason="repeated_page_edge"))
                    continue
                heading = len(clean) < 85 and (e["size"] > body_size * 1.15 or clean.isupper())
                if previous and (abs(previous["bbox"][0] - e["bbox"][0]) > 25
                                 or e["bbox"][1] < previous["bbox"][1]
                                 or e["bbox"][1] - previous["bbox"][3] > body_size):
                    flush()
                    if abs(previous["bbox"][0] - e["bbox"][0]) > 25:
                        flags.add("ambiguous_column_or_table_order")
                if heading:
                    flush()
                    section, fallback = clean, False
                    blocks.append(dict(text=clean, kind="heading", section=section, anchor=None,
                                       fallback_section=False, page=number, bboxes=[e["bbox"]],
                                       heading_detection="font_size_or_uppercase_heuristic"))
                elif re.match(r"^[-\u2022*]\s", clean):
                    flush()
                    paragraph.append(e)
                else:
                    paragraph.append(e)
                previous = e
            flush()
    return blocks, sorted(flags), removed


def assemble(blocks):
    text = ""
    for block in blocks:
        if text:
            text += "\n\n"
        block["start"] = len(text)
        text += block.pop("text")
        block["end"] = len(text)
    return text, blocks


class Chunker:
    def __init__(self):
        lock = json.loads((DATA / "tokenizer/lock.json").read_bytes())
        for name, digest in lock["sha256"].items():
            if sha((DATA / "tokenizer" / name).read_bytes()) != digest:
                raise ValueError("Tokenizer checksum mismatch")
        self.tokenizer = Tokenizer.from_file(str(DATA / "tokenizer/tokenizer.json"))
        self.tokenizer.no_truncation()
        self.limit = json.loads((DATA / "tokenizer/sentence_bert_config.json").read_bytes())["max_seq_length"]

    def count(self, text):
        return len(self.tokenizer.encode("passage: " + text).ids)

    def windows(self, text, start, end):
        spans = []
        while start < end:
            encoding = self.tokenizer.encode(text[start:end], add_special_tokens=False)
            if self.count(text[start:end]) <= TARGET:
                spans.append((start, end))
                break
            stop = min(end, start + encoding.offsets[min(TARGET - 12, len(encoding.offsets)) - 1][1])
            while stop > start and self.count(text[start:stop]) > TARGET:
                stop -= 1
            if stop <= start:
                raise ValueError("Tokenizer failed to advance")
            spans.append((start, stop))
            offsets = self.tokenizer.encode(text[start:stop], add_special_tokens=False).offsets
            next_start = start + offsets[max(0, len(offsets) - OVERLAP)][0]
            start = max(start + 1, next_start)
        return spans

    def sections(self, text, blocks):
        spans = []
        start = end = None
        key = None
        marker_only = False
        for block in blocks:
            current = (block["page"], block["section"], block["anchor"])
            if start is not None and not marker_only and (
                    current != key or self.count(text[start:block["end"]]) > TARGET):
                spans.extend(self.windows(text, start, end))
                start = None
            if start is None:
                start = block["start"]
            marker_only = block["kind"] == "page_marker"
            end, key = block["end"], current
        if start is not None:
            spans.extend(self.windows(text, start, end))
        return spans


def measure(text, blocks, spans, chunker):
    lengths = [chunker.count(text[a:b]) for a, b in spans]
    boundaries = {v for pair in spans for v in pair}
    cuts = Counter(b["kind"] for b in blocks if any(b["start"] < edge < b["end"] for edge in boundaries))
    contained = sum(any(a <= b["start"] and end >= b["end"] for a, end in spans) for b in blocks)
    return dict(chunk_count=len(spans), tokens_min=min(lengths, default=0),
                tokens_max=max(lengths, default=0), tokens_mean=statistics.mean(lengths) if lengths else 0,
                blocks_cut_by_kind=dict(cuts), complete_blocks_citable=contained, blocks=len(blocks),
                citation_round_trip=all(text[a:b] for a, b in spans),
                embedding_limit=chunker.limit, exceeds_limit=sum(n > chunker.limit for n in lengths))


def build():
    chunker = Chunker()
    sources = [json.loads(s) for s in (DATA / "sources.jsonl").read_bytes().splitlines()]
    manifests, chunks, comparisons, excluded = [], [], [], []
    seen = {}
    for row in sources:
        if row["source_type"] not in ("pdf", "html") or (
                row["source_type"] == "pdf" and row["publication_status"] != "approved"):
            excluded.append(dict(document_id=row["document_id"], reason=row["publication_status"]
                                 if row["publication_status"] != "approved" else "format_outside_pdf_html_step"))
            continue
        path = (ROOT / row["locator"]).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Source escapes repository")
        if sha(path.read_bytes()) != row["raw_sha256"]:
            raise ValueError(f"Raw hash mismatch for {row['document_id']}")
        blocks, flags, removed = (pdf_blocks(path) if row["source_type"] == "pdf" else html_blocks(path))
        text, blocks = assemble(blocks)
        normalized_hash = sha(text.encode())
        base = {k: row.get(k) for k in ("document_id", "source_type", "locator", "source_url", "title",
                                      "date", "version", "adventure_group", "publication_status")}
        base.update(raw_sha256=row["raw_sha256"], normalized_sha256=normalized_hash,
                    public_index_eligible=row["publication_status"] == "approved")
        for field in ("revision_status", "supersedes", "superseded_by", "human_review"):
            if "revision_status" in row and field in row:
                base[field] = row[field]
        canonical = seen.get(normalized_hash)
        manifest = dict(base, blocks=blocks, normalized_text=text, flags=flags, removed=removed,
                        alias_of=canonical, ocr_applied=False,
                        ocr_evidence="No matching vetted HW1 OCR for selected public PDFs.")
        manifests.append(manifest)
        if canonical is not None:
            continue
        seen[normalized_hash] = row["document_id"]
        fixed = chunker.windows(text, 0, len(text))
        sections = chunker.sections(text, blocks)
        comparisons.append(dict(document_id=row["document_id"], source_type=row["source_type"],
                                fixed=measure(text, blocks, fixed, chunker),
                                section=measure(text, blocks, sections, chunker)))
        for start, end in sections:
            covered = [b for b in blocks if b["end"] > start and b["start"] < end]
            identity = [row["document_id"], normalized_hash, "section-v1", start, end]
            chunks.append(dict(base, chunk_id="chunk_" + sha(json.dumps(identity).encode())[:24],
                               policy="section-v1", start=start, end=end, text=text[start:end],
                               token_count=chunker.count(text[start:end]),
                               pages=sorted({b["page"] for b in covered if b["page"] is not None}),
                               sections=[dict(section=b["section"], anchor=b["anchor"],
                                              fallback_section=b["fallback_section"])
                                         for b in covered if b["kind"] != "page_marker"],
                               flags=flags))
    report = dict(tokenizer="intfloat/multilingual-e5-small", revision=REVISION, target_tokens=TARGET,
                  overlap_tokens=OVERLAP, selected_policy="section-v1", comparisons=comparisons,
                  excluded=excluded, normalized_aliases=sum(m["alias_of"] is not None for m in manifests))
    return manifests, chunks, report


def serialize(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Verify saved artifacts and repeated-build stability")
    parser.add_argument("--fetch-tokenizer", action="store_true", help="Fetch missing pinned tokenizer files")
    parser.add_argument("--comparison-report", type=Path,
                        default=ROOT / "results/hw2/corpus_v2_20261129/chunking_comparison.json")
    args = parser.parse_args()
    if args.fetch_tokenizer:
        lock = json.loads((DATA / "tokenizer/lock.json").read_bytes())
        for name, digest in lock["sha256"].items():
            path = DATA / "tokenizer" / name
            if path.exists():
                continue
            url = f"https://huggingface.co/{lock['model']}/resolve/{lock['revision']}/{name}"
            with urlopen(url, timeout=120) as response:
                raw = response.read()
            if sha(raw) != digest:
                raise ValueError("Downloaded tokenizer hash mismatch")
            path.write_bytes(raw)
    manifest, chunks, report = build()
    outputs = {
        DATA / "manifest.jsonl": b"".join(serialize(r) + b"\n" for r in manifest),
        DATA / "chunks.jsonl": b"".join(serialize(r) + b"\n" for r in chunks),
        args.comparison_report: serialize(report) + b"\n",
    }
    documents = {(r["document_id"], r.get("version"), r["raw_sha256"]): r for r in manifest}
    limit = Chunker().limit
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)
    for c in chunks:
        assert documents[(c["document_id"], c.get("version"), c["raw_sha256"])]["normalized_text"][c["start"]:c["end"]] == c["text"]
        assert c["token_count"] <= limit
    if args.verify:
        for path, raw in outputs.items():
            assert path.read_bytes() == raw, f"Build differs: {path}"
        assert serialize((manifest, chunks, report)) == serialize(build()), "Unstable repeated build"
    else:
        for path, raw in outputs.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    print(json.dumps(dict(documents=len(manifest), chunks=len(chunks), verified=args.verify,
                          citation_round_trips=len(chunks))))


if __name__ == "__main__":
    main()

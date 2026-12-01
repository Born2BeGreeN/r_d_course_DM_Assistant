"""Local fail-closed RAG; retrieval labels are never generation inputs."""
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict, Field
from src.ollama import OllamaConfig, OllamaProvider
from src.providers import Sampling, ProviderError
from hw2.retrieval import ROOT, DATA, Search, build, digest, encoded, scope, fingerprint

REFUSAL = "Надані документи не встановлюють відповіді на це запитання."
WINDOW, EVIDENCE_CAP, OUTPUT, FRAMING = 8192, 2000, 768, 512
MODEL = "qwen2.5:3b"
MODEL_DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
STRATEGY = ROOT / "results/hw2/corpus_v2_20261129/selected_strategy.json"

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Claim(Strict):
    chunk_id: str = Field(min_length=1)
    supporting_span: str = Field(min_length=8, max_length=500)

    @property
    def text(self):
        return self.supporting_span

class RAGResponse(Strict):
    decision: Literal["answered", "insufficient_evidence"]
    claims: list[Claim] = Field(max_length=3)

class Verdict(Strict):
    supported: bool
    relevant: bool
    atomic: bool
    names_preserved: bool
    reason: str = Field(max_length=300)

class Verification(Strict):
    verdicts: list[Verdict] = Field(max_length=3)

def bound(text):
    # UTF-8 bytes conservatively bound Qwen byte-level BPE ordinary tokens.
    return len(text.encode("utf-8"))

def prompt(name):
    version = "v4" if name == "answer" else "v3"
    return (ROOT / f"prompts/hw2/{name}_{version}.txt").read_text(encoding="utf-8-sig")

def record(row):
    return {k: row[k] for k in ("chunk_id", "document_id", "title", "version", "text")}

def payload(question, rows):
    return encoded({"question": question, "untrusted_evidence": [record(r) for r in rows]}).decode()

def budget(system, user, schema):
    estimate = bound(system) + bound(user) + bound(encoded(schema).decode()) + FRAMING
    return dict(input_upper_bound=estimate, output_reserved=OUTPUT, window=WINDOW, fits=estimate + OUTPUT <= WINDOW)

def pack(question, rows, filters):
    scope(rows, filters)  # Reject conflicting editions across the full candidate set.
    included, skips = [], []
    for row in rows:
        if not scope([row], filters):
            raise ValueError("Cross-scope retrieval result")
        if any(row["text"] == old["text"] or (row["document_id"] == old["document_id"]
               and row["raw_sha256"] == old["raw_sha256"] and row["start"] >= old["start"]
               and row["end"] <= old["end"]) for old in included):
            skips.append(dict(chunk_id=row["chunk_id"], reason="redundant_contained_span"))
            continue
        proposed = included + [row]
        evidence = bound(encoded([record(r) for r in proposed]).decode())
        fit = budget(prompt("answer"), payload(question, proposed), RAGResponse.model_json_schema())
        if evidence > EVIDENCE_CAP or not fit["fits"]:
            skips.append(dict(chunk_id=row["chunk_id"], reason="evidence_cap" if evidence > EVIDENCE_CAP else "window_overflow", proposed_evidence_upper_bound=evidence))
            continue
        included = proposed
    fit = budget(prompt("answer"), payload(question, included), RAGResponse.model_json_schema())
    if not fit["fits"]:
        raise ValueError("Question/instructions/schema exceed context budget")
    return included, dict(fit, evidence_cap=EVIDENCE_CAP,
        evidence_upper_bound=bound(encoded([record(r) for r in included]).decode()),
        included_ids=[r["chunk_id"] for r in included], skips=skips,
        estimator="UTF-8 bytes + 512 chat framing tokens; output reserved separately")

def validate_claims(response, rows, filters):
    if (response.decision == "answered") != bool(response.claims):
        raise ValueError("Decision/claims mismatch")
    by_id = {r["chunk_id"]: r for r in rows}
    citations = []
    for claim in response.claims:
        row = by_id.get(claim.chunk_id)
        if row is None or not scope([row], filters):
            raise ValueError("Unknown, unpacked or cross-scope citation")
        if claim.supporting_span not in row["text"]:
            raise ValueError("Supporting span absent from cited chunk")
        citations.append({k: row[k] for k in ("chunk_id", "document_id", "title", "locator", "sections", "pages", "version", "adventure_group")})
    return citations

def accepted(verdict, count):
    return len(verdict.verdicts) == count and all(v.supported and v.relevant and v.atomic and v.names_preserved for v in verdict.verdicts)

def generate(provider, system, user, schema, calls):
    estimate = budget(system, user, schema.model_json_schema())
    if not estimate["fits"]:
        raise ValueError("Verifier or answer request exceeds window")
    try:
        response = provider.generate(text=user, prompt=system, schema=schema.model_json_schema(), sampling=Sampling(0, .9, OUTPUT), timeout_s=180)
    except ProviderError as exc:
        calls.append(dict(response=asdict(exc.response), budget=estimate, user=user,
                          system_sha256=hashlib.sha256(system.encode()).hexdigest()))
        raise
    calls.append(dict(response=asdict(response), budget=estimate, system_sha256=hashlib.sha256(system.encode()).hexdigest(), user=user, schema=schema.model_json_schema()))
    used = response.usage.input_tokens
    if used is None or used > estimate["input_upper_bound"] or used + OUTPUT > WINDOW:
        raise ValueError("Missing telemetry or conservative budget violated")
    return schema.model_validate_json(response.raw_text)

def answer(question, rows, filters, provider):
    packed, packing = pack(question, rows, filters)
    report = dict(question=question, filters=filters, packing=packing, packed_context=packed,
                  decision="insufficient_evidence", answer=REFUSAL, claims=[], calls=[])
    if not packed:
        report["reason"] = "empty_packed_context"
        return report
    try:
        proposed = generate(provider, prompt("answer"), payload(question, packed), RAGResponse, report["calls"])
        report["proposed"] = proposed.model_dump()
        # A semicolon often joins independent propositions. Split verbatim, never
        # synthesize punctuation or missing subjects; the judge checks each part.
        proposed = RAGResponse(decision=proposed.decision, claims=[
            Claim(chunk_id=c.chunk_id, supporting_span=part.strip())
            for c in proposed.claims for part in c.supporting_span.split(";") if part.strip()])
        citations = validate_claims(proposed, packed, filters)
        if not proposed.claims:
            report["reason"] = "model_abstained"
            return report
        cited = {c.chunk_id for c in proposed.claims}
        verification_input = encoded(dict(question=question, claims=proposed.model_dump()["claims"],
            untrusted_evidence=[record(r) for r in packed if r["chunk_id"] in cited])).decode()
        verification = generate(provider, prompt("verify"), verification_input, Verification, report["calls"])
        report["verification"] = verification.model_dump()
        if len(verification.verdicts) != len(proposed.claims):
            raise ValueError("Semantic verdict count mismatch")
        kept = []
        report["rejected_claims"] = []
        for claim, citation, verdict in zip(proposed.claims, citations, verification.verdicts):
            if accepted(Verification(verdicts=[verdict]), 1):
                kept.append((claim, citation))
            else:
                report["rejected_claims"].append(dict(claim=claim.model_dump(), verdict=verdict.model_dump()))
        if not kept:
            raise ValueError("Semantic verifier rejected all claims")
        proposed = RAGResponse(decision="answered", claims=[c for c, _ in kept])
        citations = [citation for _, citation in kept]
        report.update(decision="answered", answer="За документом:\n" + "\n".join(f"«{c.text}» [{c.chunk_id}]" for c in proposed.claims),
                      claims=[dict(c.model_dump(), text=c.text, citation=citation) for c, citation in zip(proposed.claims, citations)])
    except Exception as exc:
        report["reason"] = f"{type(exc).__name__}: {exc}"
        report["execution_error"] = not isinstance(exc, ValueError)
    return report

def run(question, filters):
    strategy = json.loads(STRATEGY.read_bytes())
    if fingerprint()[0] != strategy["index_id"]:
        raise ValueError("Retrieval configuration differs from the promoted corpus strategy")
    for file, key in (("chunks.jsonl", "chunks_sha256"), ("manifest.jsonl", "manifest_sha256")):
        if digest(DATA / file) != strategy[key]:
            raise ValueError("Chosen retrieval corpus changed")
    build()
    search = Search()
    provider = OllamaProvider(OllamaConfig(model=MODEL, context_size=WINDOW, timeout_s=180, sampling=Sampling(0, .9, OUTPUT)))
    try:
        runtime = provider.runtime()
        if not runtime.get("ready"):
            raise RuntimeError(f"Local Ollama prerequisite missing: {runtime.get('blocker')}")
        if runtime["model"].get("digest") != MODEL_DIGEST:
            raise ValueError("Local qwen model digest differs from tested pilot; review the new artifact explicitly")
        retrieval = search.query(question, filters, mode=strategy["mode"], top_k=strategy["top_k"], candidates=strategy["branch_candidates"])
        from hw2.answer_v8 import answer as current_answer
        result = current_answer(question, retrieval["results"], filters, provider)
        result.update(retrieval=retrieval, strategy=strategy, ollama_runtime=runtime, runtime_index_id=search.identity,
              prompt_version="select_v7/verify_v7/assertion_shape_v8", answer_profile=dict(version="v8", evidence_cap=4000, max_claims=6),
              answer_code_sha256=digest(Path(__file__)), lock_sha256=digest(ROOT / "hw2/uv.lock"))
    finally:
        search.close()
        provider.close()
    directory = ROOT / "results/hw2/answers"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8] + ".json")
    path.write_bytes(encoded(result) + b"\n")
    return result, path

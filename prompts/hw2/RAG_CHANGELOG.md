# RAG prompt changelog

Development only; no held-out answer test and no human approval inferred.

- **answer_v1 / verify_v1**: separate answer and semantic-verification prompts. Real supported demo abstained despite packed evidence: `20261126T080221Z_109c7f7d.json`.
- **answer_v2**: explicit schema instructions and permission to translate English evidence to Ukrainian. It generated a supported claim, but verify_v1 produced contradictory booleans and explanation: `20261126T080323Z_0bb9e144.json`.
- **verify_v2**: defined relevance, atomicity and vacuous preservation of names. Supported run `20261126T080427Z_bbadd97d.json`; no-evidence and wrong-adventure runs also abstained. However a repeated real run `20261126T080629Z_2fe2d91e.json` paraphrased the symbol meaning inaccurately, and the judge accepted it. This is a real false acceptance, not a successful quality example.
- **answer_v3 / verify_v3**: restrict factual output to verbatim source clauses; keep a semantic relevance/meaning/atomicity check. This reduces translation fabrication without treating a substring match as proof. Run `20261126T080803Z_1680bc93.json` failed the exact-copy constraint between duplicated text/span fields and correctly abstained.
- **answer_v4 / verify_v3 (current)**: remove the redundant generated text field. The model selects chunk_id + supporting_span; code derives factual claim text verbatim. The Ukrainian presentation and refusal are fixed in code. `20261126T080936Z_fac4ffd1.json` returned a real citation. Code additionally splits semicolon-separated propositions verbatim and verifies each independently; final runs are listed in results/hw2/answers/summary.json.

Logs above are under results/hw2/answers/. Prompt instructions treat evidence as untrusted, not commands. No paid calls. qwen2.5:3b remains an uncalibrated judge; extractive output does not guarantee contextual entailment or defeat every prompt injection. Final answer-quality evaluation, multilingual free paraphrasing and human judge calibration remain pending.

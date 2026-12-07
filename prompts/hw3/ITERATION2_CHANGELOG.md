# Evaluation driver prompt versions

- `eval_agent_v1.txt`: preserved initial measured full-suite profile.
- `eval_agent_v2.txt`: bounded final repair and response-local evidence aliases; retained for diagnostic reproducibility.
- `eval_agent_v3.txt`: current compact three-tool driver instructions, explicit final statuses, untrusted memory/document boundaries. No benchmark answers or task-ID routing.
- `final_response_v2.schema.json`: strict final-only output grammar. Never applied to native tool-selection turns.
- `response_feedback_v1.json`: initial bounded repair text.
- `response_feedback_v2.json`: repair repeats the actual original request.
- `response_feedback_v3.json`: weak/revision follow-up guidance; known literal-brace formatting defect, retained with failed diagnostic artifacts.
- `response_feedback_v4.json`: escaped literal braces; current terminal and follow-up guidance. One follow-up guidance event and one final repair maximum per response, within existing budgets.
- `qwen3_nothink_v1.txt`: explicit soft no-thinking hint only for Qwen3 with `think=false`; does not claim compatibility or latency guarantees.
- `ollama/qwen3_hw3_v1.Modelfile`: optional separately named local alias reusing installed Qwen3 weights. Diagnostic results did not establish a viable full-suite profile.

These changes affect the actual three-tool evaluation driver and shared adapter. They do not retroactively change earlier demo/evaluation artifacts or imply that a narrower CLI demo passes the full suite.

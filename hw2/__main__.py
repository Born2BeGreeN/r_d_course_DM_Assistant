"""Root CLI for local HW2 RAG."""
import argparse
import sys

def main():
    parser = argparse.ArgumentParser(description="HW2 local cited answers")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Build/load index and answer a scoped local demonstration")
    query = commands.add_parser("question", help="Ask frozen evidence with optional exact scope")
    query.add_argument("text")
    for field in ("document-id", "adventure-group", "source-type", "version"):
        query.add_argument("--" + field)
    args = parser.parse_args()
    from hw2.answer_runtime import RuntimeQuestion, invoke
    if args.command == "demo":
        question = "Що означає квадратна позначка в журналі Nell Vey?"
        filters = {"document_id": "dm_redwater_nell_vey", "version": "1.0"}
    else:
        question = args.text
        filters = {f: getattr(args, f) for f in ("document_id", "adventure_group", "source_type", "version") if getattr(args, f)}
    try:
        result, path = invoke(RuntimeQuestion.from_dict(dict(question=question, scope=filters)))
        print(result["answer"])
        for claim in result["claims"]:
            c = claim["citation"]
            print(f"  {c['title']} | {c['sections']} | pages={c['pages']} | {c['locator']}")
        print(f"Decision: {result['decision']}\nEvidence log: {path}")
        if result.get("execution_error") or (args.command == "demo" and result["decision"] != "answered"):
            print(result.get("reason", "Demo did not produce a validated answer"), file=sys.stderr)
            return 1
        return 0
    except Exception as exc:
        print(f"HW2 failed: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())

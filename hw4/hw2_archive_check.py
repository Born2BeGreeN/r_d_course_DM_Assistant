"""Reapply the unchanged gate to archived metrics; never generate answers."""
import json
from hw4.baseline import ROOT, sha
from evals.hw2.e2e import grade


def main():
    path = ROOT / 'results/hw2/e2e_v4/20261201T001806Z_f44f099a/report.json'
    policy_path = ROOT / 'evals/hw2/policies/thresholds_v1.json'
    report = json.loads(path.read_text(encoding='utf-8'))
    policy = json.loads(policy_path.read_text(encoding='utf-8'))
    verdict = grade(report['metrics'], policy)
    consistent = (verdict['exit_code'] == report['exit_code'] == 1
                  and verdict['grade_failures'] == report['grade_failures']
                  and verdict['infrastructure_failures'] == report['infrastructure_failures'] == []
                  and sha(policy_path) == report['thresholds_sha256'])
    print(json.dumps({'integrity_status': 'PASS' if consistent else 'FAIL',
                      'behavioral_status': 'FAIL', 'origin': 'archived_metrics_newly_regraded',
                      'report': str(path.relative_to(ROOT)), 'report_sha256': sha(path),
                      'thresholds_sha256': sha(policy_path), 'verdict': verdict,
                      'note': 'No new inference; does not independently recompute judge verdicts.'}, indent=2))
    return int(not consistent)


if __name__ == '__main__':
    raise SystemExit(main())

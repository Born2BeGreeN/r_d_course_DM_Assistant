# Порівняння локального судді з людиною · 28.11.2026

Людських оцінок: 14; {'pass': 6, 'fail': 8}. Суддя завершив оцінювання 4/14; eval_error: 10. Збіг із людиною серед завершених оцінок: 2/4. Помилки не зараховано як pass або як правильні збіги.

| Case | Людина | Машина | Correctness / error |
|---|---|---|---|
| cal_dev01 | pass | eval_error | ValueError: Inconsistent abstention verdict |
| cal_dev02 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev03 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev04 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev05 | pass | fail | correct |
| cal_dev06 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev07 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev08 | pass | fail | correct |
| cal_dev09 | fail | eval_error | ValueError: Answer execution error, not a valid refusal |
| cal_dev10 | pass | eval_error | ValueError: Inconsistent abstention verdict |
| cal_dev11 | fail | fail | abstention_wrong |
| cal_dev12 | fail | fail | abstention_wrong |
| cal_missing | pass | eval_error | ValueError: Inconsistent abstention verdict |
| cal_wrong_scope | pass | eval_error | ValueError: Inconsistent abstention verdict |

Метрики поточного запуску:

```json
{
  "answer_execution_errors": 6,
  "answerable": 12,
  "answerable_coverage": {
    "covered": 4,
    "rate": 0.3333333333333333,
    "total": 12
  },
  "correct_abstentions": 2,
  "faithfulness": {
    "assessed": 6,
    "not_assessed_questions": 12,
    "rate": 0.0,
    "supported": 0
  },
  "judge_eval_errors": 10,
  "note": "Faithfulness is supported/assessed among successful assessments; zero assessed => null, never 1. Coverage, refusals and errors are separate.",
  "questions": 14,
  "unanswerable": 2,
  "wrong_abstentions": 2
}
```

Faithfulness наведено лише для успішно оцінених тверджень; це не точність на всіх питаннях. Для відмови/порожнього набору тверджень faithfulness null, coverage й abstentions окремі.

Виконано через локальний .tools/bin/uv.exe: unittest discover -s evals/hw2/scoring_tests -v (після виправлення тесту — 13/13); evals.hw2.score_calibration --check-ready (успішно); evals.hw2.score_calibration (справжній локальний qwen2.5:3b). Платних API немає.

Виправлено лише тест блокування до ручного review: тепер він підставляє pending у копії тестових даних, а не вимагає, щоб справжній human_reviews.json залишався порожнім. Ваші labels, відповіді та judge prompts не змінено.

Наступний крок — розбір розбіжностей і eval_error на development/calibration; результати v1 зберегти. Поріг якості та надійність судді для CI автоматично не затверджено. Held-out запуск і ans16 цим кроком не виконуються.

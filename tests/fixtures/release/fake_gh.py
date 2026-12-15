"""Подставной `gh api`: отвечает проверками коммита из файла FAKE_GH_STATE."""
import json, os, sys
состояние = open(os.environ["FAKE_GH_STATE"]).read().strip()
if состояние == "error":
    print("HTTP 404", file=sys.stderr); sys.exit(1)
прогоны = {"green": [{"name": "набор", "status": "completed", "conclusion": "success"},
                     {"name": "мутации", "status": "completed", "conclusion": "skipped"}],
           "red": [{"name": "набор", "status": "completed", "conclusion": "failure"}],
           "pending": [{"name": "набор", "status": "in_progress", "conclusion": None}],
           "none": []}[состояние]
print(json.dumps({"total_count": len(прогоны), "check_runs": прогоны}))

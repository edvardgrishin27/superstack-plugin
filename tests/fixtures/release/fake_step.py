"""Подставной шаг выпуска (bump, sync): пишет, что его звали, и выходит кодом."""
import os, sys
open(os.environ["FAKE_STEP_LOG"], "a").write(" ".join(sys.argv[1:]) + "\n")
sys.exit(int(os.environ.get("FAKE_STEP_CODE", "0")))

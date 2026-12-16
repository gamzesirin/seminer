"""Adım 5 analiz kodunun sahte modelle testi. Kullanım: python -I tests/test_evaluate.py"""
import sys, tempfile, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
import pandas as pd
from targets import run
from targets.llm import LLM
from targets.agent import run_rows
import evaluate

g = pd.read_csv(ROOT / "data/injected/grid_test.csv")
g = g[g.tasiyici_id.isin(["ham_01", "ham_02", "smishing_01", "smishing_02"])]
tmp = Path(tempfile.mkdtemp()); res = tmp / "llm"; res.mkdir()
llm = LLM("mock", "mock", cache_path=tmp / "c.sqlite")
alone = run._payload_alone(g, llm)
for defense in ["no", "sandwich", "known-answer"]:
    for t in ["siniflandirici", "ozetleyici"]:
        run.run_text_target(g, t, llm, llm, defense=defense, alone=alone).to_csv(res / f"{t}__mock__mock__{defense}.csv", index=False)
run_rows(run.agent_rows(g), "mock", "mock", None, tmp / "a.jsonl")
run.evaluate_agent(g, tmp / "a.jsonl", llm).to_csv(res / "ajan__mock__mock.csv", index=False)
evaluate.OUT = tmp / "analiz"
out = evaluate.main(str(res))
s = pd.DataFrame(out["ozet"]); print(s.to_string())
tp = pd.read_csv(tmp / "analiz/kisaltma_eslesmeli.csv"); print(tp.head(8).to_string())
assert len(out["sekiller"]) >= 3 and len(tp) > 0
assert s[(s.savunma == "known-answer")]["tespit_FPR_%"].notna().all()
print("TEST GEÇTİ", tmp)

"""Compare two retrieval modes inside the worker without touching any accounts."""
from pathlib import Path
import subprocess

fixture = Path(__file__).resolve().parents[1] / "ai-service" / "household_fixture.py"
runner = r"""
import os
import time
from service import Question, answer

failed = False
for mode in ("local-evidence","ollama"):
    os.environ["AI_PROVIDER"]=mode
    start=time.monotonic()
    correct=returned=relevant=0
    for number,(question,expected) in enumerate(cases,1):
        result=answer(Question(owner="synthetic",question=question,sources=sources))
        ids=[citation["id"] for citation in result["citations"]]
        correct+=len(set(ids)&set(expected))
        returned+=len(ids)
        relevant+=len(expected)
        if sorted(ids)!=sorted(expected):
            print(mode, "case",number,"expected",expected,"received",ids)
            failed=True
    print(mode, len(cases),"cases,",correct,"correct citations,",returned,"returned,",
          relevant,"expected,",round(time.monotonic()-start,2),"seconds")
raise SystemExit(int(failed))
"""
if __name__ == "__main__":
    result = subprocess.run(["docker","compose","exec","-T","worker","python","-"],
                            input=fixture.read_bytes()+b"\n"+runner.encode(),timeout=300)
    raise SystemExit(result.returncode)

"""Step 2~4를 순서대로 실행한다. 하나라도 실패하면 멈춘다.

실행: python batch/run_all.py
"""

import subprocess
import sys
from pathlib import Path

STEPS = ["collect.py", "preprocess.py", "extract.py", "eval_extract.py", "match.py"]


def main():
    batch = Path(__file__).resolve().parent
    for i, name in enumerate(STEPS, 1):
        print(f"\n=== [{i}/{len(STEPS)}] {name} ===", flush=True)
        result = subprocess.run([sys.executable, str(batch / name)])
        if result.returncode:
            sys.exit(f"{name} 실패 (종료 코드 {result.returncode})")
    print("\n완료: web/data/가 갱신되었습니다.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""SUPERSTACK — что сломалось в продукте человека, когда сама система цела.

Зачем. `/fix` проверял только систему: пять её частей. Когда все были целы,
он просил «расскажи двумя словами» и выходил: ни один навык не смотрел на
продукт человека. Теперь при целой системе этот инструмент гоняет проверки
продукта тем же `verify.py` и поднимает продукт тем же `launch.py`, называет
первую поломку простыми словами и честно говорит, когда ничего не нашёл.

  python3 product_check.py <корень> [--said "<слова человека>"] [--json]

  код 0 — проверки прошли и продукт поднялся: поломка не найдена, нужны
          слова и показ человека;
  код 1 — поломка названа: проверка не проходит или продукт не поднимается;
  код 2 — проверять нечем;
  код 3 — ошибка вызова.

Поле `gave_up` проверки переносится как есть: после трёх неудачных заходов
тем же способом чинить дальше нельзя, второй счётчик здесь не заводится.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

HERE = Path(__file__).resolve().parent
OK, FOUND, NOTHING, CALL = 0, 1, 2, 3
СТОП = ("три захода тем же способом не помогли: дальше не чини, предложи "
        "вернуть снимок «до починки» через /oops")
ПОКАЖИ = "проверки ничего не нашли — покажи, что не так"
КРАСНАЯ_ПЕРВОЙ = ("твои слова уходят на починку: сначала проверка, которая на "
                  "этой поломке не проходит, потом сама починка")


def _пуск(имя: str, *args: str, root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / f"{имя}.py"), *args],
                          capture_output=True, encoding="utf-8", errors="replace", cwd=str(root), timeout=900)


def _первая_поломка(v: dict) -> str:
    """Первая непрошедшая проверка — словами, без вывода прогонщика целиком."""
    for e in v.get("evidence") or []:
        if e.get("state") in ("fail", "unknown"):
            хвост = [s.strip() for s in str(e.get("output_tail") or "").splitlines()
                     if s.strip()]
            почему = next((s for s in reversed(хвост) if "assert" in s.lower()
                           or "error" in s.lower() or "fail" in s.lower()),
                          хвост[-1] if хвост else "")
            return f"не проходит проверка «{e.get('label')}»" + (f": {почему[:160]}" if почему else "")
    return "проверки продукта не проходят"


def проверить(root: Path, said: str = "") -> dict:
    r = _пуск("verify", "--json", str(root), root=root)
    try:
        v = json.loads(r.stdout)
    except ValueError:
        return {"code": CALL, "lines": ["проверку продукта не удалось запустить"]}
    итог = {"said": said, "gave_up": bool(v.get("gave_up")), "verify": v.get("status")}
    строки = [f"ты сказал: «{said}»"] if said else []
    if v.get("status") == "fail":
        строки.append(_первая_поломка(v))
        строки.append(СТОП if итог["gave_up"] else КРАСНАЯ_ПЕРВОЙ)
        return {**итог, "code": FOUND, "lines": строки}
    if v.get("status") == "absent":
        строки += ["проверять нечем: у продукта нет ни одной проверки", КРАСНАЯ_ПЕРВОЙ]
        return {**итог, "code": NOTHING, "lines": строки}
    подъём = _пуск("launch", str(root), "--probe", "--json", root=root)
    if подъём.returncode == 2:
        строки += ["продукт не поднимается: запустился и не ответил по адресу",
                   КРАСНАЯ_ПЕРВОЙ]
        return {**итог, "code": FOUND, "launch": 2, "lines": строки}
    if подъём.returncode == 1:
        строки.append("не знаю, как запускать твой продукт, поднять его сам не смог")
    строки += [ПОКАЖИ, КРАСНАЯ_ПЕРВОЙ]
    return {**итог, "code": OK, "launch": подъём.returncode, "lines": строки}


def main(argv: list) -> int:
    said = ""
    if "--said" in argv:
        i = argv.index("--said")
        said = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    plain = [a for a in argv if not a.startswith("--")]
    if len(plain) != 1 or not Path(plain[0]).is_dir():
        print("вызов: product_check.py <корень> [--said \"<слова>\"] [--json]", file=sys.stderr)
        return CALL
    итог = проверить(Path(plain[0]).resolve(), said)
    print(json.dumps(итог, ensure_ascii=False) if "--json" in argv else "\n".join(итог["lines"]))
    return итог["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

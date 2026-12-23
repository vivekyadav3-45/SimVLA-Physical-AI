
import json
from pathlib import Path

words = {
    2: "two",
    4: "four",
    6: "six",
    8: "eight",
    12: "twelve",
    18: "eighteen"
}

templates = [
    "Sort {n} {items} using {r} robots",
    "Use {r} robots to sort {n} {items}",
    "Please assign {r} robotic arms to sort {n} {items}",
    "I want {n} {items} sorted by {r} robots",
    "Using {r} Panda arms, sort {n} {items}",
    "Distribute the sorting of {n} {items} across {r} arms",
    "Can {r} robots inspect and sort {n} {items}",
    "Have {r} robotic arms process and sort {n} {items}"
]

rows = []

for r in (2, 4, 6):
    for cycles in (1, 2, 3):
        n = r * cycles

        for cart in (False, True):
            for i, template in enumerate(templates):
                for style in (0, 1):
                    for items in ("parts", "components"):

                        cmd = template.format(
                            n=words[n] if style else n,
                            r=words[r] if style else r,
                            items=items
                        )

                        if cart:
                            cmd += " and use the cart"
                        elif i % 2 == 0:
                            cmd += " without a cart"

                        rows.append({
                            "instruction": cmd,
                            "output": {
                                "intent": "sort",
                                "parts": n,
                                "robots": r,
                                "cycles": cycles,
                                "cart": cart
                            }
                        })

path = Path("reports/training320/instructions_advanced.jsonl")
trainer = Path("llm321.py")

source = Path("llm320.py").read_text(encoding="utf-8")

old = "obj==parse(row['instruction'])"

if source.count(old) != 1:
    raise RuntimeError("Trainer source mismatch")

updated = source.replace(old, "obj==row['output']")
compile(updated, "llm321.py", "exec")

if trainer.exists() or path.exists():
    raise FileExistsError("Output already exists; no overwrite performed")

path.parent.mkdir(parents=True, exist_ok=True)

trainer.write_text(updated, encoding="utf-8")

with path.open("x", encoding="utf-8") as f:
    for row in rows:
        f.write(json.dumps(row) + "\n")

print("Advanced instruction examples:", len(rows))
print("New trainer created: llm321.py")
print("SUCCESS: Dataset preparation complete")
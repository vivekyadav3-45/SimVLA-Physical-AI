
import json
import subprocess
import uuid
import secrets
from pathlib import Path

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel

from llm321 import prompt
from validator322 import validate, reference_plan

ROOT = Path(__file__).resolve().parent

BASE = ROOT / "models/SmolLM2-135M-Instruct"
ADAPTER = ROOT / "reports/training320/lora_advanced"
ROUTER = ROOT / "reports/training320/router.json"
PYTHON = ROOT / ".venv/Scripts/python.exe"

torch.set_num_threads(4)

print("Loading SimVLA trained model...")

tokenizer = AutoTokenizer.from_pretrained(
    str(BASE),
    local_files_only=True
)

base = AutoModelForCausalLM.from_pretrained(
    str(BASE),
    local_files_only=True
)

model = PeftModel.from_pretrained(base, str(ADAPTER))
model.eval()


def generate_plan(command):

    inputs = tokenizer(
        prompt(command),
        return_tensors="pt"
    )

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            max_new_tokens=96,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id
        )

    return tokenizer.decode(
        output[0][inputs["input_ids"].shape[1]:],
        skip_special_tokens=True
    ).strip()


def main():

    print("\nSIMVLA 32.3 - LANGUAGE CONTROL")
    print("SIMULATION ONLY")
    print("Type exit to quit.")

    while True:

        command = input("\nRobot instruction: ").strip()

        if command.lower() == "exit":
            break

        try:
            reference_plan(command)
        except ValueError as error:
            print("COMMAND REJECTED:", error)
            continue

        raw = generate_plan(command)

        print("\nLLM OUTPUT:", raw)

        accepted, reason = validate(command, raw)

        if not accepted:
            print("EXECUTION BLOCKED:", reason)
            continue

        plan = json.loads(raw)

        print("\nVALIDATED TASK PLAN")
        print(json.dumps(plan, indent=2))

        canonical = (
            f"sort {plan['parts']} parts "
            f"on {plan['robots']} arms"
        )

        if plan["cart"]:
            canonical += " with cart"
        else:
            canonical += " without cart"

        print("\nFactory command:", canonical)

        if input("Type RUN to start simulation: ") != "RUN":
            print("Execution cancelled.")
            continue

        if not ROUTER.is_file():
            print("Learned router model not found.")
            continue

        folder = (
            ROOT / "reports/training320/language_control"
            / uuid.uuid4().hex[:12]
        )

        seed = 2000000000 + secrets.randbelow(100000000)

        args = [
            str(PYTHON),
            str(ROOT / "training320.py"),
            "collect",
            str(folder),
            "--command", canonical,
            "--seeds", "1",
            "--start-seed", str(seed),
            "--model", str(ROUTER),
            "--gui"
        ]

        result = subprocess.run(args, cwd=ROOT)

        if result.returncode == 0:
            print("\nSIMULATION COMPLETED")
        else:
            print("\nSIMULATION FAILED OR STOPPED")

        print("Results folder:", folder)


if __name__ == "__main__":
    main()

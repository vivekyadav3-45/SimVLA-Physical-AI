
import json
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel
from llm321 import prompt

BASE = "models/SmolLM2-135M-Instruct"
ADAPTER = "reports/training320/lora_advanced"

torch.set_num_threads(4)

tokenizer = AutoTokenizer.from_pretrained(BASE)
base = AutoModelForCausalLM.from_pretrained(BASE)
model = PeftModel.from_pretrained(base, ADAPTER)

model.eval()

tests = [
    ("Please use two robots to sort four components.",
     4, 2, False),

    ("Assign a team of four robotic arms to sort twelve items.",
     12, 4, False),

    ("I need eighteen components sorted by six robots.",
     18, 6, False),

    ("Use the cart while four robots sort eight cubes.",
     8, 4, True),

    ("Without a cart, have two Panda robots sort six cubes.",
     6, 2, False),

    ("Let six robotic arms sort twelve objects using the cart.",
     12, 6, True),

    ("Can you get two arms to sort two components?",
     2, 2, False),

    ("With the help of the cart, sort four parts using four robots.",
     4, 4, True)
]

correct = 0
valid_json = 0

for command, parts, robots, cart in tests:

    expected = {
        "intent": "sort",
        "parts": parts,
        "robots": robots,
        "cycles": parts // robots,
        "cart": cart
    }

    inputs = tokenizer(prompt(command), return_tensors="pt")

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            max_new_tokens=96,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id
        )

    result = tokenizer.decode(
        output[0][inputs["input_ids"].shape[1]:],
        skip_special_tokens=True
    ).strip()

    print("\nCOMMAND:", command)
    print("EXPECTED:", expected)
    print("PREDICTED:", result)

    try:
        prediction = json.loads(result)
        valid_json += 1

        if prediction == expected:
            correct += 1
            print("STATUS: PASS")
        else:
            print("STATUS: FAIL")

    except json.JSONDecodeError:
        print("STATUS: INVALID JSON")

print("\n========== FINAL RESULTS ==========")
print("Total tests:", len(tests))
print("Valid JSON:", valid_json)
print("Correct predictions:", correct)
print("Accuracy:", correct / len(tests) * 100, "%")

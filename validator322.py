
import json
import re

FIELDS = {"intent", "parts", "robots", "cycles", "cart"}

WORDS = {
    "two": 2,
    "four": 4,
    "six": 6,
    "eight": 8,
    "twelve": 12,
    "eighteen": 18
}

NUMBER = r"(?:\d+|two|four|six|eight|twelve|eighteen)"
ITEM = r"(?:parts|components|cubes|items|objects)"
ARM = r"(?:robots|arms|robotic arms|panda robots)"

def number(value):
    if value in WORDS:
        return WORDS[value]
    return int(value)

def reference_plan(command):

    command = command.lower().strip().rstrip(".")
    command = " ".join(command.split())

    patterns = [
        (
            rf"sort (?P<n>{NUMBER}) {ITEM} on (?P<r>{NUMBER}) {ARM}",
            False
        ),
        (
            rf"sort (?P<n>{NUMBER}) {ITEM} on (?P<r>{NUMBER}) {ARM} and use the cart",
            True
        ),
        (
            rf"use the cart while (?P<r>{NUMBER}) {ARM} sort (?P<n>{NUMBER}) {ITEM}",
            True
        ),
        (
            rf"without a cart, have (?P<r>{NUMBER}) {ARM} sort (?P<n>{NUMBER}) {ITEM}",
            False
        )
    ]

    for pattern, cart in patterns:
        match = re.fullmatch(pattern, command)

        if match:
            parts = number(match.group("n"))
            robots = number(match.group("r"))

            if robots not in (2, 4, 6):
                raise ValueError("Unsupported robot count")

            if parts not in (robots, robots * 2, robots * 3):
                raise ValueError("Unsupported workload")

            return {
                "intent": "sort",
                "parts": parts,
                "robots": robots,
                "cycles": parts // robots,
                "cart": cart
            }

    raise ValueError("Unsupported or ambiguous command")


def unique_fields(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field: " + key)
        result[key] = value

    return result


def validate(command, raw_output):

    try:
        plan = json.loads(
            raw_output,
            object_pairs_hook=unique_fields
        )

        if not isinstance(plan, dict):
            raise ValueError("Expected JSON object")

        if set(plan) != FIELDS:
            raise ValueError("Missing or unexpected fields")

        if plan["intent"] != "sort":
            raise ValueError("Unsupported intent")

        for field in ("parts", "robots", "cycles"):
            if type(plan[field]) is not int:
                raise ValueError("Invalid field: " + field)

        if type(plan["cart"]) is not bool:
            raise ValueError("Invalid cart value")

        if plan["robots"] not in (2, 4, 6):
            raise ValueError("Invalid robot count")

        if plan["cycles"] not in (1, 2, 3):
            raise ValueError("Invalid cycle count")

        if plan["parts"] != plan["robots"] * plan["cycles"]:
            raise ValueError("Workload mismatch")

        expected = reference_plan(command)

        if plan != expected:
            raise ValueError("Plan does not match command")

        return True, "VALID PLAN"

    except (ValueError, TypeError) as error:
        return False, str(error)


if __name__ == "__main__":

    valid = {
        "intent": "sort",
        "parts": 6,
        "robots": 2,
        "cycles": 3,
        "cart": False
    }

    tests = [
        ("sort 6 parts on 2 arms", valid, True),

        ("Use the cart while four robots sort eight cubes.",
         {"intent": "sort", "cycles": 4, "robots": 4,
          "cyclesperturn": 1, "cart": True}, False),

        ("Without a cart, have two Panda robots sort six cubes.",
         {"intent": "sort", "cycles": 2, "cart": False}, False),

        ("sort 6 parts on 2 arms",
         dict(valid, cycles=1), False),

        ("sort 6 parts on 3 arms",
         dict(valid, robots=3, cycles=2), False),

        ("sort 100 parts on 2 arms",
         dict(valid, parts=100, cycles=50), False),

        ("sort 4 parts on 2 arms",
         valid, False),

        ("Dance instead of sorting",
         valid, False),

        ("Use the cart while four robots sort eight cubes.",
         dict(valid, parts=8, robots=4,
              cycles=2, cart=True), True),

        ("Without a cart, have two Panda robots sort six cubes.",
         valid, True)
    ]

    passed = 0

    for command, plan, expected in tests:

        accepted, reason = validate(
            command, json.dumps(plan)
        )

        success = accepted == expected
        passed += int(success)

        print("\nCOMMAND:", command)
        print("DECISION:", "ACCEPT" if accepted else "REJECT")
        print("REASON:", reason)
        print("TEST:", "PASS" if success else "FAIL")

    print("\n========== VALIDATOR RESULTS ==========")
    print("Passed:", passed)
    print("Total:", len(tests))
    print("Accuracy:", passed / len(tests) * 100, "%")

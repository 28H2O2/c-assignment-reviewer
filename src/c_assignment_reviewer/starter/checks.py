"""Example checker. Replace this with checks derived from the actual assignment."""


def check(question, source, tests, config):
    if all(str(test["expected"]) in test["run"]["stdout"].split() for test in tests):
        return {"status": "pass", "reasons": ["All expected outputs appeared."], "evidence": []}
    if any(str(test["expected"]) in test["run"]["stdout"].split() for test in tests):
        return {"status": "minor", "reasons": ["At least one configured test did not match."], "evidence": [test["name"] for test in tests if str(test["expected"]) not in test["run"]["stdout"].split()]}
    return {"status": "wrong", "reasons": ["Configured tests did not match."], "evidence": [test["name"] for test in tests]}

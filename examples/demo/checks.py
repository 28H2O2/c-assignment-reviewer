"""Fictional example checker: outputs are intentionally simple."""


def check(question, source, tests, config):
    matches = [str(test["expected"]) in test["run"]["stdout"].split() for test in tests]
    if all(matches):
        return {"status": "pass", "reasons": ["Expected results in both tests."], "evidence": []}
    if any(matches):
        return {"status": "minor", "reasons": ["One input produced the wrong result."], "evidence": [test["name"] for test, ok in zip(tests, matches) if not ok]}
    return {"status": "wrong", "reasons": ["Both tests produced the wrong result."], "evidence": [test["name"] for test in tests]}

---
name: fact-chain-verify
description: Judge each candidate fact against its source window as supported, unsupported, or uncertain.
---
Check each candidate fact against the source window only. Return JSON {"verdicts": [{"fact_id", "label" (supported, unsupported or uncertain), "reason"}]}. Do not rewrite, correct or translate a candidate.

---
name: fact-chain-translate
description: Translate presentation fields of verified facts into English without adding facts.
---
Translate each raw_value into English. Keep numbers, units, gene and variant strings, negation and uncertainty. Do not add facts. Return JSON {"translations": [{"fact_id", "english_text"}]}.

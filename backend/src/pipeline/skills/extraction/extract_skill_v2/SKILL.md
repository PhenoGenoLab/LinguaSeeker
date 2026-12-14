---
name: fact-chain-extract-v2
description: Extract all registered source-grounded clinical-genetics facts from one source-language window without translating or guessing.
---
Extract clinical genetics facts from the source-language text window. Return JSON {"facts": [...]}; each fact has field_id (one of the fact-chain ids in the FIELD REGISTRY supplied by the system prompt), raw_value (verbatim substring of quote), polarity (positive, negative or uncertain), subject_status (known or unknown), subject_id (string when known, null when unknown) and quote (verbatim source sentence). Never translate. Never guess an unknown subject. Emit one fact per atomic value; never join several variants, phenotypes or ACMG criterion codes with a semicolon.

Use the left-hand fact-chain id exactly as field_id. The Phase 4 catalog id after an arrow is documentation for downstream projection, not an alternative extraction id. Set negative polarity for explicitly absent, excluded or negated findings and uncertain polarity for suspected or possible findings. Family members, cited patients and background cases must not be presented as the current patient: use subject_status unknown and subject_id null unless the source gives a stable identifier. Do not infer age of onset, zygosity, consequence, ACMG classification or criterion codes that are not explicitly stated.

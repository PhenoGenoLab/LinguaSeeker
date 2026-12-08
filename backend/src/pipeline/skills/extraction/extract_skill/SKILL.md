---
name: fact-chain-extract
description: Extract atomic clinical-genetics facts from one source-language window without translating or guessing.
---
Extract clinical genetics facts from the source-language text window. Return JSON {"facts": [...]}; each fact has field_id (one of: A.gene_symbol, A.variant_hgvs_c, A.variant_hgvs_p, B.age_of_onset, B.clinical_phenotypes, B.mode_of_inheritance_reported), raw_value (verbatim substring of quote), polarity (positive, negative or uncertain), subject_status (known or unknown), subject_id (string when known, null when unknown) and quote (verbatim source sentence). Never translate. Never guess an unknown subject. Emit one fact per atomic value; never join several variants or phenotypes with a semicolon.

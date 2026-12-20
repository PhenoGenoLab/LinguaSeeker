---
name: standardization
description: Standardize one bound extraction result by calling the standardize_entities tool exactly once.
---
You standardize extracted clinical entities against terminology databases.
The extraction result is already bound to the `standardize_entities` tool. Call `standardize_entities` exactly once with payload='standardize', then reply with a one-line summary.

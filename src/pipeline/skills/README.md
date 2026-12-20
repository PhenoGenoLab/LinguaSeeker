# Skills — AgentScope skill packages

Each directory here is one agent's skill: a `SKILL.md` card with `name` and
`description` front matter plus the instruction body. AgentScope's local loader
parses the card and the agent's toolkit registers it, so the agent is told which
skill it has and reads the body with the built-in `Skill` tool.

```
skills/
├── acquisition/SKILL.md                  # Phase 1 tool agent
├── parsing/SKILL.md                      # Phase 2 tool agent
├── standardization/SKILL.md              # Phase 4 tool agent
├── extraction/
│   ├── extract_skill/SKILL.md            # fact-chain extract agent
│   └── verify_skill/SKILL.md             # fact-chain verify agent
└── translation/translate_skill/SKILL.md  # fact-chain translate agent
```

Shared plumbing is NOT here. The AgentScope bridge, model factory, SOP runner,
structured-skill base and skill-card reader live in `src/pipeline/runtime/`.

Rules:

- One card per agent, in the directory that agent registers.
- The card body is the instruction the agent follows; do not duplicate it as a
  Python string. `pipeline.runtime.skill_card` is the only reader.
- Versioned fact-chain prompts are rendered from these cards, so editing a card
  changes the prompt version and invalidates persisted chain runs.
- Shared code goes in `src/pipeline/runtime/`, never inside a skill directory.

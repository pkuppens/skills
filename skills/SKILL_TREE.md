# Skill tree

Discoverable index of skills in this library. Keep aligned with folders under `skills/` (one `SKILL.md` per skill directory).

## Meta

| Skill | Path | Purpose |
|-------|------|---------|
| skills-transfer | [skills-transfer/SKILL.md](skills-transfer/SKILL.md) | Install, catalog, derivative skills |
| repo-transfer | [skills-transfer/repo-transfer/SKILL.md](skills-transfer/repo-transfer/SKILL.md) | Land skills tree via PR |
| skill-creation | [_meta/skill-creation/SKILL.md](_meta/skill-creation/SKILL.md) | Author skills: SKILL.md structure, frontmatter, progressive disclosure; install before authoring |

Also in `_meta/`: [human-ai-execution.md](_meta/human-ai-execution.md) (which steps an agent may do alone). How skills compose: [COOPERATION.md](COOPERATION.md). Agent rules for this directory: [CLAUDE.md](CLAUDE.md).

## Agent orchestration

| Skill | Path | Purpose |
|-------|------|---------|
| ai-factory | [ai-factory/SKILL.md](ai-factory/SKILL.md) | Supervisor + subagent swarm; confidential tasks on local Ollama via LiteLLM, public tasks on cloud Claude |

## Repo maintenance

| Skill | Path | Purpose |
|-------|------|---------|
| branch-cleanup | [branch-cleanup/SKILL.md](branch-cleanup/SKILL.md) | Fetch/prune, fast-forward, verify content, and delete merged (incl. squash-merged) local+remote git branches |
| finish-work | [finish-work/SKILL.md](finish-work/SKILL.md) | Land one PR: preflight, rebase, local gate, CI watch, review, approval where the repo enforces one (else the user's instruction to merge), merge only with that sign-off and green CI on the same head commit, watch main, cleanup |
| dependabot | [dependabot/SKILL.md](dependabot/SKILL.md) | Daily check of Dependabot PRs assigned to you: classify semver severity, require green CI and a clean rebase, post formal reviews, merge safe bumps, then watch the base branch; adapt, cap (with revalidation) or plan a rewrite for the rest |
| improve-skill | [improve-skill/SKILL.md](improve-skill/SKILL.md) | Improve a skill repo-first: issue, branch, validator, fresh-agent + user review, PR, then relink the personal copy in ~/.claude/skills (Windows junction/overlay) |
| minor | [minor/SKILL.md](minor/SKILL.md) | Finish a minor GitHub issue end to end without asking: validate, decide open questions, record decisions as issue comments, implement, PR with transcript, merge |

## Language and framework skills

| Skill | Path | Purpose |
|-------|------|---------|
| terminal | [terminal/SKILL.md](terminal/SKILL.md) | Multi-OS terminal orchestration: live execution and shell script authoring (.bat, .ps1, .sh), context detection, copy-paste-safe commands |
| cmd | [terminal/cmd/SKILL.md](terminal/cmd/SKILL.md) | Windows cmd.exe and batch files (replaces external batch-files) |
| powershell | [terminal/powershell/SKILL.md](terminal/powershell/SKILL.md) | PowerShell 5.1 and 7+ |
| bash | [terminal/bash/SKILL.md](terminal/bash/SKILL.md) | bash on Linux, macOS, WSL2, Git Bash |
| zsh | [terminal/zsh/SKILL.md](terminal/zsh/SKILL.md) | zsh (macOS default): paste-breaking differences from bash |

### Terminal tree (nested)

```text
terminal/
├── SKILL.md              # orchestrator
├── references/
├── cmd/SKILL.md
├── powershell/SKILL.md
├── bash/SKILL.md
└── zsh/SKILL.md
```

## Legacy refactoring skills

For code bases that are too large for an agent to read at one time. The shared idea: an agent writes code quickly, but proving the new code correct is the slow part. So make the oracle first (compiler, semantic index, tests, output comparison), then let the oracle direct the work. Terms: [CONTEXT.md](../CONTEXT.md#language-legacy-refactoring).

| Skill | Path | Purpose |
|-------|------|---------|
| oracle-first-refactor | [oracle-first-refactor/SKILL.md](oracle-first-refactor/SKILL.md) | The four-step oracle ladder and the deliberate-breakage technique that makes the compiler enumerate every call site |
| call-site-exhaustiveness | [call-site-exhaustiveness/SKILL.md](call-site-exhaustiveness/SKILL.md) | Did I find every call site? Method ladder by soundness, the three-way comparison procedure, and the recall-reporting rule |
| legacy-build-container | [legacy-build-container/SKILL.md](legacy-build-container/SKILL.md) | Run it in any project root: it works out the toolchain, writes a Docker container with a period-correct one and the instructions to use it, and keeps a reviewed record of environments that built |

```text
legacy-build-container        # oracle step 1 exists at all
          |
          v
oracle-first-refactor         # name the oracle, break the API on a branch
          |
          v
call-site-exhaustiveness      # compare three methods, report recall honestly
```

Worked example with stored output: [`workshops/legacy-refactor/`](../workshops/legacy-refactor/README.md). Related: [ai-factory](ai-factory/SKILL.md) decides whether the editing model runs locally or in the cloud.

## Documentation skills

| Skill | Path | Purpose |
|-------|------|---------|
| readme-authoring | [readme-authoring/SKILL.md](readme-authoring/SKILL.md) | Create, review, and rewrite READMEs — covers getting the code, prerequisites, and dev-mode run instructions as first-class sections |

## Strategy and lifecycle skills

| Skill | Path | Purpose |
|-------|------|---------|
| tech-stack-recommender | [tech-stack-recommender/SKILL.md](tech-stack-recommender/SKILL.md) | Recommend tech stacks based on project requirements/constraints |
| architecture-pattern-selector | [architecture-pattern-selector/SKILL.md](architecture-pattern-selector/SKILL.md) | Select architecture patterns (monolith, microservices, modular monolith, serverless) |
| architecture-retrofit | [architecture-retrofit/SKILL.md](architecture-retrofit/SKILL.md) | Reverse engineer an as-is architecture baseline from code when docs are missing or stale; evidence-tagged, re-runnable |
| architecture-drift | [architecture-drift/SKILL.md](architecture-drift/SKILL.md) | Check the documented architecture against the code and turn dependency rules into executable checks |
| scalability-advisor | [scalability-advisor/SKILL.md](scalability-advisor/SKILL.md) | Scale guidance across 0-1 to 10M+ users with architecture recommendations per stage |
| cost-estimator | [cost-estimator/SKILL.md](cost-estimator/SKILL.md) | TCO and budget projections for technology decisions |
| roadmap-generator | [roadmap-generator/SKILL.md](roadmap-generator/SKILL.md) | Epic/story/task breakdown with effort estimates and validation checkpoints |
| delegation-prompt-crafter | [delegation-prompt-crafter/SKILL.md](delegation-prompt-crafter/SKILL.md) | Structure prompts for specialist agent handoff |
| request-analyzer | [request-analyzer/SKILL.md](request-analyzer/SKILL.md) | Classify technical requests and identify vague requirements |
| clarification-protocol | [clarification-protocol/SKILL.md](clarification-protocol/SKILL.md) | Generate targeted questions for missing context |
| antipattern-detector | [antipattern-detector/SKILL.md](antipattern-detector/SKILL.md) | Detect structural anti-patterns in proposals and architectures |
| assumption-challenger | [assumption-challenger/SKILL.md](assumption-challenger/SKILL.md) | Surface implicit assumptions and wishful thinking |
| brutally-honest-code-review | [brutally-honest-code-review/SKILL.md](brutally-honest-code-review/SKILL.md) | Evidence-first code review with certainty levels |
| challenge | [challenge/SKILL.md](challenge/SKILL.md) | Independent second look at an idea, plan or document for common pitfalls; a clean verdict is allowed |
| validation-report-generator | [validation-report-generator/SKILL.md](validation-report-generator/SKILL.md) | Produce structured 8-section validation reports with verdicts |
| ml-cv-specialist | [ml-cv-specialist/SKILL.md](ml-cv-specialist/SKILL.md) | ML/CV expertise patterns and model selection guidance |

### Strategy pipeline (sequential flow)

```text
request-analyzer -> clarification-protocol -> delegation-prompt-crafter
       |                                              |
       v                                              v
architecture-pattern-selector  tech-stack-recommender  scalability-advisor  cost-estimator
                    \                /          |            |             /
                     \              /           |            |            /
                  antipattern-detector  assumption-challenger     (parallel analysis)
                              \                   /
                               v                 v
                      brutally-honest-code-review validation-report-generator

ml-cv-specialist — independent domain-specific skill
```

## Migration

- [issue #13](https://github.com/pkuppens/skills/issues/13): Epic — Migrate all 13 personal skills from local `~/.claude/skills/` to pkuppens/skills (done; landed in #12)
- `readme-authoring` migrated from `~/.cursor/skills/readme-authoring` (local-only, not yet symlinked to a shared source), extended with explicit getting-the-code / prerequisites / dev-server-vs-deploy guidance and GFM admonition usage inspired by GitHub's `create-readme` skill
- Additional lifecycle skills migrate from [`pkuppens/pkuppens`](https://github.com/pkuppens/pkuppens) per [issue #90](https://github.com/pkuppens/pkuppens/issues/90). See repository issues for status.

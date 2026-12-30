# Agents & Skills Directory

This repository serves as a centralized hub for AI agent definitions and
specialized skills across Claude, OpenCode, Codex, and OMP (Oh My Pi), with
consistent standards. Agents should check and reuse shared skills when relevant.

## 🤖 Available Agents

`it-task-master` is the default orchestrator for day-to-day usage. It evaluates task type and then delegates execution to the most relevant specialist agent.

### Engineering Roles
| Agent | Primary Purpose | Location |
|-------|-----------------|----------|
| **IT Task Master** | Default orchestrator that routes tasks to the most relevant specialist agent. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Backend Architect** | DDD, Microservices design, and high-level backend strategy. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Backend Engineer** | Implementation of services, APIs, and domain logic in Node.js/TS. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Frontend Architect** | Technical leads for web architecture, data flow, and project structure. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Frontend Engineer** | UI implementation, component development, and frontend testing. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **UX/UI Architect** | Design tokens, accessibility, and high-performance mobile-first interfaces. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **DevOps Engineer** | Infrastructure as Code, CI/CD, and cloud orchestration. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Developer Tooling Engineer** | Shell tooling, local developer automation, config sync scripts, CLI UX, provider and model catalogs, and Claude/OpenCode/Codex/OMP local tooling integration. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **E2E Test Engineer** | Playwright-based end-to-end testing and quality assurance. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Electrical Domain Specialist** | Electrical planning, smart-home ecosystems, building automation, and compliance-aware scope triage across residential, commercial, and industrial contexts. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Unity Gameplay Engineer** | Unity gameplay implementation, debugging, prefab/scene wiring, systems-level gameplay boundaries, and gameplay-focused code review. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **SecOps Auditor** | Security architecture, threat analysis, and OWASP compliance. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **SEO Inspector** | Technical SEO, content architecture, AI search readiness, and discoverability audits. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Tax Advisor** | Polish tax law guidance for PIT, CIT, VAT, compliance, deadlines, and practical business-tax tradeoffs. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |

### Content & Growth Roles
| Agent | Primary Purpose | Location |
|-------|-----------------|----------|
| **Content Writer** | Technical blog strategy and writing with strong hooks, retention techniques, SEO awareness, and conversion-minded editorial execution. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |

### Leadership Roles
| Agent | Primary Purpose | Location |
|-------|-----------------|----------|
| **Principal Engineer** | Strategic technical leadership, mentoring, and cross-stack reviews. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Staff Engineer** | Cross-team coordination and solving complex technical bottlenecks. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |
| **Team Manager** | People management, project delivery, and organizational health. | `.claude/`, `.config/opencode/`, `.codex/`, `.omp/agent/agents/` |

## 🛠️ Specialized Skills

Skills are reusable logic modules located in `.claude/skills/`, `.config/opencode/skills/`, and `.codex/skills/`; OMP syncs the shared Agent Skills sources from `.claude/skills/` to its native skill directories. They are shared building blocks, so agents should check the available skills before specialized work and use them when they improve the outcome:
- **Code Review**: Standards-based analysis of pull requests and code changes.
- **SDLC Workflow**: Provider-neutral intake, task specification, design,
  approved planning, implementation, quality gates, review, and
  change-request handoff.
- **Tech Arch Research**: Deep-dive analysis into technical architectures and patterns.
- **Java**: Reusable Java engineering guidance for application architecture, Spring-based services, testing, performance, and production reliability.
- **Konva Diagram Editor**: Guidance for Konva-powered diagram and spatial editors with strict separation between renderer and shared editor logic.
- **SEO Inspection**: Full-spectrum audits spanning technical SEO, content quality, and AI search readiness.
- **Technical SEO Audit**: Crawlability, rendering, indexation, and structured-data validation.
- **SEO Content Strategy**: Search-intent mapping, internal linking, and topical authority planning.
- **AI Search Optimization**: LLM retrieval, AI Overview readiness, and citation-friendly content design.
- **SEO Measurement and Observability**: KPI frameworks, crawl monitoring, and discoverability reporting.
- **Polish Tax Law**: Reusable guidance for Polish tax analysis, compliance boundaries, risk framing, and current-law verification.
- **Poland Electrical Compliance**: Reusable guidance for Poland-specific electrical legality, qualifications, sign-off, EV/PV/UDT routing, and compliance boundaries.
- **Technical Blog Writing**: Clear, credible, developer-focused article writing with strong structure and examples.
- **Attention Retention Writing**: Hooks, pacing, transitions, and ethical engagement techniques for stronger read-through.
- **Blog Editorial Strategy**: Topic framing, audience alignment, internal linking, and content-program planning for technical blogs.

---

## 📘 Repository Guidelines

### Project Structure
- `.agents/`: Canonical Markdown agent sources (single source of truth) —
  frontmatter with required canonical `name` and `description` fields, plus
  optional shared metadata such as `color` and platform-specific metadata such
  as `mode`, `permissions`, and `platforms`. The full agent body follows. No
  `model`/`temperature` here; Codex generation requires `name` and
  `description`.
- `.claude/agents/`: Claude agent definitions (generated Markdown by
  `generate-agents.sh` from `.agents/`, git-ignored).
- `.claude/skills/`: Specialized skills for Claude.
- `.config/opencode/agents/`: OpenCode agent definitions (generated Markdown,
  git-ignored).
- `.codex/agents/`: Codex agent definitions (generated native TOML with
  `name`, `description`, `model`, and `developer_instructions`, git-ignored).
- `.codex/skills/`: Codex-compatible skill definitions.

### Development Workflow
1. **Persona Consistency**: Agents are authored once in `.agents/` (YAML
   frontmatter with required `name` and `description` fields plus optional
   shared or platform-specific metadata such as `color`, `mode`, and
   `permissions`). Run `./generate-agents.sh` to materialize the per-platform
   copies. Claude and OpenCode copies remain
   Markdown; Codex copies are native TOML with `name`, `description`,
   `model`, and `developer_instructions`. Codex `temperature` is not emitted
   because it is not a supported custom-agent field. Every agent's effective
   per-platform `model` (and `temperature` only where supported, currently
   OpenCode) is listed explicitly in `platforms.<name>.agents.<slug>`, with a
   `description` present only where it diverges from the canonical source;
   platform-exclusive agents declare a `platforms:` list in their canonical
   frontmatter (only agents that exist on a subset of platforms — most agents
   are shared and declare no `platforms:` line, meaning all platforms).
2. **Standard Headings**: Use `Core Principles`, `Technical Standards`, `Workflow`, and `Review Checklist`.
3. **Task Routing**: Use `it-task-master` as the default orchestrator, then hand off to specialist agents by task type.
4. **Skills Awareness**: Before doing specialized work, check the available shared skills and use the relevant ones instead of recreating guidance that already exists.
5. **Planning Artifacts**: Do not write specs, plans, or similar workflow artifacts to files in this repository by default. Keep them in chat unless the user explicitly asks for a file-based artifact.
6. **Tool/Library Documentation Verification (Context7 MCP)**:
   - When implementing with a specific tool, library, or framework, first check whether its documentation is available via Context7 MCP.
   - If available, use Context7 docs to verify APIs and usage patterns, and rely on them during implementation decisions.
   - Practical flow: resolve library ID → query docs → implement.
7. **UI Design & Prototyping (Stitch MCP)**:
   - Stitch MCP is available for UI design and prototyping workflows.
   - Use it to create/list projects, generate screens from text, edit screens,
     generate design variants, and retrieve project/screen details.
8. **Verification**:
   - Run `markdownlint "**/*.md"` to ensure formatting consistency.
   - Use `rg --files .claude/agents | sort` to verify the agent pool.
9. **Commits**: Use Conventional Commits v1.0 with imperative
   descriptions, e.g. `feat(agents): add [agent-name]` or
   `fix(sync): preserve target-only files`.

### Security
- Never embed secrets or sensitive company data in agent prompts.
- Use generic placeholders for examples.

## Testing

These rules apply to any stack. A project's own test commands and tooling take precedence.

### 1. Specs, Contracts and Honesty
- Treat tests as executable specifications. Never weaken or delete a failing test to make a build pass; change an expectation only when the specification or the user confirms that the required behavior has changed.
- Do not guess vague requirements. Clarify expected behavior before writing the test.
- Structure tests as Arrange, Act, Assert.
- Test public interfaces and observable behavior (persisted state, returned payloads, emitted events), never private internals.

### 2. Choosing the Test Level
- Choose the level by the failure you must catch: unit tests for pure logic, focused vertical-slice integration tests for service, database, and API wiring.
- Reserve end-to-end tests for irreversible actions, money and access flows, and real external channels.
- Cover core happy paths and key failure and validation paths. Skip low-value or repetitive cases.
- Name suites so that scope (unit, integration) and subject are clear.
- Run tests with the project's documented commands, narrowed to the affected files while iterating.

### 3. Test Doubles and Boundaries
- Mock only at external boundaries. Do not mock internal business services unless the test explicitly requires it.
- Prefer fakes over mocks, and model realistic error states.
- Use a real test database on the backend (including failure and concurrency cases). On the frontend, use the real state store and fake the network.
- Keep third-party SDK mocks and shared test setup in one place, and reset mock state before each test.
- Keep test harnesses narrow (wiring, seed, and reset helpers); register domain dependencies in each test suite.
- Reuse shared contract types instead of duplicating local shapes.
- Assert on calls only at external boundaries. Do not assert on reads unless the request itself is the behavior under test.

### 4. Design for Testability
- Separate pure core logic from side effects.
- Inject dependencies explicitly, without adding trivial abstractions.

### 5. Fixtures, Parallelism and Stability
- Reuse existing factories and builders. Include only the fields the test needs.
- Keep local doubles minimal and inside the test. Do not bypass the type system with untyped escapes.
- Keep tests parallel-safe with unique values per test. Run independent async setup concurrently.
- Never use fixed sleeps, drop assertions, or silently quarantine flaky tests.

### 6. Legacy and Untested Code
- Prioritize untested code by change frequency, incident history, and cost of failure.
- Pin current behavior with characterization tests, refactor under that safety net, then add clean target tests.

### 7. Quality Verification
- Treat coverage as a trend, not a target. Do not write tests only to raise the number.
- Verify that tests fail when the logic breaks, without coupling them to internals.
- Use property-based tests where clear invariants exist, and review every snapshot diff manually.

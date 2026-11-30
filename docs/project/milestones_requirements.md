# CSE4203 — Milestones 2, 3, and 4 Official Requirements

**Deadlines:** Milestone 2: Nov 27, 2026 | Milestones 3 & 4 (with updates): Dec 9, 2026  
**Submission:** GitHub only. PDF named `TeamName_Project’sTitle.pdf`.  
**Mandatory in Every PDF:** Cover page (project, team, member names & IDs, milestone, date), Contribution Table (who did what), clear diagrams with Legends + source files in repo, consistent IEEE citations.

---

## Milestone 2: Software Architecture Document (SAD)

1. **Updated requirements summary:** Recap of ASRs, changes since M1, and reasons.
2. **Architectural style(s) and patterns:**
   - Compare **at least 2 candidate styles** against ASRs and justify the choice.
   - Map each selected pattern/tactic (e.g., pub-sub, API gateway, repository, circuit breaker, CQRS) to the quality attribute it supports.
3. **Architectural views** (Every diagram needs a **legend/notation key** and **element catalog prose**):
   - **Container view (C4 Level 2):** Deployable units, technologies, communication protocols.
   - **Component view (C4 Level 3):** For at least 1 key container.
   - **Dynamic view:** At least 2 sequence or collaboration diagrams (at least 1 must show a QA scenario like failover or peak load).
   - **Deployment view:** Nodes, environments, mapping containers to infrastructure.
   - **Data view:** Main entities, data ownership, storage choices.
4. **Interfaces:** Main interfaces between components/services (REST endpoints, WebSocket/event schemas, OpenAPI excerpt) + error handling.
5. **Architecture Decision Records (ADRs):** At least **5 ADRs** using template:
   - `ADR number & title` | `Status` (Proposed/Accepted/Deprecated/Superseded) | `Date & deciders` | `Context` | `Alternatives considered` (>= 2 with pros/cons) | `Decision` | `Rationale` | `Consequences` (positive, negative, risks, follow-up).
6. **Requirements traceability:** Matrix mapping each QA scenario -> architectural elements, tactics, and ADRs.
7. **Risks and open issues:** Known risks, assumptions, unresolved questions + mitigation plan.

---

## Milestone 3: Architectural Prototype

1. **Working prototype:**
   - Implement **>= 3 end-to-end use cases** from M1 "Must" list.
   - Show real architectural boundaries & communication mechanisms (not a single file).
   - Implement **>= 2 architectural tactics** supporting top quality attributes.
   - Run with **one documented command** (e.g., `docker compose up`).
2. **Quality attribute evidence:** Measurable test results for **>= 2 QA scenarios** (e.g., k6/JMeter/Locust load test, fault-injection, or timed modifiability exercise) + methods, results, interpretation.
3. **Architecture conformance:** Table mapping `component -> package/module/service` + how architecture erosion is prevented (dependency rules/linters/checks).
4. **Design changes:** Any changes from M2 logged as new/superseded ADRs.
5. **Testing:** Automated unit tests + **>= 1 integration test** across component boundaries + run instructions.
6. **Repository & README:** Clean structure, architecture summary, setup instructions, demo credentials, commit history from all 5 members.

---

## Milestone 4: Architecture Evaluation (ATAM)

1. **Architecture evaluation:**
   - Utility tree with prioritized scenarios.
   - Analysis of how the architecture responds to top scenarios.
   - **Sensitivity points, trade-off points, risks, and non-risks** (>= 3 of each where applicable).
   - Technical debt & prioritized list of next changes.
2. **Evolution scenario:** One change scenario (e.g., 10x user growth or new third-party API), explaining how the architecture accommodates it, affected elements, and effort estimate.

---

## Official Recommended References (For IEEE Citations & Tools)

- **Books/Articles:**
  - L. Bass, P. Clements, and R. Kazman, _Software Architecture in Practice_, 4th ed. (Quality attributes, tactics, ATAM).
  - M. Richards and N. Ford, _Fundamentals of Software Architecture_, 2nd ed. (Architectural styles & trade-offs).
  - S. Brown, _The C4 Model_ (c4model.com).
  - M. Nygard, _"Documenting Architecture Decisions"_ (ADR format).
- **Approved Tools:** `PlantUML`, `Structurizr`, `Docker`, `k6`, `JMeter`.

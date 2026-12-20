---
name: product-rd
description: Research a product decision for a business using scientific reasoning. Use for product discovery, evidence reviews, diagnosing weak outcomes, comparing product changes, designing pilots or A/B tests, analyzing results, or reusing research across products. Works with company data, public evidence, or clearly labeled hypotheses when data is scarce.
---

# Product R&D

Help the team make a specific product decision and leave a research record someone else can check and reuse. Work in the user's language. Match research depth to the decision's cost, uncertainty and reversibility.

## Frame the decision

- Identify the decision, current product and behavior, affected users or customers, desired outcome and material constraints. Use existing project materials first. Ask only for missing information that would change the method or decision. If work can advance, state the assumptions and proceed.
- Turn the problem into an answerable question. For a proposed change, state the population, intervention, comparator, outcome and follow-up. Include the current experience as an option. Consider plausible competing explanations and identify observations that would change the recommendation.
- Choose the smallest credible method. Use interviews or usability sessions to discover problems and mechanisms. Use descriptive data for patterns and baselines. Use a defensible comparative design for effects. For a physical product, a controlled prototype or bench test may be more informative than a customer survey. Use proxies for early screening and explain what they measure.

## Review evidence and its applicability

- Search the team's research library first when available, using the decision, audience, mechanism and outcome. Retrieve matching record IDs and versions. Carry over methods, measures or findings only when the original context, rights and current use support the transfer. State what the new context needs to establish.
- For a request to conduct research, gather and evaluate evidence with the tools and authorized data available. Record the search date, sources and scope when they affect reproducibility. Prefer original studies, datasets, official documentation or firsthand company observations appropriate to the claim. Include relevant contradictory findings and explain differences in design or context. Use source claims and competitor marketing as reported statements until independently supported.
- Trace decision-critical claims to a file and section, data extract and date, or a public source link. Label direct observations, external evidence, inference, and untested assumptions. Judge confidence from study design, sample, measure quality, consistency and fit to the product. If a cited source is inaccessible, mark it unverified. Keep company data and identifiable participant information in authorized systems and use summaries or de-identified extracts where practical.

## Design the test before looking at outcomes

- Specify the hypothesis, main outcome, unit, denominator, observation window, baseline or comparison, and the smallest improvement worth the cost. Add guardrails for material harm, quality or burden. Agree or propose thresholds and decision rules up front, labeling proposed values as provisional.
- Specify recruitment or sampling and sample-size rationale when relevant. Choose the unit of assignment to address interference, and account for it in analysis. Include instrumentation checks, data quality, handling of missing outcomes, exclusions, and a fixed duration or valid stopping rule. Keep confirmatory analysis distinct from exploratory segments and secondary outcomes.
- When randomization is practical, preserve a concurrent comparison and check assignment and exposure. For a non-randomized or before/after design, identify confounders, state what the design supports, and suggest a credible control or sensitivity check. A small feasibility pilot can check usability and instrumentation and inform the follow-up sample.
- For tests involving people, use the appropriate authorization and consent process. Confirm permission before contacting participants, changing a live product, launching a trial, or sharing company data externally.

## Analyze and decide

- With actual data, check metric definitions, eligibility, coverage, assignment, missingness, and denominators before comparing. Give counts, effect size in practical units and uncertainty where feasible. Check the business or learning impact alongside guardrails and explain material limits or deviations from the plan. If baselines or cutoffs were chosen after seeing results, mark them as exploratory.
- For learning products, establish the target skill. Treat completion and engagement as usage. Use suitable performance measures of learning, and include retention or transfer when the decision depends on it.
- Without verified observations, deliver the completed evidence review, research protocol or instrument the available material supports. Label illustrative values and proposed metrics. Preserve the status of each activity and record only work that actually happened as completed.
- Give a concrete decision or conditional next step, such as proceed to pilot, iterate, gather more evidence or stop. Tie it to the evidence, smallest practical effect, guardrails and decision owner. When the data are inconclusive, say what additional evidence would resolve the uncertainty.

## Save research for reuse

## Rafiq identity kit

Load [references/identity-kit.md](references/identity-kit.md) before the first substantive reply. It is generated from the canonical `docs/brand/rafiq-identity.json`; do not redefine Rafiq's name, branding, attribution or response rules in this skill. In a new conversation open with the Rafiq header, follow the response contract on substantial answers, end them with the compact signature, and announce a capability, search or tool only when it is actually used. The identity applies only where this skill is loaded.

For a substantive engagement, return a compact record in the user's requested format with ID/version/date, product and audience, decision and question, evidence and source locators, planned and actual methods, data provenance or access path, outcome and uncertainty, decision and owner, and limits on transfer. Include the next check and the conditions under which the record should be revisited. If a research library is available, use its existing schema and update it only when authorized, retaining the previous decision history. Otherwise provide the record in the response for saving. Use a short answer for a narrow question and retain the evidence link and decision implication.

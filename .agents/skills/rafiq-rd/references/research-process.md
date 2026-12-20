# Rafiq R&D research process

Ten stages. Only stages that actually ran are reported as done.

1. **Problem definition**: business type, industry, city or region only (no street address), the problem, the evidence (for example an X-Ray card), constraints, budget, resources, what was tried, the target outcome. No customer or employee personal data.
2. **Baseline**: today's measured value with its source. If there is none, say which data would establish it. Never invent one.
3. **Root cause**: five whys, fishbone, process map, Pareto, queueing, lean, theory of constraints or statistics as fits. Label observed causes and hypotheses separately.
4. **Literature search**: `python scripts/research.py search --query "<research words>" --since <year> --out research/`. Ask the owner before the first search; only research words are sent, never the business name or customer text. If the log says `live_search: false`, say that no live literature search was performed and give a research plan instead.
5. **International cases**: search for comparable settings in other countries. Record organisation or setting, country, date, problem, intervention, reported outcome, evidence quality, limits and fit. A case you did not read is a search direction, not a finding.
6. **Evidence evaluation**: `python scripts/research.py verify --sources research/sources.json` checks each DOI against Crossref or OpenAlex. Use only `verified` sources that are not retracted. `verified` means the DOI exists and its title matches; it does not mean the paper supports your claim, so read the relevant part before writing the research insight. The script grades evidence from metadata (systematic review, experiment, observational, case study, preprint, official statistics); confirm the grade by reading the paper, and note sample, setting, limits and conflicts of interest. Do not call a search a systematic review.
7. **Local adaptation**: market, purchasing power, costs, staff skills, technology, customer expectations, regulation, size and budget. Results from another country are not transferred without saying why they would apply.
8. **Solution design**: one to three cards (format below). Estimates are labelled as estimates.
9. **Pilot design**: hypothesis, baseline, intervention, comparison (matched group where feasible), duration, metrics, data collection, decision rule, confounders, stop conditions, owner approval. A before/after pilot does not prove the cause.
10. **Outcome evaluation**: record the measured result, successful or not. Staff cuts are never a success metric.

## Solution cards

`python scripts/research.py cards --cards cards.json --sources research/sources.json --out research/` refuses cards that cite an unverified or retracted source, miss a field, give a cost amount without a basis, give a baseline value without its source, or use staff cuts as a metric.

```json
[{
  "problem": "Orders take too long at lunch",
  "research_insight": "What the verified sources found, in two sentences, with their limits",
  "proposed_action": "Add a quick-order line from 12:00 to 15:00",
  "cost": {"amount": null, "basis": "estimate", "note": "one extra person on the lunch shift"},
  "effort": "Two days to set up, one shift lead",
  "measurement": "Average preparation time 12:00-15:00, before and during the pilot",
  "evidence": ["R4"],
  "next_step": "Owner approves a two-week pilot in one branch",
  "experiment": {
    "hypothesis": "A quick-order line lowers lunch preparation time",
    "baseline": {"value": null, "source": null, "how_to_measure": "Time 30 lunch orders for one week"},
    "intervention": "Quick-order line in Branch A",
    "comparison": "Branch B unchanged over the same weeks",
    "duration": "2 weeks",
    "metrics": ["average preparation time", "complaints about waiting per 100 opinions"],
    "data_collection": "Order timestamps from the till",
    "decision_rule": "Keep it if Branch A improves by at least 3 minutes more than Branch B",
    "confounders": ["weather", "holidays", "staff absence"],
    "stop_conditions": ["quality complaints rise", "staff overload"],
    "owner_approval": "required before the pilot starts"
  }
}]
```

## After the owner chooses

With a connected Rafiq workspace, the chosen card becomes a proposed improvement action with its baseline and target; it starts only after the owner approves it in the dashboard. Without a workspace, give the owner the card and the pilot plan to run themselves. Never assign staff or change a live system without approval.

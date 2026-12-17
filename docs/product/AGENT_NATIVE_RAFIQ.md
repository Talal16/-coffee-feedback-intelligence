# Rafiq Agent-Native Repository

[Powered by Coffee Feedback Intelligence](https://github.com/Talal16/-coffee-feedback-intelligence)

## One Click Setup

The owner opens this repository in a coding agent and asks Rafiq to set up their business. START_HERE.md is the owner entry point and AGENTS.md is the agent entry point. The agent runs discovery, shows the proposed setup and required approvals, executes supported steps, then returns the dashboard URL and a verified setup summary. Owner sign-in, provider permission, paid resources and production approval remain explicit steps.

## Dashboard experience

- Overview answers three questions in order. What did customers say? What is moving? What needs attention? Evidence, reporting windows and coverage appear alongside metrics.
- Customer feedback is the evidence inbox. A validated record can open a linked action draft. Rafiq typically prepares the draft from analysis and business context.
- Action board shows proposals awaiting an owner, approved actions awaiting dispatch, branch tasks to do, completed tasks awaiting review, and verified tasks. Cards show the branch and the role responsible for the current step. Open a card for details or a permitted transition. Mobile stacks the lanes in workflow order.
- Settings contains business setup, connectors and access. Workspace actions stay grouped away from setup. Preserve Arabic RTL, keyboard operation and visible focus throughout.

## Delivery sequence

1. Ship the board projection over persisted approval and task state, the validated feedback to action link and the agent discovery handoff. Check the dashboard on English desktop and Arabic mobile.
2. Add branch membership and named assignment for each active stage. Store assignee and reviewer as tenant membership IDs, with due dates and an audit history. Enforce branch and assignee scope on the API for reads and transitions. Migrate existing cards to an unassigned roster state for explicit routing. Define in-progress and blocked transitions before adding them to the UI.
3. Store the approved discovery plan, objectives and assignment rules in tenant configuration. Run Rafiq on an authorized schedule to read validated findings, create deduplicated proposals and calculate evidence coverage. Make the last run, pending approvals and failed jobs visible in the dashboard.
4. Close the loop with a baseline, target, measurement window and outcome per action. Verify changes through new feedback. Keep operational completion and measured improvement separate.

The board currently uses existing role-based routing. Action owner is a display label. Personal assignment, server-side branch access and automated recurring proposals require the later steps above.

## Business-facing manager
The default business-facing agent loads the Rafiq Manager skill, selects relevant specialist instructions by intent, announces the selected skills and purpose, and returns a unified answer. It stays in the same conversation by default and delegates only when supported. This is instruction-level routing in a coding agent, not a dashboard runtime router, scheduled service or installed plugin. See [manager skill](../../.agents/skills/rafiq-manager/SKILL.md).

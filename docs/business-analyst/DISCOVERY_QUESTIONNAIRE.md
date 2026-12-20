# Business Owner Discovery Questionnaire

Used by the Business Analyst skill (`.agents/skills/cfi-business-analyst/SKILL.md`). Ask in short rounds. Record unknowns as **unknown**. Do not invent answers.

## Round 1: Outcome
1. What type of business is this, and in which country and time zone do you operate?
2. What customer experience do you most want to improve in the next 90 days?
3. How will you know it improved? (Name a number you already track, or say that none exists.)

## Round 2: Operations
4. How many branches, and which products or services matter most?
5. Who handles customer follow-up today, and what happens after a complaint?
6. Where do customer comments come from now (in person, QR, phone, messages, reviews, POS, other)?
7. How often do you want a review of results (weekly, monthly)?
7a. Which POS or sales system do you use, how many devices, and is it cloud-based or on-device? (If known, follow `docs/integrations/POS_INTEGRATION_KIT.md`; never guess a vendor's API.)

## Round 3: Sources and permissions
8. For each source you named: who owns the account, and can you grant access yourself?
9. What history is available, and how far back?
10. Does the data contain customer names, phone numbers, or other personal details? (If yes, CFI asks for a privacy decision before import.)
11. How would you revoke access later?

## Round 4: Confirmation
12. Which decisions do you confirm now, and which do you want to decide later?
13. Do you approve sending any customer text to an external AI service? (Default: no.)

## Output

Summarize answers as a sanitized setup brief: outcome, branches and products, sources with status (approved / pending / declined), unknowns, and the next action. Do not include customer records or credentials.

Follow the [Rafiq Manifesto](../product/RAFIQ_MANIFESTO.md): AI for growth, not replacement. In Round 2, also ask which repetitive work the team would like help with and which skills they want to build.

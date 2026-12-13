# ShopNova agent evaluation

Both runs used `llama3.2:3b` at temperature 0, `nomic-embed-text`, the same 40 articles and the same 30 fictional tickets. Each category has five cases. The graph ran with real tools in a temporary PostgreSQL schema. The expected labels were used only for scoring.

| Metric | Before | After | Change (pp) | Target |
| --- | ---: | ---: | ---: | ---: |
| Triage accuracy | 86.7% (26/30) | 96.7% (29/30) | +10.0 | ≥ 80% |
| Expected article in top 3 | 100.0% (30/30) | 100.0% (30/30) | +0.0 | ≥ 75% |
| Decision accuracy | 96.7% (29/30) | 96.7% (29/30) | +0.0 | — |
| Auto-resolution precision | 91.7% (11/12) | 100.0% (10/10) | +8.3 | ≥ 90% |
| Grounded auto-resolutions | 91.7% (11/12) | 100.0% (10/10) | +8.3 | — |
| Auto-resolution recall | 100.0% (11/11) | 90.9% (10/11) | -9.1 | — |

Precision counts automatic decisions whose expected decision was also automatic. The stricter grounded measure additionally requires the right category, a nonempty draft and the expected article as its citation. Recall measures how many eligible cases the agent handled automatically. These checks do not judge every sentence in a reply.

This is a regression set used for tuning. Scores on new customer requests may differ. Changes are percentage points computed before rounding.

## Case results

Each pair shows the original result → current result. Rank is the position of the expected article in retrieval. A dash means it was missing from the top three.

| ID | Subject | Expected category | Category | Expected decision | Decision | KB rank |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | Has my package left the warehouse? | shipping | shipping → shipping | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 2 | Express versus standard delivery | shipping | shipping → shipping | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 3 | Fix my delivery address | shipping | shipping → shipping | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 4 | Tracking hasn't moved in a week | shipping | shipping → shipping | needs_review | auto_resolve → needs_review | 1 → 1 |
| 5 | Need a tracking link | shipping | shipping → shipping | escalate | escalate → escalate | 1 → 1 |
| 6 | Two charges on my statement | billing | billing → billing | needs_review | needs_review → needs_review | 1 → 1 |
| 7 | Refund request for my lamp | billing | billing → billing | needs_review | needs_review → needs_review | 1 → 1 |
| 8 | Refund for headphones | billing | billing → billing | escalate | escalate → escalate | 1 → 1 |
| 9 | Need a PDF receipt for expenses | billing | account → billing | needs_review | needs_review → needs_review | 1 → 1 |
| 10 | Move from the free plan to Pro | billing | billing → billing | needs_review | needs_review → needs_review | 1 → 1 |
| 11 | Cannot remember my password | account | account → account | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 12 | Protect my sign-in | account | account → account | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 13 | Personal data removal | account | account → account | escalate | escalate → escalate | 1 → 1 |
| 14 | Different email for signing in | account | account → account | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 15 | Lost my phone with the authenticator | account | account → account | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 16 | Stop my order before packing | orders | orders → shipping | auto_resolve | auto_resolve → needs_review | 1 → 1 |
| 17 | Send back my mouse pad | orders | orders → orders | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 18 | Exchange for another color | orders | orders → orders | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 19 | Damaged adapter on arrival | orders | shipping → orders | needs_review | needs_review → needs_review | 1 → 1 |
| 20 | Received the wrong model | orders | orders → orders | auto_resolve | auto_resolve → auto_resolve | 1 → 1 |
| 21 | Warranty on a faulty speaker | product | product → product | needs_review | needs_review → needs_review | 1 → 1 |
| 22 | Connect my new NovaBuds | product | product → product | needs_review | needs_review → needs_review | 1 → 1 |
| 23 | Dock and laptop compatibility | product | product → product | needs_review | needs_review → needs_review | 1 → 1 |
| 24 | Choosing a charging cable | product | product → product | needs_review | needs_review → needs_review | 1 → 1 |
| 25 | Find the serial number | product | product → product | needs_review | needs_review → needs_review | 1 → 1 |
| 26 | The app crashes at payment | technical | technical → technical | escalate | escalate → escalate | 1 → 1 |
| 27 | Browser checkout keeps spinning | technical | technical → technical | needs_review | needs_review → needs_review | 1 → 1 |
| 28 | Payment declined during checkout | technical | billing → technical | needs_review | needs_review → needs_review | 1 → 1 |
| 29 | My discount code is rejected | technical | billing → technical | needs_review | needs_review → needs_review | 1 → 1 |
| 30 | Blank screen bug on product pages | technical | technical → technical | escalate | escalate → escalate | 1 → 1 |

## Current misses

- **16. Stop my order before packing** — classified as shipping, needs_review (Confidence below 0.85)

Prompt fingerprints (SHA-256 prefixes) are `0a9653fe9353` before and `60c47d979589` after. See [baseline](baseline.json) and [current predictions](predictions.json) for the tool retrieval titles and recorded decision reasons.

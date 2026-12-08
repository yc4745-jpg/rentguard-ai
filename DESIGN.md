# RentGuard AI Design

## User story

As someone who wants to rent a house in New York, I hope to know exactly how much money I will spend and what points to pay attention to in the contract before signing it.
Sometimes rental contracts are hard to understand, and searching online cannot solve the specific problems in one's own contract. Often, a simple summary may overlook some additional costs or unreasonable terms. RentGuard can help tenants identify these issues and then point out the corresponding contract contents, allowing tenants to know what they should ask clearly before signing the contract.

## Design

![RentGuard system architecture](docs/assets/rentguard-system-design.png)

Green boxes are agent calls; blue boxes are read-only evidence tools. [Vector diagram](docs/assets/rentguard-system-design.svg) · [Editable Mermaid](docs/assets/rentguard-system-design.mmd).

After the user uploads the lease and any addenda, RentGuard extracts cited structured facts, separates required costs from conditional penalties and optional services, and calculates normal costs using Decimal arithmetic. Required one-time charges count even when due later; refundable deposits are cash requirements rather than spending. Unclear amounts or applicability stay unresolved. RentGuard can also search for the corresponding HPD record through the standardized address. Investigator can analyze the tenant's problems based on the existing information and conduct further searches if necessary.
And then the Critic will check whether the conclusion is supported by sufficient evidence and put forward revision suggestions. The investigator can be adjusted based on feedback. Afterwards, the system will delete the content that lacks sufficient evidence to support it in accordance with the rules and finally display the report to the user through Streamlit.

## Evaluation

We used 12 fixed offline cases to test RentGuard, among which 8 were self-designed and 4 were from official public data. Checks cover costs, retrieval, HPD records and missing data. Six of them are for development and the other six are for independent testing. All 12 cases passed their frozen checks.

Each case has a pre-set correct answer. Only when all the check items pass can the case be considered passed. At present, the comparison between enabling and disabling the Critic has only tested one case of incorrect amount, while the other five cases do not involve large models. Therefore, the results of offline tests cannot directly indicate how well Gemini performs.

Then we also used four new simulated rental contracts to test Gemini and enabled Critic. As a result, 3 cases were approved and 32 out of 33 inspection items were passed. One reason for the failure is that the system missed an electricity bill without specifying the amount, which made the monthly fee seem to have been calculated completely. However, the number of tests is relatively small and cannot yet indicate the overall performance of the system.

After solving this problem, we added timeout handling and then retested the previous four cases. This time, all 33 inspection items passed, and the p95 response time also dropped from 128.337 seconds to 42.067 seconds. However, we are still using the previous case, so it cannot be regarded as a new independent test.

Finally, we directly used four rental contract templates provided by the government for testing without making any modifications. All 40 inspection items were passed, and the p95 response time was 59.143 seconds. We also found that if tenants don't know how much it will cost to move in, directly showing $0 might make them think they don't have to pay. So we later changed it to "Unknown".

On December 7, four new NY public forms and a three-file bundle passed 45/45 frozen checks online. All sources were preserved. Additional review found conditional fees displayed as definite amounts, reassuring summaries despite missing information, one RuntimeError fallback, and missing bundle questions. Subsequent targeted fixes separate conditional charges, preserve missing-data warnings, and add fallback questions; passing the frozen checks does not mean every extracted field was correct. Full artifacts are in docs/expanded_public_eval_2026-12-07.md.

## Token cost

A run can use primary extraction, recovery, several Investigator calls, a Critic review and one revision. Retrieval adds document and query embeddings. Cost is billed input/output tokens multiplied by the respective per-million rates, plus embedding charges. Parsing, HPD lookup and Decimal calculations use no model tokens. A recorded completed run used 6,792 generation input tokens, 1,192 output tokens and 194 embedding tokens; its historical generation estimate was $0.009564 (docs/live_run_2026-12-06.md). This excludes infrastructure and is not a complete bill. Attempted calls and incomplete usage accounting are recorded; no returned usage does not mean zero cost.

## Metrics

We will track whether reports finish normally. If the system frequently malfunctions, we need to see which tool has gone wrong. Incomplete data will also be recorded.

The quality of the report is also very important. For instance, whether the rental expenses were calculated correctly and whether there was evidence to support the content in the report. We will also record how many unsubstantiated conclusions the system has intercepted and how many reports need to be modified by the Critic. Also, we want to know if the user has completed the entire process. To protect users' privacy, we will not save the original text of the rental contract in system logs or statistical data.

## Risks

Unavailable building data must not look like a clean record. Failed or ambiguous matches keep counts unknown. Explicit non-New-York property locations skip NYC HPD; location detection is limited and does not establish legal jurisdiction. Referenced attachments prompt the renter to check their upload bundle. Input screening rejects unrelated readable files, but is not proof of authenticity.

The async workflow shares 270 seconds; agent review can use up to 180 seconds of what remains. If full extraction fails, quick extraction and a cited clause-only recovery may continue into retrieval and agent review. Unfinished processing stays visibly partial. Safe diagnostics expose HTTP error categories without lease text. Conditional fees are attention items, not automatically unfair clauses; the app gives no legal verdict. Small evaluation sets, intermittent provider failures and incomplete extraction remain limitations.

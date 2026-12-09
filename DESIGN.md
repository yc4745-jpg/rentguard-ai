# RentGuard AI Design

## User story

As someone looking to rent a place in New York, we want to know how much we will actually spend and what we should pay attention to before signing the lease.Leases can be difficult to understand, and we may not find answers to my specific questions online.  A simple summary may also miss hidden fees or unfavorable terms. RentGuard helps tenants find these issues and shows them where they appear in the lease, so they know what questions to ask before signing.



## Design

After the user uploads the lease, RentGuard will calculate the rental cost and search for the corresponding HPD record through the standardized address. Investigator can analyze the tenant's problems based on the existing information and conduct further searches if necessary. And then the Critic will check whether the conclusion is supported by sufficient evidence and put forward revision suggestions. The investigator can be adjusted based on feedback. Afterwards, the system will delete the content that lacks sufficient evidence to support it in accordance with the rules and finally display the report to the user through Streamlit.

## Evaluation

We tested RentGuard using 12 offline cases: 8 self-designed and 4 from official public data. Six were used for development and six for independent testing. All 12 cases passed, covering rental costs, evidence, violation records, and missing data.



A case passes only if all checks pass. Only one case compared the Critic enabled and disabled, while the other five did not involve LLMs. Therefore, these offline results cannot directly measure Gemini's performance.



We also tested Gemini with four simulated leases and the Critic enabled. Three cases passed, with 32 out of 33 checks passing. The system missed an electricity charge with an unknown amount. The sample size was too small to evaluate overall performance.



After fixing this issue and adding timeout handling, all 33 checks passed, and the p95 response time decreased from 128.337 to 42.067 seconds. Since we reused the same cases, this was a regression test rather than an independent evaluation.



Finally, we tested four unmodified government lease templates. All 40 checks passed, with a p95 response time of 59.143 seconds. We also changed unknown move-in costs from "$0" to "Unknown" to avoid misleading tenants.



## Token cost

Token cost: In one completed Cloud Run, which includes lease extraction, investigator calls, and the critic calls, there are 6,792 input tokens, 1,192 output tokens, and 194 embedding tokens. So the overall cost, based on Google’s price, is (6,792 × 0.75 + 1,192 × 3.75 + 194 × 0.15) / 1,000,000, which is about $0.0096. This cost only includes the tokens above we recorded, but does not consider thinking tokens. Also, if you want a run with more investigator calls for revisions, the cost would be more.

## Metrics

If more people use RentGuard in the future, we first need to see if the system can generate reports normally. If the system malfunctions, we need to see which tool has gone wrong. Incomplete data will also be recorded.



We will check whether rental expenses are calculated correctly and whether the report is supported by evidence. We will also record how many unsubstantiated conclusions the system has intercepted, how many reports the Critic needs to modify and whether users complete the entire process. In order to protect users' privacy, we will not want to save the original rental contract text in system logs or statistical data.

## Risks

What We're most worried about is that when the system can't find the address, tenants will think the building has no record of violations. So We did two offline tests. If the address cannot be found, the system will display that the data is unavailable. If the number of violations is unknown, it cannot be filled in as 0. When address matching fails, the violation count will be left blank and the report will be incomplete. We have checked the code but haven't tested this process in the deployed system yet. We have only tested whether the Critic can correct the monthly rental amount, not whether it can handle address matching failures.

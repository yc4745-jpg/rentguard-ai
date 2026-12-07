# RentGuard AI Design

## User story

As someone who wants to rent a house in New York, I hope to know exactly how much money I will spend and what points to pay attention to in the contract before signing it.
Sometimes rental contracts are hard to understand, and searching online cannot solve the specific problems in one's own contract. Often, a simple summary may overlook some additional costs or unreasonable terms. RentGuard can help tenants identify these issues and then point out the corresponding contract contents, allowing tenants to know what they should ask clearly before signing the contract.

## Design

The user uploads a searchable PDF or TXT lease, with up to three supporting files. The first file is treated as the lease and the others as addenda. The parser preserves filenames and page or line locations. Gemini extracts typed fields, including missing amounts and conflicts. Decimal code calculates supported costs; the model does not perform authoritative arithmetic.

Semantic RAG embeds document chunks and retrieves relevant evidence. Official policy material has a separate index. If the user supplies an NYC address, HPD lookup resolves the building and reads complaint and open-violation records. Matching dated snapshots can provide a fallback when the live source fails.

The Investigator chooses retrieval or housing tools within a four-call budget. A separate Critic checks its candidate findings and can request one revision. Deterministic guardrails reject unsupported citations, incorrect numbers, and mismatched building IDs before publication. These implement structured output, guardrails, Semantic RAG, Generator/Critic, and offline evaluation across four course groups.

Streamlit shows basic information, expandable concerns, building context, and a summary. Processing labels identify the active tools and agents. Follow-up chat uses one grounded Gemini call over the report and selected evidence. External records are read-only; the app writes session state and downloadable output, without modifying source documents. Samples load saved synthetic reports rather than rerunning the agents.

## Evaluation

We used 12 fixed offline cases to test RentGuard, among which 8 were self-designed and 4 were from official public data. The main content of the test is to see if the system can calculate the rental expenses accurately, find relevant information, and handle the violation records and missing data correctly. Six of them are for development and the other six are for independent testing. All 12 cases have been approved so far.

Each case has a pre-set correct answer. Only when all the check items pass can the case be considered passed. At present, the comparison between enabling and disabling the Critic has only tested one case of incorrect amount, while the other five cases do not involve large models. Therefore, the results of offline tests cannot directly indicate how well Gemini performs.

Then we also used four new simulated rental contracts to test Gemini and enabled Critic. As a result, 3 cases were approved and 32 out of 33 inspection items were passed. One reason for the failure is that the system missed an electricity bill without specifying the amount, which made the monthly fee seem to have been calculated completely. However, the number of tests is relatively small and cannot yet indicate the overall performance of the system.

After solving this problem, we added timeout handling and then retested the previous four cases. This time, all 33 inspection items passed, and the p95 response time also dropped from 128.337 seconds to 42.067 seconds. However, we are still using the previous case, so it cannot be regarded as a new independent test.

Finally, we directly used four rental contract templates provided by the government for testing without making any modifications. All 40 inspection items were passed, and the p95 response time was 59.143 seconds. We also found that if tenants don't know how much it will cost to move in, directly showing $0 might make them think they don't have to pay. So we later changed it to "Unknown".

## Token cost

One recorded Cloud Run task on December 6, 2026 used Gemini 3.8 Flash for generation and Gemini Embedding 001 for embeddings: 6,792 input, 1,192 output, and 194 embedding tokens. Using the historical run's rates of $0.75 per million input and $3.75 per million output tokens gives $0.009564 for generation. This is an estimate, not the complete bill: thinking/cache accounting and embedding billing units were not fully reconciled. Cloud Run and follow-up calls are separate. Longer files, tool iterations, and a revision increase usage. We preserve the measured tokens and estimate limitations rather than claiming every review costs one cent.

## Metrics

If more and more people use RentGuard in the future, the first thing we need to do is to see if the system can generate reports normally. If the system frequently malfunctions, we need to see which tool has gone wrong. Incomplete data will also be recorded.

The quality of the report is also very important. For instance, whether the rental expenses were calculated correctly and whether there was evidence to support the content in the report. We will also record how many unsubstantiated conclusions the system has intercepted and how many reports need to be modified by the Critic. Also, we want to know if the user has completed the entire process. To protect users' privacy, we will not save the original text of the rental contract in system logs or statistical data.

## Risks

The main risk is confusing missing information with reassuring information. An unavailable HPD field must remain Unknown, and complaints must not become confirmed violations. Tests cover missing, partial, mismatched, and zero-count records. Live public data can still fail or change.

Long documents also caused extraction and Critic timeouts. Recovery now preserves supported facts and clearly marks skipped analysis; the latest targeted HUD rerun passed, but it is only two examples. The Critic did not prevent every extraction omission, so deterministic validation and explicit unknowns remain necessary. Follow-up answers can misinterpret evidence, and our rule-based attention summary is not a calibrated risk score. Scanned files remain unsupported without OCR. Before submission, we still need the final browser acceptance run and teammate review.

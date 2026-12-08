# Upload scope protection — December 7, 2026

RentGuard now screens parsed text before extraction, embeddings, HPD lookup, or agent calls. It checks every file in the bundle using bounded, model-free English-language rental-document signals; a filename or source-type label cannot establish relevance. There is no added model-classification charge.

## User-visible decisions

- Main residential lease or renewal: continue normal review. Blank monetary fields remain unknown; they do not by themselves establish an unrelated upload.
- Related rider, addendum, disclosure, consent, listing, or short rental excerpt without an identified main lease: allow a limited review, mark the result partial, display a coverage notice, and ask for the complete main lease. Even a model returning known costs cannot remove this limitation.
- Clearly unrelated documents such as resumes, bank/card statements, or identifiable research papers: stop and name the file to remove or replace.
- Content with insufficient rental signals, including unsupported/unidentified language: stop with “couldn't identify enough residential rental-document content,” rather than claiming certainty that it is unrelated. Explain the primarily English scope.
- Explicit commercial, vehicle, and equipment leases: explain that RentGuard reviews residential housing.
- Mixed bundle with an unrelated/unidentified file: stop the whole bundle, naming the problem file. No document is silently dropped.
- Identical bytes uploaded twice, including renamed copies: reject the duplicate before review, preventing one obvious source of double counting. Semantically duplicate re-exported PDFs are not detected.

The progress view includes an upload check. Content-rejection errors have their own corrective message and do not tell the user to wait for a model-service recovery. Existing file-count, size, page-count, encoding, password and OCR checks remain in place.

## Validation and limits

179 automated tests pass without live model calls. New checks cover unrelated files renamed as leases, mixed bundles, attachments without amounts, title/order handling, duplicate bytes, notices inside a main lease, attachment-only status precedence, UI error wording, and proof that rejected files never reach extraction or agents.

All eight readable public rental PDFs in `evals/real_world_inputs` passed the content screen offline: five were identified as main leases/renewals and three as supporting documents. The existing scanned Arizona PDF still correctly stops at the parser/OCR requirement. This is input-screen coverage, not a new live extraction or accuracy evaluation. Original evaluation artifacts are unchanged.

This is a heuristic scope screen, not a security boundary, semantic classifier, authenticity check, or legal-document validator. Incidental rental language can produce false acceptance and unusual layout/language can produce false rejection. Accepted document text remains untrusted to the extraction/agent prompts, and missing facts and incomplete review still require separate coverage handling. No claim is made that every non-lease will be detected.

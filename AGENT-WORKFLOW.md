# Daily research workflow

Discovery and librarian functions use deterministic Python. The next five roles use sequential prompts on one Qwen model. They provide one draft with shared failure modes. No independent scientific validation is implied.

1. Refresh the first page and advance the saved literature cursor. Collect a small set of registry and dataset candidates. Normalise identifiers, check duplicates, fetch reference metadata and at most one eligible XML body. Hold records with detected retraction markers.
2. Prioritise longitudinal nailfold titles and capillaroscopy with ulcers. Submit at most one new paper per local date. Each role sees at most 1,800 characters of the source abstract and has 240 output tokens. The model may see excerpts of prior drafts.
3. Reader extracts design and findings. Critic examines confounding. Synthesis compares with the previous reviewed excerpt if available. Evidence auditor flags unsupported inferences. Coordinator suggests questions and the next search. The first review has no comparator.
4. Inspect reports and the original paper. Check quotations, denominators, dates, timing, subtype, duplicate cohorts, corrections and retractions manually. Automated screening at intake cannot guarantee current status. Review the full text before assessing a result. Truncated drafts may omit caveats.
5. Each draft claim points to a document, source excerpt, evidence type, date and limitations. Human review is a queue state. Use a dated reviewer decision in verdict and update claims only after manual review. Allowed classifications are established, preliminary, hypothesis, contradiction and unsupported. No automatic promotion. Keep disagreements with paired citations in contradictions. There is no adjudication UI yet.

The coordinator writes questions into each report. Search priorities currently remain fixed until human revision. No clinical advice, automatic outreach or external notifications.

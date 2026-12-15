# Pilot retrieval evidence

These are the recorded Proviso 1.12 results. Verify the retrieval freeze against a clean
1.12 extraction. The fixture work in 1.13 changed the uploaded retrieval code after this run.

The candidate adds scope links for defined recipients and a separate retrieval path for compelled-disclosure notice and related qualifications. Three development fixtures cover the new behavior. The candidate hash was recorded before writing the independent fixture file. Run `sha256sum -c evaluation/retrieval-freeze.sha256` to verify it.

The fresh fixture run uses 12 synthetic NDAs authored for this task. Eleven have required rule-and-qualifier evidence and one has no compelled-disclosure notice clause. Each expected fragment must be covered by a cited span with exact character offsets.

| Metric | Proviso 1.11 | Candidate |
| --- | ---: | ---: |
| Complete governing wording, 11 positive cases | 7 | 11 |
| Complete qualifications, 11 positive cases | 1 | 10 |
| Both sets, 11 positive cases | 1 | 10 |
| Abstained on the one no-notice case | 0 | 1 |

The remaining fresh miss concerns a recipient definition phrased as “Approved Recipients are…” without a conventional definition delimiter. Preserve it for follow-up work and use a different fresh set for the next estimate.

A separate regression replay of the already inspected 24-case public ContractNLI role audit moved from 17 to 19 complete pairs. It recovered cases 21/nda-7, 493/nda-8 and 537/nda-8. The new path missed 498/nda-8, a judicial disclosure exception with notice after protective steps, where the previous version found both passages. This replay does not count as fresh evidence. No trained ranker was changed.

Re-run the synthetic comparison with the 1.11 file from a clean extraction:

```sh
.venv/bin/python -m experiments.eval_pilot_evidence evaluation/pilot_holdout.json \
  --baseline /path/to/Proviso-1.11/proviso_app/nda_ask.py
```

The synthetic cases test clause pairing and abstention. Their size and authorship limit generalization to unseen real agreements. The earlier official held-out evaluation remains the appropriate wider benchmark.

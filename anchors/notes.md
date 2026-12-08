# Anchor notes

- 2026-12-07 14:38 UTC: the first live run anchored the policy (recorded in
  `anchors.jsonl`) and one batch of paper decisions
  (tx `615Ar37rAbSSe3Ud3zTHoUXi27x32HDf9fUieyxTCvKC1Ki67w2u79sJZHqmGTd8MYNfPmAhdNReMV3NdV22knwP
  but that run then failed on a bug in the sentinel (it read the new paper
  decision files) before it could commit its files. The batch's snapshot and
  decisions were therefore never saved, so that one transaction cannot be
  checked against this repository. It is listed here instead of being
  hidden. Every later anchor is verified by `python agent/onchain.py verify`.

- 2026-12-08T14:04:20Z: the settlement vault sent 1.4 SOL (publisher) and 0.5 SOL (buyer) of devnet test SOL to fund the pay-per-check agent: tx qViqrBtTa2VERTsUvU8zfs6NnN8XrVocbfsLYzKYLqV8CjzK7jvYe5HhMCFUSagY9y1nDFgnw6fkMZGDXShwych. Settlement profit and loss is computed from its events and is unaffected.

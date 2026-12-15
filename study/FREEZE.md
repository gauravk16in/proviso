# Development validation freeze

Primary candidate: siblings. The span must be a PART_OF target of at least two distinct children in the top ten vector ranks. Promote it by 0.75 times the positive gap between its own score and the mean of the two strongest children. Shared candidate pool 20, select up to five complete spans with combined formatted cost at most 512 BGE WordPieces. Primary endpoint paired mean evidence recall. A positive lower bound of the document-cluster 95% bootstrap interval is required to promote retrieval to default. Inspect all-gold and multi-span recall and count regressions. All other arms are descriptive controls. No further changes on this development split.
fb5eeff59aadbfbe3045654899ad39b0293f9f3c53368557ef23b8cfd9973879  proviso_app/study_rank.py

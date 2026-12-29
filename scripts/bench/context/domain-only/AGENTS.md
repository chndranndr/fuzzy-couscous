# Pipeline data conventions

CSV headers name columns; each nonempty input row contains raw strings.
A missing numeric observation is distinct from a measured zero. Column
selection belongs at the input boundary; aggregate functions consume
parsed numbers, not raw records. CLI output is tab-separated and may
be consumed by scripts.

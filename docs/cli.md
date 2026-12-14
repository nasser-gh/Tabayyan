# CLI

```bash
tabayyan scan <paths|->            # detect entities
tabayyan redact <paths|-> --mode mask|remove|hash|partial
tabayyan domains <paths|-> --watchlist domains.txt
tabayyan policy residency-policy.json [-d URL ...]   # validate, explain a destination
tabayyan report audit.jsonl [--json]                 # audit evidence report
tabayyan verify audit.jsonl [--key-env VAR] [--expect-head HASH]   # check a chained audit
```

Common filters: `--min-confidence {low,medium,high}`, `--only TYPE...`,
`--exclude TYPE...`, `--json`, `--fail-on-find` (non-zero exit for CI).

`policy` and `report` are described in [Residency policy](residency-policy.md).

Exit codes: `0` clean, `1` findings with `--fail-on-find`, `2` usage or input
error (unreadable path, invalid policy, malformed audit file).

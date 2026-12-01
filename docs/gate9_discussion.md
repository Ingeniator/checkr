# Gate9: Annotator-Mock Publisher — Design Discussion

## What it would do

After gates 1–8 run quality checks, gate9 acts as a "publish" step — it POSTs the dataset to an annotator-mock HTTP service so items can be reviewed by annotators.

## Likely approach

Use `BaseRemoteValidator` (already exists at `validators/base_remote_validator.py`), since this is purely an outbound HTTP call to an external service — no local computation needed.

## Open design questions

1. **What's the annotator-mock API?**
   What URL, what payload shape does it expect?

2. **What counts as a validation error?**
   - Always succeed (gate9 is just a side-effect publisher, not a quality check)
   - Fail if upload fails (HTTP error from annotator-mock)
   - Fail per-item if the service rejects individual items

3. **What gets sent?**
   The raw messages dataset as-is, or only items that passed previous gates?

4. **Is the annotator-mock URL static config or a per-request option?**
   If it varies per dataset/project, it should go in `options`. If it's infrastructure-level, it belongs in `config/` alongside the LLM endpoints.

5. **Async or sync?**
   Uploading a large dataset could be slow — should this use the existing Redis job queue pattern, or block synchronously?

## Simplest viable design

Gate9 POSTs the dataset to a configurable `annotator_url` option, returns a success info message on 2xx, or a validation error on failure.

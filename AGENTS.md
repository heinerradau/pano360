# Working with pano360

For an edit, start with [the director’s runbook](docs/directors-cut.md).
Read the [long-form skill](skills/pano360-longform/SKILL.md) for a film
or the [short-form skill](skills/pano360-reels/SKILL.md) for vertical stories.
Use the requested outputs and language. Editorial notes describe creative intent.
Only fields documented in the CLI and project schema control the renderer.

Keep source media, transcripts, account data, fonts, model weights, brand kits
and real project manifests in a local working folder outside the checkout.
Use synthetic fixtures in contributions. A render request does not authorize
a post, upload or account change.

For code changes, preserve both language aliases and the standard-library
CLI for base renders. Load optional vision dependencies only when requested.
Run `python3 -m unittest discover -s tests` with FFmpeg and the optional
requirements installed. Test changes to lens order against both a packed
proxy and a two-stream master. Report which inputs were simulated.

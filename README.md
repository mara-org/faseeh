# Faseeh

Arabic UI should break in testing, not after launch.

If you are building for Saudi users and your checkout page only works with short English labels,
your QA is lying to you.

Arabic text behaves differently. RTL direction can be missing while the page still looks okay in a
rushed review. Mixed Arabic and English can flip reading order. Saudi phone fields need local hints.
City and address inputs should not feel imported. SAR amounts need consistent formatting. Long
Arabic button text will find every lazy fixed width you shipped.

Faseeh is a small local CLI that scans web pages for Arabic and RTL release risks before users see
them.

No API.
No cloud upload.
No database.
No LLM.
No product analytics.

Just a local release gate for teams that do not want Arabic UI bugs to survive until launch week.

## Install

For static checks:

```bash
python3 -m pip install -e .
```

For rendered browser checks:

```bash
python3 -m pip install -e ".[render]"
python3 -m playwright install chromium
```

Later, if the package earns it:

```bash
pip install faseeh
```

## Quick Start

Scan one HTML file:

```bash
faseeh examples/broken-checkout.html
```

Scan a whole folder:

```bash
faseeh examples
```

Use it as a release gate:

```bash
faseeh ./dist --fail-on high
```

Run without installing:

```bash
PYTHONPATH=src python3 -m faseeh.cli examples/broken-checkout.html
```

## What It Checks

- Arabic content without Arabic document language.
- Arabic pages without explicit RTL direction.
- Mixed Arabic and Latin text without direction isolation.
- Long Arabic action labels that may overflow on mobile.
- Buttons and links that appear to block wrapping.
- Saudi phone fields without local format hints.
- Phone inputs with weak mobile keyboard hints.
- City, district, neighborhood, and address fields with generic non-Arabic hints.
- Money labels without SAR or riyal markers.
- SAR amounts with suspicious decimal precision.
- Rendered page direction mismatches in Chromium.
- Rendered Arabic text overflowing its element box.
- Rendered elements extending outside the viewport.

## Rendered Mode

Static HTML checks are fast and useful, but some Arabic bugs only show up after the browser lays out
the page.

Rendered mode opens the page in Chromium, checks the computed layout, and saves screenshots when it
finds visual issues.

```bash
faseeh examples/broken-checkout.html --rendered --viewport mobile
faseeh examples/clean-checkout.html --rendered --viewport both
faseeh examples/rendered-overflow.html --rendered --no-static --viewport mobile
```

Rendered checks are useful for:

- Mobile Arabic button overflow.
- RTL direction that is missing after CSS is applied.
- Elements pushed outside the viewport.
- Screenshot evidence for release review.

## Output Formats

```bash
faseeh page.html --format text
faseeh page.html --format json
faseeh page.html --format csv
faseeh ./dist --format json --output faseeh-report.json
faseeh page.html --rendered --artifacts faseeh-artifacts
```

## Example Output

```text
FASEEH BLOCK: 7 finding(s)
Target: examples/broken-checkout.html
Summary: high=2 medium=4 low=1

HIGH  rtl_direction  body:6
Arabic content is present but the page is not explicitly RTL.
Review: Set dir="rtl" on html or body for Arabic-first pages.
```

## Release Gates

```bash
faseeh page.html --fail-on high
faseeh page.html --fail-on medium
```

Exit codes:

- `0`: pass
- `1`: findings found
- `2`: blocked by `--fail-on`

This makes Faseeh easy to run before a release, inside a script, or later inside CI.

## How It Works

Faseeh has two scan modes.

Static mode parses HTML locally and runs deterministic rules over:

- Document language and direction.
- Arabic text inside interactive elements.
- Mixed Arabic and Latin text.
- Form fields, labels, placeholders, and input metadata.
- SAR and riyal amount formatting.

Rendered mode uses Playwright and Chromium locally. It loads the page, reads computed direction,
measures text and element boxes, checks viewport boundaries, and writes screenshots only when visual
findings need evidence.

Same page, same rules. No model drift, no network dependency, no vendor lock-in.

## Examples

Scan a broken checkout page:

```bash
faseeh examples/broken-checkout.html
```

Scan a clean checkout page with desktop and mobile rendering:

```bash
faseeh examples/clean-checkout.html --rendered --viewport both
```

Generate a JSON report:

```bash
faseeh examples --format json --output faseeh-report.json
```

Block a release only on high-risk findings:

```bash
faseeh ./dist --fail-on high
```

## Development

```bash
python3 -m unittest discover -s tests
python3 -m compileall src tests
python3 -m pip wheel . -w /tmp/faseeh-wheel
```

## Scope

Faseeh v1 is intentionally heuristic.

It is not a replacement for manual QA, accessibility audits, visual regression suites, or real
Arabic-speaking testers.

It is a small release check for the boring Arabic and RTL mistakes that should not reach production.

## Roadmap

- HTML report.
- Multi-page crawling for local apps.
- CI examples.
- More Saudi form rules for national address, VAT, payments, and delivery flows.
- A tiny web preview if the CLI proves useful.

## Contributing

PRs are welcome if they make Arabic release QA stricter, clearer, or easier to run without turning
the tool into a heavy platform.

## About

This project is maintained under the [mara](https://github.com/mara-org) on GitHub.

Created by our CTO [@gqnxx](https://github.com/gqnxx)
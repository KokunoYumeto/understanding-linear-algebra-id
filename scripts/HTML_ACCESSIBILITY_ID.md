# Indonesian HTML accessibility post-build closure

After every clean full HTML build, run the generated-only accessibility
postprocessor, its nonmutating replay check, and the public-output finalizer
from the repository root:

```powershell
python scripts/postprocess_html_accessibility_id.py
python scripts/postprocess_html_accessibility_id.py --check-only
python scripts/finalize_public_html_id.py
python scripts/finalize_public_html_id.py --check-only
python scripts/qa_html_reader_id.py
```

The shipped frozen full asset tree already contains the 22 exact Chapter 1
Diagcess SVGs omitted by the original PreTeXt 2.39.0 full-copy path. The first
command validates that tracked closure, repairs the bounded generated graph
defects, localizes PreFigure/SRE speech and prefixes, applies `id-ID` language
metadata, and changes Diagcess 1.3.3's voice/active-language defaults to
`id-ID`. The second command replays the same reference, graph, language,
count, exact asset-set, runtime, and geometry gates without writing. Both
commands fail closed if the shipped generated profile differs; no ignored or
machine-local Chapter 1 fixture is required.

The finalizer removes development source maps and AppleDouble sidecars, strips
only the matching terminal `sourceMappingURL` comments, scans every remaining
byte for local-profile and credential-like content, and admits the one shipped
Runestone/Jobe browser-client identifier only through the exact hashed receipt
in `publication/PUBLIC_HTML_CLIENT_ALLOWLIST.json`. It never stores or prints
that literal value.

The same generated-output pass repairs three exact figure-knowl fragments that
PreTeXt emitted without usable standalone anchors: it adds their declared
figure IDs and removes only the unavailable fragment component from each
`dalam konteks` link. It also makes five exact duplicate-ID rewrites across
three files: the whole-book body ID, one footnote-content ID, and the second
image-description ID/paragraph/permalink triple in the variance activity. The
visible prose, mathematics, figures, translated XML, and target URLs are not
otherwise changed. Final validation rejects any remaining per-document
duplicate ID.

`qa_html_reader_id.py` then models PreTeXt's two-surface knowl behavior (292
hosted fragments plus the two declared contextless interactive fragments) and
replays every `href`, `src`, fragment, `data-knowl`, `data-src`, `data-cml`,
and CSS URL target. It requires zero missing local, fragment, accessibility,
or CSS targets. External links are counted but are not contacted.

These commands do not regenerate diagrams and do not edit translated PreTeXt
source. Run both check-only commands again immediately before packaging the
HTML reader. Accessibility-widget QA is DOM/text-only; do not trigger audible
speech output.

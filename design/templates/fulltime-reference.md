# Full-time reference master

[Editable reference master](fulltime-reference-dark.svg) · [320 px render](../previews/fulltime-reference-320.png) · [390 px render](../previews/fulltime-reference-390.png).

This is the requested close recreation of the supplied **fictional** score layout. It has the same composition, text hierarchy and blue/red demo initials, not official club crests. The accepted composition now uses the approved outlined Relay wordmark in the same header slot. Only the wordmark changed from the previously supplied reference recreation. The source screenshot was not committed. The separate data-driven result style keeps GitBall's current title-case logo and uses two neutral monogram discs instead of guessing club colors.

Use an approved local match archive:

```sh
python3 -m graphics.archive_result --data ./archive.json \
  --source 'Your authorised archive' --competition 'Competition name' \
  --date YYYY-MM-DD --home 'Exact Home Name' --away 'Exact Away Name' \
  --style reference-dark > /tmp/gitball-reference-score.svg
```

This is explicit opt-in SVG output from the same archive resolver. Legacy, the other styles, MCP, and messages are unchanged. The source and recorded/non-live caveat are kept on the graphic and in alternative text. No event names, scorers, times or team colors are inferred. Confirmed 0–0 has “No goals”; nonzero scores without event evidence say the scorers are unavailable. Long names wrap where possible, and the accessible title retains the full name. On a wide score, both sides use the same smaller display size. No public delivery is activated.

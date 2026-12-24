# Rafiq workspace design

[Powered by Coffee Feedback Intelligence](https://github.com/Talal16/-coffee-feedback-intelligence)

## Screen designs

| Screen | Desktop | Mobile |
| --- | --- | --- |
| Operations overview | Graphite navigation rail, white toolbar, dark Rafiq briefing with three live counters. Feedback trend below the briefing and approval queue alongside the chart. Recent customer voices and branch comparison follow. | Compact header and scrolling navigation. Briefing, approval queue, trend, branches and customer voices stack. |
| Customer feedback | Search, branch and validation filters above a two-pane evidence inbox. Select a row to read the full record and open a linked draft. | Filters wrap. Detail follows the selected record and can receive keyboard focus. |
| Action board | Horizontal lanes for approval, dispatch, execution, verification and completed work. Cards show identifying metadata and reveal the details and allowed controls on demand. | Lanes stack in process order. Color supports the status label. |

## Implementation order

1. Establish the visual shell and briefing using business data and explicit reporting periods. Distinguish current queues from windowed metrics.
2. Build the evidence inbox with visible filter scope and a real feedback-to-action control.
3. Restyle the task workflow while preserving existing permissions and evidence references.
4. Add authenticated named responsibility and branch authorization before enabling person-level workflow. Treat agent proposal runs as a separate auditable workflow with tenant opt-in.

Use ink and cool white for structure, saffron for the one focused action, and distinct lane colors for task state. Use shared spacing and card borders. Preserve reading direction with logical layout properties and keep controls keyboard-accessible.

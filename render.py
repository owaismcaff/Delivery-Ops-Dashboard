"""
render.py

Renders the wide (metric x date) tables as styled HTML instead of a flat
st.dataframe grid. Gives us things Streamlit's default table can't do:
  - a merged/rowspan cell for the group label (COD/PPD, or each courier),
    so each group reads as one clearly bounded block instead of the group
    name repeating on every row
  - sticky header row + sticky label columns while scrolling
  - color-coded metric rows (FASR green, RTO red, NDR amber) so the eye
    can track a metric across a wide, many-column table
"""

import html as _html

import pandas as pd

from pipeline import METRIC_DESCRIPTIONS

METRIC_CSS_CLASS = {
    "FASR %": "m-fasr",
    "RTO in 1st Att %": "m-rto",
    "RTO % (Overall)": "m-rto",
    "NDR %": "m-ndr",
    "NDR to Delivery %": "m-fasr",
    "NDR to RTO %": "m-rto",
    "NDR to Pending %": "m-ndr",
    "Orders": "m-orders",
    "1st Attempt: FASR %": "m-fasr",
    "1st Attempt: RTO %": "m-rto",
    "1st Attempt: Pending %": "m-ndr",
    "2nd Attempt: Delivered %": "m-fasr",
    "2nd Attempt: RTO %": "m-rto",
    "2nd Attempt: Pending %": "m-ndr",
    "3rd Attempt: Delivered %": "m-fasr",
    "3rd Attempt: RTO %": "m-rto",
    "3rd Attempt: Pending %": "m-ndr",
    "3+ Attempts: Delivered %": "m-fasr",
    "3+ Attempts: RTO %": "m-rto",
    "3+ Attempts: Pending %": "m-ndr",
    "Delivered % (Overall)": "m-fasr",
    "2nd Att Del %": "m-days",
    "3rd Att Del %": "m-days",
    "3+ Att Del %": "m-days",
    # Bare (un-prefixed) versions of the attempt sub-metrics, used by
    # Attempt Analysis Overall's "double block" layout - the Group column
    # already says "1st Attempt"/"2nd Attempt"/etc, so the Metric column
    # drops that prefix ("1st Attempt: RTO %" -> "RTO %") and needs its own
    # color lookup entry rather than falling through to no color.
    "RTO %": "m-rto",
    "Delivered %": "m-fasr",
    "Pending %": "m-ndr",
}

TABLE_CSS = """
<style>
.dash-table-wrap {
    background: var(--surface, #ffffff);
    overflow: auto;
    max-height: 640px;
    border-radius: 14px;
    border: 1px solid var(--border, #e2e8f0);
    box-shadow: 0 1px 2px rgba(15,23,42,0.04), 0 1px 3px rgba(15,23,42,0.06);
    margin: 0.25rem 0 1.75rem 0;
}
table.dash-table {
    border-collapse: separate;
    border-spacing: 0;
    width: 100%;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    font-size: 13px;
}
.dash-table th, .dash-table td {
    padding: 9px 16px;
    white-space: nowrap;
}
.dash-table thead th {
    background: var(--table-header-bg, #0f172a);
    color: var(--table-header-text, #f8fafc);
    position: sticky;
    top: 0;
    z-index: 3;
    text-align: right;
    font-weight: 600;
    font-size: 12.5px;
    border-bottom: 1px solid var(--table-header-bg, #0f172a);
}
.dash-table thead th.label-col { text-align: left; z-index: 5; }
.dash-table thead th a.sort-link { color: inherit; text-decoration: none; }
.dash-table thead th a.sort-link:hover { text-decoration: underline; }
.dash-table thead th a.sort-link .sort-arrow { font-size: 10px; margin-left: 2px; opacity: 0.8; }
.dash-table td.group-col, .dash-table th.group-col {
    position: sticky;
    left: 0;
    width: 140px;
    min-width: 140px;
    z-index: 2;
}
.dash-table td.metric-col, .dash-table th.metric-col {
    position: sticky;
    left: 140px;
    width: 170px;
    min-width: 170px;
    z-index: 2;
}
.dash-table.no-group td.metric-col, .dash-table.no-group th.metric-col {
    left: 0;
}
.dash-table thead th.group-col, .dash-table thead th.metric-col { z-index: 6; }
.dash-table td.label-col {
    background: var(--surface-alt, #f8fafc);
    font-weight: 600;
    color: var(--text-secondary, #334155);
    text-align: left;
    border-right: 1px solid var(--border, #e2e8f0);
}
.dash-table td.date-col {
    text-align: right;
    color: var(--text-primary, #1e293b);
    border-bottom: 1px solid var(--border-faint, #eef1f6);
    border-right: 1px solid var(--border-faint, #e8edf3);
    font-variant-numeric: tabular-nums;
}
.dash-table th.date-col { border-right: 1px solid var(--border-faint, #e8edf3); }
.dash-table th.date-col:last-child, .dash-table td.date-col:last-child { border-right: none; }
/* Marks the last sub-column of each date's metric group (2D Cut, where
   several metrics sit side by side under one date) with a heavier line, so
   each date reads as one sealed-off block instead of metrics from
   neighboring dates blurring together. */
.dash-table td.date-end, .dash-table th.date-end { border-right: 2px solid var(--text-faint, #94a3b8); }
.dash-table tbody tr:hover td.date-col { background-color: var(--hover-bg, #f0f5ff); }
.dash-table tr.group-start td { border-top: 2px solid var(--border-strong, #cbd5e1); }
.dash-table td.m-fasr { color: var(--good, #15803d); }
.dash-table td.m-rto { color: var(--bad, #b91c1c); }
.dash-table td.m-ndr { color: var(--warn, #b45309); }
.dash-table td.m-orders { color: var(--text-label, #475569); font-weight: 500; }
.dash-table td.m-days { color: #4338ca; font-weight: 500; }
.dash-table td.label-col.m-fasr { color: var(--good, #15803d); }
.dash-table td.label-col.m-rto { color: var(--bad, #b91c1c); }
.dash-table td.label-col.m-ndr { color: var(--warn, #b45309); }
/* Header sub-columns (2D Cut's Orders/FASR%/RTO%/... row) sit on the dark
   navy header background, so the data cells' dark saturated colors above
   would be nearly invisible there - these are softer, muted, light
   versions of the same FASR/RTO/NDR/Orders palette, just readable on
   navy instead of white. */
.dash-table thead th.sub-col.m-fasr { color: #86efac; }
.dash-table thead th.sub-col.m-rto { color: #fca5a5; }
.dash-table thead th.sub-col.m-ndr { color: #fcd34d; }
.dash-table thead th.sub-col.m-orders { color: #cbd5e1; }
.dash-table thead th.sub-col.m-days { color: #a5b4fc; }
.dash-table td.label-col.m-days { color: #4338ca; }
.dash-table-2row-header thead tr:nth-child(2) th { top: 34px; }
.dash-table-2row-header thead tr:first-child th.date-col { text-align: center; }
.dash-table th.sub-col { font-weight: 500; font-size: 11.5px; opacity: 0.85; }
/* Conditional-formatting (heatmap) cells - background color set inline per
   cell (see _heatmap_style in this file); text stays dark/readable
   regardless of theme since the backgrounds are deliberately pale. */
.dash-table td.heat-good { background-color: rgba(34,197,94,0.22); }
.dash-table td.heat-mid { background-color: rgba(234,179,8,0.22); }
.dash-table td.heat-bad { background-color: rgba(239,68,68,0.22); }
</style>
"""

# Conditional-formatting bands per metric: (good_cutoff, bad_cutoff) as raw
# fractions (0-1), same scale as the ratios computed throughout pipeline.py.
# "higher_better" metrics are green above good_cutoff, red below bad_cutoff;
# "lower_better" flips that. Deliberately simple fixed bands for a quick,
# readable heatmap - not percentile/relative scaling - so a cell's color
# means the same thing on every page, not just relative to its own row.
_HEATMAP_BANDS = {
    "FASR %": ("higher_better", 0.75, 0.60),
    "RTO in 1st Att %": ("lower_better", 0.05, 0.10),
    "RTO % (Overall)": ("lower_better", 0.05, 0.10),
    "NDR %": ("lower_better", 0.15, 0.25),
    "NDR to Delivery %": ("higher_better", 0.55, 0.40),
    "NDR to RTO %": ("lower_better", 0.20, 0.35),
    "NDR to Pending %": ("lower_better", 0.10, 0.20),
    "Delivered % (Overall)": ("higher_better", 0.75, 0.60),
}


def _heatmap_class(metric: str, display_value: str) -> str:
    """CSS class for conditional-formatting a single cell, or "" if this
    metric has no band defined or the cell is blank ("-"). display_value is
    the already-formatted string ("78.6%") - table_html/
    grouped_orders_fasr_table_html only ever see formatted tables (see
    pipeline.format_wide_for_display), so parsing the string back to a
    fraction here is simpler than threading the raw numeric table through
    as a second argument everywhere these are called."""
    band = _HEATMAP_BANDS.get(metric)
    if band is None or not isinstance(display_value, str) or not display_value.endswith("%"):
        return ""
    try:
        raw_value = float(display_value[:-1]) / 100
    except ValueError:
        return ""
    direction, good_cutoff, bad_cutoff = band
    if direction == "higher_better":
        if raw_value >= good_cutoff:
            return "heat-good"
        if raw_value <= bad_cutoff:
            return "heat-bad"
        return "heat-mid"
    else:
        if raw_value <= good_cutoff:
            return "heat-good"
        if raw_value >= bad_cutoff:
            return "heat-bad"
        return "heat-mid"


def _esc(v) -> str:
    return _html.escape(str(v))


def _metric_label_html(metric: str) -> str:
    """Escaped metric label, plus a "?" icon with a native-tooltip
    explanation (see pipeline.METRIC_DESCRIPTIONS) when one exists for this
    exact label - a bare native title attribute rather than a JS tooltip
    library, since it only needs to work on hover, no styling ambition
    beyond that."""
    label = _esc(metric)
    desc = METRIC_DESCRIPTIONS.get(metric)
    if desc is None:
        return label
    return f'{label}<i class="metric-help" title="{_esc(desc)}">?</i>'


def table_html(
    display_table: pd.DataFrame, has_group: bool,
    group_label: str = "Group", metric_label: str = "Metric", fixed_metric_class: str | None = None,
) -> str:
    """display_table must already be string-formatted (see
    pipeline.format_wide_for_display). Returns a self-contained scrollable
    HTML table; call inject_css() once beforehand to load the stylesheet.
    group_label/metric_label override the header text for a has_group table
    whose two index levels aren't actually (Group, Metric) - e.g. City x
    Courier Cut's (City, Courier). fixed_metric_class, when given, is used
    for every row instead of looking the row label up in METRIC_CSS_CLASS
    (which only knows real metric names) - used by the FASR-only cuts, where
    every row is the same metric (FASR %) so every row gets the same
    green."""
    cols = list(display_table.columns)
    date_headers = "".join(f'<th class="date-col">{_esc(c)}</th>' for c in cols)

    if has_group:
        header = (
            f'<tr><th class="label-col group-col">{_esc(group_label)}</th>'
            f'<th class="label-col metric-col">{_esc(metric_label)}</th>{date_headers}</tr>'
        )
        groups = display_table.index.get_level_values(0)
        metrics = display_table.index.get_level_values(1)
        n = len(display_table)
        body_rows = []
        i = 0
        while i < n:
            grp = groups[i]
            span = 1
            while i + span < n and groups[i + span] == grp:
                span += 1
            for j in range(span):
                metric = metrics[i + j]
                cls = fixed_metric_class if fixed_metric_class is not None else METRIC_CSS_CLASS.get(metric, "")
                row_vals = display_table.iloc[i + j]
                tds = "".join(
                    f'<td class="date-col {cls} {_heatmap_class(metric, v)}">{_esc(v)}</td>' for v in row_vals
                )
                group_cell = (
                    f'<td class="label-col group-col" rowspan="{span}">{_esc(grp)}</td>' if j == 0 else ""
                )
                row_class = ' class="group-start"' if j == 0 else ""
                body_rows.append(
                    f'<tr{row_class}>{group_cell}'
                    f'<td class="label-col metric-col {cls}">{_metric_label_html(metric)}</td>{tds}</tr>'
                )
            i += span
        table_class = "dash-table"
    else:
        header = f'<tr><th class="label-col metric-col">{_esc(metric_label)}</th>{date_headers}</tr>'
        body_rows = []
        for metric, row in display_table.iterrows():
            cls = fixed_metric_class if fixed_metric_class is not None else METRIC_CSS_CLASS.get(metric, "")
            tds = "".join(f'<td class="date-col {cls} {_heatmap_class(metric, v)}">{_esc(v)}</td>' for v in row)
            body_rows.append(f'<tr><td class="label-col metric-col {cls}">{_metric_label_html(metric)}</td>{tds}</tr>')
        table_class = "dash-table no-group"

    return (
        f'<div class="dash-table-wrap"><table class="{table_class}">'
        f'<thead>{header}</thead><tbody>{"".join(body_rows)}</tbody></table></div>'
    )


def grouped_orders_fasr_table_html(
    display_table: pd.DataFrame, row_label: str, subrow_label: str, sort_links: dict | None = None,
) -> str:
    """Renders a City x Courier Cut / State x Courier Cut table (see
    pipeline.group_orders_fasr_wide): rows are a (State/City, Courier)
    MultiIndex - rowspan-grouped by the first level, same idea as
    table_html()'s has_group path - but columns are a (date, metric)
    MultiIndex (Orders, FASR % per date) instead of a flat date index, so
    this needs its own 2-row header (date spanning 2 columns, then an
    Orders/FASR % sub-header) rather than reusing table_html().

    sort_links, when given (see webapp._metric_sort_links), makes each
    metric's FIRST occurrence across all dates a clickable column-header
    link that re-sorts the whole table by that metric - an alternative to
    the separate Sort dropdown. Only the first occurrence is linked (not
    every date's copy of "FASR %") so clicking doesn't visually repeat N
    times across a wide table."""
    dates = list(dict.fromkeys(d for d, _ in display_table.columns))
    # colspan must match however many metric sub-columns actually fall under
    # each date - the 2D Cut tab lets the user pick any number of metrics
    # (not just a fixed Orders+FASR% pair), so a hardcoded colspan="2" would
    # silently misalign every header cell after the first date as soon as a
    # different metric count was selected.
    cols_per_date = {}
    for d, _ in display_table.columns:
        cols_per_date[d] = cols_per_date.get(d, 0) + 1
    date_header = "".join(f'<th class="date-col date-end" colspan="{cols_per_date[d]}">{_esc(d)}</th>' for d in dates)
    # Sub-header text is tinted per metric (same FASR/RTO/NDR/Orders classes
    # the data cells below already use) instead of plain white-on-navy, so
    # the header visually connects to its column's data and different
    # metrics are distinguishable at a glance across a wide, many-date
    # table. The last metric column of each date also gets "date-end" (a
    # heavier border), so each date's whole block of metrics reads as one
    # sealed-off column group instead of blurring into the next date.
    cols_list = list(display_table.columns)
    sort_links = sort_links or {}
    _linked_metrics = set()
    metric_header_cells = []
    for i, (d, m) in enumerate(cols_list):
        end_cls = " date-end" if (i == len(cols_list) - 1 or cols_list[i + 1][0] != d) else ""
        label = _esc(m)
        href = sort_links.get(m)
        if href is not None and m not in _linked_metrics:
            _linked_metrics.add(m)
            desc = METRIC_DESCRIPTIONS.get(m)
            help_icon = f'<i class="metric-help" title="{_esc(desc)}">?</i>' if desc else ""
            label = f'<a class="sort-link" href="{_esc(href)}">{label}</a>{help_icon}'
        metric_header_cells.append(
            f'<th class="date-col sub-col {METRIC_CSS_CLASS.get(m, "")}{end_cls}">{label}</th>'
        )
    metric_header = "".join(metric_header_cells)
    header = (
        f'<tr><th class="label-col group-col"></th><th class="label-col metric-col"></th>{date_header}</tr>'
        f'<tr><th class="label-col group-col">{_esc(row_label)}</th>'
        f'<th class="label-col metric-col">{_esc(subrow_label)}</th>{metric_header}</tr>'
    )

    groups = display_table.index.get_level_values(0)
    subgroups = display_table.index.get_level_values(1)
    n = len(display_table)
    body_rows = []
    i = 0
    while i < n:
        grp = groups[i]
        span = 1
        while i + span < n and groups[i + span] == grp:
            span += 1
        for j in range(span):
            subgrp = subgroups[i + j]
            row_vals = display_table.iloc[i + j]
            tds = []
            for k, ((d, metric), v) in enumerate(zip(cols_list, row_vals)):
                cls = METRIC_CSS_CLASS.get(metric, "m-fasr")
                end_cls = " date-end" if (k == len(cols_list) - 1 or cols_list[k + 1][0] != d) else ""
                heat_cls = _heatmap_class(metric, v)
                tds.append(f'<td class="date-col {cls}{end_cls} {heat_cls}">{_esc(v)}</td>')
            group_cell = (
                f'<td class="label-col group-col" rowspan="{span}">{_esc(grp)}</td>' if j == 0 else ""
            )
            row_class = ' class="group-start"' if j == 0 else ""
            body_rows.append(
                f'<tr{row_class}>{group_cell}'
                f'<td class="label-col metric-col">{_esc(subgrp)}</td>{"".join(tds)}</tr>'
            )
        i += span

    return (
        f'<div class="dash-table-wrap"><table class="dash-table dash-table-2row-header">'
        f'<thead>{header}</thead><tbody>{"".join(body_rows)}</tbody></table></div>'
    )

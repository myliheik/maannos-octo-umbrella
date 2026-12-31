import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import matplotlib.pyplot as plt
    import pandas as pd

    args = mo.cli_args()
    summary = pd.read_csv(args.get("summary") or "soil_summary.csv")
    return args, mo, pd, plt, summary


@app.cell
def _(mo):
    mo.md("""
    # Soil types of the forecasting parcels

    Run `marimo edit python/soil_results_notebook.py -- --summary soil_summary.csv --benchmark benchmark.csv`.
    The summary comes from `03_summarise_soil.py`. Each parcel counts with its whole area
    under its dominant soil type.
    """)
    return


@app.cell
def _(mo, summary):
    year = mo.ui.dropdown([str(y) for y in sorted(summary["year"].unique())],
                          value=str(summary["year"].max()), label="Year")
    year
    return (year,)


@app.cell
def _(plt, summary, year):
    chosen = summary[summary["year"] == int(year.value)].sort_values("hectares")
    percent = 100 * chosen["hectares"] / chosen["hectares"].sum()
    organic = chosen["ORG=1_MIN=0"] == 1
    fig, ax = plt.subplots(figsize=(8, 5))
    for label, mask, color in (("Mineral", ~organic, "#c98500"), ("Organic", organic, "#2a78d6")):
        bars = ax.barh(chosen["SB_WRB"][mask], percent[mask], color=color, label=label)
        ax.bar_label(bars, fmt="%.1f", padding=3)
    ax.set_yticks(chosen["SB_WRB"])
    ax.set_ylim(-0.6, len(chosen) - 0.4)
    ax.set_xlabel("Share of mapped parcel area, %")
    ax.set_title(f"Dominant soil type, {year.value}", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower right", frameon=False)
    fig.tight_layout()
    fig
    return


@app.cell
def _(mo, summary):
    by_year = summary.pivot_table(index="SB_WRB", columns="year", values="hectares", aggfunc="sum")
    mo.vstack([mo.md("## Share of mapped area by year, %"),
               (100 * by_year / by_year.sum()).round(2).rename(columns=str).reset_index()])
    return


@app.cell
def _(args, mo, pd):
    path = args.get("benchmark")
    mo.vstack([mo.md("## Overlay methods on the same parcels"), pd.read_csv(path).round(2)]) if path else None
    return


if __name__ == "__main__":
    app.run()

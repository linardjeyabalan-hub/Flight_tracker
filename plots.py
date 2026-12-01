import sqlite3
import webbrowser
import os
import pandas as pd
import plotly.graph_objects as go

# 1. Load data from SQLite
conn = sqlite3.connect("prices.db")
df = pd.read_sql_query("SELECT * FROM prices", conn)
conn.close()

if df.empty:
    print("No data in prices.db yet.")
    exit()

# Convert run_id to datetime
df["run_time"] = pd.to_datetime(
    df["run_id"],
    format="%Y-%m-%d_%H-%M-%S"
)

# Create pivot table
pivot_df = df.pivot_table(
    index="run_time",
    columns="option_name",
    values="price",
    aggfunc="first"
).sort_index()

print("Detected routes:")
print(pivot_df.columns.tolist())

# Create chart
fig = go.Figure()

for col in pivot_df.columns:
    fig.add_trace(
        go.Scatter(
            x=pivot_df.index,
            y=pivot_df[col],
            mode="lines+markers",
            name=col,
            hovertemplate=
                "%{y:,.0f} CHF<br>%{x|%Y-%m-%d %H:%M}"
                f"<extra>{col}</extra>",
        )
    )

fig.update_layout(
    title="Flight Price Comparison",
    xaxis_title="Date",
    yaxis_title="Price (CHF)",
    hovermode="x unified",
    template="plotly_white",
    height=700
)

output_file = os.path.abspath("price_trends_return.html")
fig.write_html(output_file, include_plotlyjs="cdn")

print(f"Chart saved to {output_file}")

webbrowser.open(f"file://{output_file}")
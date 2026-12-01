import sqlite3
import pandas as pd
import plotly.express as px


def build_dashboard(db_path="prices_1.db", output_html="return_prices.html"):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query("""
            SELECT
                timestamp,
                option_name,
                flights,
                departure_time,
                arrival_time,
                layover_airport,
                layover_minutes,
                price
            FROM prices
            WHERE departure_time IS NOT NULL
              AND price IS NOT NULL
            ORDER BY timestamp ASC
        """, conn)

    if df.empty:
        print("No data available to plot.")
        return

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["layover_info"] = df.apply(
        lambda r: f"{r['layover_airport']} ({int(r['layover_minutes'])} min)"
        if pd.notnull(r["layover_airport"]) else "Direct",
        axis=1,
    )

    fig = px.line(
        df,
        x="timestamp",
        y="price",
        color="option_name",
        markers=True,
        title="CMB → HEL Flight Price Tracker (CHF)",
        labels={
            "timestamp": "Checked At",
            "price": "Total Price (CHF)",
            "option_name": "Tracked Option",
        },
        hover_data={
            "flights": True,
            "layover_info": True,
            "departure_time": True,
            "arrival_time": True,
            "price": ":.2f",
            "timestamp": "|%Y-%m-%d %H:%M",
        },
    )

    fig.update_traces(connectgaps=False, line=dict(width=2.5), marker=dict(size=8))
    fig.update_layout(
        hovermode="closest",  # Only show details for the single hovered point
        template="plotly_white",
        legend=dict(
            orientation="v",
            yanchor="top",
            y=1,
            xanchor="left",
            x=1.02,
            title_text="Tracked Option",
        ),
        margin=dict(l=50, r=220, t=60, b=50),
    )

    fig.write_html(
        output_html,
        full_html=True,
        include_plotlyjs="cdn",
        config={"responsive": True},
    )
    print(f"Generated {output_html} with {len(df)} data points.")


if __name__ == "__main__":
    build_dashboard()

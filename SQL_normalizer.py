import sqlite3

with sqlite3.connect("prices_1.db") as conn:
    cursor = conn.cursor()

    # 1. Remove the incomplete lines
    cursor.execute("""
        DELETE FROM prices
        WHERE departure_time IS NULL
    """)

    # 2. Standardize plain 'CMB-HEL_Top5' rows to include flight numbers
    rows = cursor.execute("""
        SELECT rowid, option_name, flights
        FROM prices
        WHERE option_name = 'CMB-HEL_Top5'
    """).fetchall()

    for rowid, opt_name, flights in rows:
        flight_tag = flights.replace(" -> ", "_").replace(" ", "")
        new_name = f"{opt_name}_{flight_tag}"
        cursor.execute(
            "UPDATE prices SET option_name = ? WHERE rowid = ?",
            (new_name, rowid),
        )

    print(f"Updated {len(rows)} rows.")

import sqlite3


from datetime import datetime
import logging
import os
import sqlite3
import requests
import yaml
from dotenv import load_dotenv

# Configure logging to write exclusively to execution.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler("execution.log", mode="a", encoding="utf-8")
    ],
)


class GoogleFlightsProvider:

    def __init__(self, api_key, config):
        self.api_key = api_key
        self.search_cfg = config.get("search_config", {})
        self.travelers = config.get("travelers", {})
        self.baggage = config.get("baggage", {})

    def _matches_flights(self, flight_option, target_flights):
        if not target_flights:
            return True
        if isinstance(target_flights, str):
            target_flights = [target_flights]

        # Normalize whitespace (e.g. "UL 308" vs "UL308") for reliable matching
        actual_flights = [
            " ".join(f.get("flight_number", "").split())
            for f in flight_option.get("flights", [])
        ]
        normalized_targets = [
            " ".join(tf.split()) for tf in target_flights
        ]
        return all(tf in actual_flights for tf in normalized_targets)

    def _base_params(self, segment):
        params = {
            "engine": self.search_cfg.get("engine", "google_flights"),
            "api_key": self.api_key,
            "type": segment.get("type", 2),
            "currency": self.search_cfg.get("currency", "CHF"),
            "hl": self.search_cfg.get("hl", "en"),
            "adults": self.travelers.get("adults", 1),
            "children": self.travelers.get("children", 0),
            "bags": self.baggage.get("carry_on_bags", 0),
            "exclude_basic": str(
                self.baggage.get("exclude_basic_economy", False)
            ).lower(),
        }
        if segment.get("include_airlines"):
            params["include_airlines"] = segment["include_airlines"]
        return params

    def get_all_options(self, segment):
        params = self._base_params(segment)
        params["departure_id"] = segment["departure_id"]
        params["arrival_id"] = segment["arrival_id"]
        params["outbound_date"] = str(segment["date"])

        if segment.get("type") == 1 and segment.get("date_back"):
            params["return_date"] = str(segment["date_back"])

        try:
            response = requests.get(
                "https://serpapi.com/search",
                params=params,
                timeout=30
            )
            response.raise_for_status()
            res = response.json()
        except requests.RequestException as e:
            logging.error(f"Request failed for {segment.get('name')}: {e}")
            return [], None

        if "error" in res:
            logging.error(f"API Error for {segment.get('name')}: {res['error']}")
            return [], None

        google_url = res.get("search_metadata", {}).get("google_flights_url")
        all_options = res.get("best_flights", []) + res.get("other_flights", [])

        return all_options, google_url

    def _format_flight_option(self, flight_opt, google_url):
        flights = flight_opt.get("flights", [])
        if not flights:
            return None

        layovers = flight_opt.get("layovers", [])
        layover_airports = [l.get("id") for l in layovers if l.get("id")]
        total_layover_mins = sum(l.get("duration", 0) for l in layovers)

        return {
            "price": flight_opt.get("price"),
            "flights": " -> ".join(
                f.get("flight_number", "") for f in flights
            ),
            "departure_time": flights[0].get("departure_airport", {}).get("time"),
            "arrival_time": flights[-1].get("arrival_airport", {}).get("time"),
            "layover_airport": ", ".join(layover_airports) if layover_airports else None,
            "layover_minutes": total_layover_mins if layovers else None,
            "url": google_url,
        }

    def find_top_cheapest(self, all_options, google_url, segment):
        candidates = []
        min_layover = segment.get("min_layover_minutes", 0)
        max_layover = segment.get("max_layover_minutes", 999999)
        max_stops = segment.get("max_stops", 99)

        for flight_opt in all_options:
            flights = flight_opt.get("flights", [])
            if not flights or flight_opt.get("price") is None:
                continue

            stops = max(0, len(flights) - 1)
            if stops > max_stops:
                continue

            layovers = flight_opt.get("layovers", [])
            if any(
                l.get("duration", 0) < min_layover or l.get("duration", 0) > max_layover
                for l in layovers
            ):
                continue

            formatted = self._format_flight_option(flight_opt, google_url)
            if formatted:
                candidates.append(formatted)

        candidates.sort(key=lambda x: x["price"])
        return candidates[:segment.get("top_results", 5)]

    def find_exact_match(self, all_options, google_url, target_flights, segment):
        for flight_opt in all_options:
            actual_flights = [
                f.get("flight_number") for f in flight_opt.get("flights", [])
            ]
            logging.info(
                f"{segment.get('name')} Target={target_flights} Actual={actual_flights}"
            )

            if self._matches_flights(flight_opt, target_flights):
                return self._format_flight_option(flight_opt, google_url)

        return None


def load_config():
    with open("config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def init_db():
    with sqlite3.connect("prices_1.db") as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prices (
                run_id TEXT,
                timestamp TEXT,
                option_name TEXT,
                flights TEXT,
                departure_time TEXT,
                arrival_time TEXT,
                layover_airport TEXT,
                layover_minutes INTEGER,
                price REAL,
                google_flights_url TEXT
            )
        """)


def save_price(run_id, option_name, flight_data):
    if not flight_data or flight_data.get("price") is None:
        logging.warning(f"Skipping DB insert for {option_name} (no data found).")
        return

    with sqlite3.connect("prices_1.db") as conn:
        conn.execute(
            """
            INSERT INTO prices (
                run_id, timestamp, option_name, flights,
                departure_time, arrival_time, layover_airport,
                layover_minutes, price, google_flights_url
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                datetime.now().isoformat(),
                option_name,
                flight_data["flights"],
                flight_data.get("departure_time"),
                flight_data.get("arrival_time"),
                flight_data.get("layover_airport"),
                flight_data.get("layover_minutes"),
                flight_data["price"],
                flight_data["url"],
            ),
        )


def main():
    load_dotenv()
    api_key = os.environ.get("SERPAPI_KEY")
    if not api_key:
        logging.error("SERPAPI_KEY is missing from environment variables.")
        return

    config = load_config()
    init_db()
    provider = GoogleFlightsProvider(api_key, config)

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    logging.info(f"Starting flight search run: {run_id}")

    for segment in config.get("segments", []):
        segment_name = segment.get("name", "Unnamed Segment")
        all_options, google_url = provider.get_all_options(segment)

        if not all_options:
            logging.warning(f"No flight options returned for {segment_name}")
            continue

        mode = segment.get("mode", "exact")
        target_flights = segment.get("target_flight_number")

        if mode == "cheapest" or not target_flights:
            cheapest_list = provider.find_top_cheapest(
                all_options, google_url, segment
            )

            for item in cheapest_list:
                # e.g. "UL 191 -> AY 122" -> "UL191_AY122"
                flight_tag = item["flights"].replace(" -> ", "_").replace(" ", "")
                unique_name = f"{segment_name}_{flight_tag}"
                save_price(run_id, unique_name, item)

            if not cheapest_list:
                logging.warning(f"No flights matched filters for {segment_name}")
        else:
            match = provider.find_exact_match(
                all_options, google_url, target_flights, segment
            )
            save_price(run_id, segment_name, match)

    logging.info(f"Completed flight search run: {run_id}")


if __name__ == "__main__":
    main()

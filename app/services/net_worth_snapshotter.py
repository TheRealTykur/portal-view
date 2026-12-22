"""Background process that records monthly net worth snapshots."""
import logging
import time

from app import create_app
from app.core.database import get_pool
from app.services.net_worth import maybe_take_monthly_snapshot

LOG = logging.getLogger("net_worth_snapshotter")
CHECK_INTERVAL_SECONDS = 15


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app()
    LOG.info(
        "Net worth snapshotter started. Monthly snapshots are scheduled "
        "for the 13th at 11:59 p.m. America/New_York."
    )

    while True:
        try:
            with app.app_context():
                with get_pool().connection() as connection:
                    result = maybe_take_monthly_snapshot(connection)

            status = result["status"]
            if status == "saved":
                LOG.info(
                    "Saved net worth snapshot for %s: %s",
                    result["record_date"], result["net_worth"],
                )
            elif status == "waiting_for_prices":
                LOG.warning(
                    "Snapshot is waiting for %d missing holding price(s).",
                    result["missing_price_count"],
                )
            elif status == "already_recorded":
                LOG.info("Monthly snapshot already exists for %s.", result["record_date"])
        except Exception:
            LOG.exception("Net worth snapshot check failed; will retry.")
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()

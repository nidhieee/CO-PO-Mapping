"""`python -m worker` (run from backend/): the extraction worker."""

import logging

import config  # noqa: F401  (loads the root .env before anything reads os.environ)

from worker.runner import run_forever

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_forever()
    except KeyboardInterrupt:
        logging.getLogger("attainx.worker").info("Worker stopped")

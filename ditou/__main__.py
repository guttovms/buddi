import logging
from datetime import UTC, datetime

import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ditou import limits
from ditou.db import migrate
from ditou.listening import load
from ditou.llm import connect
from ditou.settings import Settings
from ditou.web.app import create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()  # type: ignore[call-arg]
    engine = create_engine(settings.database_url)
    migrate(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as db:
        limits.forget(db, datetime.now(UTC))
    listener = load(settings.speech_model)
    if listener is None:
        logging.warning("Recording is off. To turn it on: uv run python -m ditou.listening")
    app = create_app(settings, sessions, connect(settings), listener)
    # The access log of Uvicorn would write the code of each customer's link.
    uvicorn.run(app, port=settings.port, access_log=False, log_config=None)


if __name__ == "__main__":
    main()

import logging

import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from buddi.db import migrate
from buddi.settings import Settings
from buddi.web.app import create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()  # type: ignore[call-arg]
    engine = create_engine(settings.database_url)
    migrate(engine)
    app = create_app(settings, sessionmaker(engine, expire_on_commit=False))
    # The access log of Uvicorn would write the code of each customer's link.
    uvicorn.run(app, port=settings.port, access_log=False, log_config=None)


if __name__ == "__main__":
    main()

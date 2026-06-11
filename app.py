import logging

from fastapi import FastAPI

from controllers.report_controller import router as report_controller


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="Medical Assistant Service",
        version="0.1.0",
        description=(
            "Asynchronous REST microservice for processing patient documents, "
            "extracting structured medical data, enriching medication safety "
            "signals, and delivering the final report to a callback endpoint."
        ),
    )
    app.include_router(report_controller)
    return app


app = create_app()

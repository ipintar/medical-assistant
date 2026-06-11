from fastapi import FastAPI

from controllers.report_controller import router as report_controller


def create_app() -> FastAPI:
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

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from database import Base, engine
from routers import records, weather

AUTHOR_NAME = "Le Bao Minh"
ASSESSMENT = "Tech Assessment #2 (Backend)"
ORGANIZATION_NAME = "PM Accelerator"
ORGANIZATION_DESCRIPTION = (
    "The Product Manager Accelerator Program is designed to support PM professionals through every stage of their careers. From students looking for entry-level jobs "
    "to Directors looking to take on a leadership role, our program has helped over "
    "hundreds of students fulfill their career aspirations."
    " Our Product Manager Accelerator community are ambitious and committed. Through our "
    "program they have learnt, honed and developed new PM and leadership skills, giving " 
    "them a strong foundation for their future endeavors."
)

APP_DESCRIPTION = f"""
**Author:** {AUTHOR_NAME}  
**ASSESSMENT:** {ASSESSMENT}

### About {ORGANIZATION_NAME}
{ORGANIZATION_DESCRIPTION}
"""

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=f"Weather & Travel Intelligence API — {AUTHOR_NAME}",
    description=APP_DESCRIPTION,
    docs_url=None,
)


@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui() -> HTMLResponse:
    # UI
    html = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title,
    ).body.decode("utf-8")
    html += "<style>.swagger-ui .info .title small { display: none; }</style>"
    return HTMLResponse(html)


@app.get("/", tags=["Metadata"])
def root() -> dict[str, str]:
    """Root metadata endpoint confirming author and PM Accelerator details."""
    return {
        "author": AUTHOR_NAME,
        "assessment_completed": ASSESSMENT,
        "organization": ORGANIZATION_NAME,
        "organization_description": ORGANIZATION_DESCRIPTION,
        "docs_url": "/docs",
    }


@app.get("/info", tags=["Metadata"])
def get_info() -> dict[str, str]:
    """Dedicated metadata endpoint for evaluation."""
    return root()


app.include_router(weather.router)
app.include_router(records.router)
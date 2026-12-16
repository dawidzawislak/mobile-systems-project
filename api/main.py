import asyncio
import logging
import os
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, BackgroundTasks, Response
from fastapi.middleware.cors import CORSMiddleware
import httpx

logger = logging.getLogger("uvicorn.error").getChild("api")

app = FastAPI(
    title="LOCAL ROUTE API"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Get recommender service URL from environment
RECOMMENDER_URL = os.getenv("RECOMMENDER_URL", "http://localhost:8001")
AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "http://localhost:8002")
RECOMMENDER_BASE_TIMEOUT_SECONDS = 30.0
RECOMMENDER_READ_SECONDS_PER_DAY = 7.0

@app.get("/")
def health_check():
    return {"status": "ok"}

async def wake_up_services():
    """Send a single wake-up request to each microservice."""
    async with httpx.AsyncClient(timeout=90.0) as client:
        await asyncio.gather(
            client.get(f"{RECOMMENDER_URL.rstrip('/')}/ping"),
            client.get(f"{AI_SERVICE_URL.rstrip('/')}/ping"),
            return_exceptions=True
        )


@app.get("/api/ping", status_code=204, tags=["Health"])
async def ping(background_tasks: BackgroundTasks):
    """Trigger microservice wake-up in the background."""
    background_tasks.add_task(wake_up_services)

    return Response(
        status_code=204,
        headers={"Cache-Control": "no-store"}
    )

@app.post("/api/recommend")
async def get_recommendations(request: dict):
    """
    Proxy endpoint to recommender service.
    Forwards recommendation requests to the recommender microservice.
    """
    request_id = uuid4().hex
    started_at = perf_counter()
    days = request.get("days")
    day_count = len(days) if isinstance(days, list) else 0
    read_timeout = max(
        RECOMMENDER_BASE_TIMEOUT_SECONDS,
        day_count * RECOMMENDER_READ_SECONDS_PER_DAY,
    )
    timeout = httpx.Timeout(RECOMMENDER_BASE_TIMEOUT_SECONDS, read=read_timeout)
    logger.info(
        "recommend proxy_started request_id=%s days=%d read_timeout_s=%.0f",
        request_id, day_count, read_timeout,
    )
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{RECOMMENDER_URL}/api/recommend",
                json=request,
                headers={"X-Request-ID": request_id},
            )
            response.raise_for_status()
            result = response.json()
            logger.info(
                "recommend proxy_finished request_id=%s status=%d elapsed_s=%.3f",
                request_id, response.status_code, perf_counter() - started_at,
            )
            return result
            
    except httpx.HTTPStatusError as e:
        logger.warning(
            "recommend proxy_failed request_id=%s status=%d elapsed_s=%.3f",
            request_id, e.response.status_code, perf_counter() - started_at,
        )
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Recommender service error: {e.response.text}"
        )
    except httpx.RequestError as e:
        logger.warning(
            "recommend proxy_failed request_id=%s status=503 error=%s elapsed_s=%.3f",
            request_id, type(e).__name__, perf_counter() - started_at,
        )
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to recommender service: {str(e)}"
        )
    except Exception as e:
        logger.error(
            "recommend proxy_failed request_id=%s status=500 error=%s elapsed_s=%.3f",
            request_id, type(e).__name__, perf_counter() - started_at,
        )
        raise HTTPException(
            status_code=500,
            detail=f"Error processing recommendation: {str(e)}"
        )


@app.get("/api/categories")
async def get_categories():
    """
    Get available place categories from recommender service.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{RECOMMENDER_URL}/api/categories")
            response.raise_for_status()
            return response.json()
            
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to recommender service: {str(e)}"
        )


@app.get("/api/food-categories")
async def get_food_categories():
    """
    Get available food categories from recommender service.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{RECOMMENDER_URL}/api/food-categories")
            response.raise_for_status()
            return response.json()
            
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to recommender service: {str(e)}"
        )


@app.get("/api/stats")
async def get_stats():
    """
    Get statistics about places from recommender service.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{RECOMMENDER_URL}/api/stats")
            response.raise_for_status()
            return response.json()
            
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to recommender service: {str(e)}"
        )


@app.post("/api/predict-preferences")
async def predict_preferences(request: dict):
    """
    Proxy endpoint to AI prediction service.
    Forwards prediction requests to the AI microservice.
    """
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{AI_SERVICE_URL}/predict",
                json=request
            )
            response.raise_for_status()
            return response.json()
            
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"AI service error: {e.response.text}"
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to AI service: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error processing prediction: {str(e)}"
        )

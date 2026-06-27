from fastapi import APIRouter, Depends
from starlette.responses import StreamingResponse

from app.api.dependencies import get_query_service
from app.api.schemas.query_schema import QuerySchema
from app.services.query_service import QueryService

query_router = APIRouter()


@query_router.post("/api/query", summary="自然语言问数")
async def nl_query(
    body: QuerySchema, service: QueryService = Depends(get_query_service)
):
    return StreamingResponse(service.query(body.query), media_type="text/event-stream")

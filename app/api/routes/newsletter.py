from fastapi import APIRouter

from app.models.newsletter import NewsletterSubscribeInput, NewsletterSubscribeResponse

router = APIRouter(prefix="/newsletter", tags=["newsletter"])


@router.post("/subscribe", response_model=NewsletterSubscribeResponse)
async def subscribe(body: NewsletterSubscribeInput) -> NewsletterSubscribeResponse:
    return NewsletterSubscribeResponse(
        success=True,
        message="You have been added to the Collector's Circle. Welcome.",
    )

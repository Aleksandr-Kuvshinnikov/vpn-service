from datetime import datetime
from pydantic import BaseModel, ConfigDict




class SubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    expire_at: datetime
    subscription_url: str
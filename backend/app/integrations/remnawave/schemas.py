from datetime import datetime
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel




class RemnawaveUser(BaseModel):

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    id: int
    short_uuid: str
    username: str
    status: str
    expire_at: datetime
    subscription_url: str

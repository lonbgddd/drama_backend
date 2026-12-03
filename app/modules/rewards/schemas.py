from pydantic import BaseModel, Field


class AdRewardIn(BaseModel):
    ad_network: str = Field(min_length=1, max_length=32)  # AdMob | Unity | AppLovin ...
    ad_unit_id: str = Field(min_length=1, max_length=128)
    transaction_id: str = Field(min_length=4, max_length=128)  # SSV transaction id / reward token

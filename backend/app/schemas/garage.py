from pydantic import BaseModel


class GarageOut(BaseModel):
    garage_id: str
    name: str
    city: str
    network: bool

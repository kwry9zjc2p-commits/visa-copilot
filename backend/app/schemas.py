from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    business_sector: str | None = None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

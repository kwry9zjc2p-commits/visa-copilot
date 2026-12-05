from pydantic import BaseModel,EmailStr
class UserCreate(BaseModel):
    email:EmailStr
    password:str
class Token(BaseModel):
    access_token:str
    token_type:str="bearer"
class VisaApplicationCreate(BaseModel):
    nationality:str
    destination:str
    visa_type:str
    purpose:str
    duration:str|None=None
    residence_country:str|None=None

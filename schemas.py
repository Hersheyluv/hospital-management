from pydantic import BaseModel
from typing import List, Optional

class UserCreate(BaseModel):
    username: str
    password: str
    role: str

class UserOut(BaseModel):
    id: int
    username: str
    role: str
    class Config:
        from_attributes = True

class DoctorOut(BaseModel):
    id: int
    specialty: str
    user: UserOut
    class Config:
        from_attributes = True

class PatientOut(BaseModel):
    id: int
    user: UserOut
    class Config:
        from_attributes = True
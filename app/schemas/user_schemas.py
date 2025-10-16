from pydantic import BaseModel, EmailStr, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
import re


class UserCreate(BaseModel):
    """Schema for user registration"""
    username: str
    email: EmailStr
    password: str
    phone_number: Optional[str] = None
    
    @field_validator('username')
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username requirements"""
        if not v or not v.strip():
            raise ValueError("Username cannot be empty")
        
        v = v.strip()
        if not (3 <= len(v) <= 50):
            raise ValueError("Username must be between 3-50 characters")
        
        # Only allow letters, numbers, and underscores
        if not re.match("^[a-zA-Z0-9_]+$", v):
            raise ValueError("Username can only contain letters, numbers, and underscores")
        
        return v.lower()  # Store usernames in lowercase
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength"""
        if not v:
            raise ValueError("Password cannot be empty")
        
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        if len(v) > 128:
            raise ValueError("Password is too long (max 128 characters)")
        
        # Check for at least one letter and one number
        if not re.search(r'[A-Za-z]', v):
            raise ValueError("Password must contain at least one letter")
        
        if not re.search(r'\d', v):
            raise ValueError("Password must contain at least one number")
        
        return v
    
    @field_validator('phone_number')
    @classmethod
    def validate_phone_number(cls, v: Optional[str]) -> Optional[str]:
        """Validate phone number format"""
        if v is None:
            return v
        
        # Remove spaces and common separators
        phone = re.sub(r'[\s\-\(\)]', '', v.strip())
        
        # Check if it's all digits and proper length
        if not phone.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        # Support both 10-digit and 11-digit numbers (with country code)
        if len(phone) == 10:
            return phone
        elif len(phone) == 11 and phone.startswith('1'):
            return phone
        elif len(phone) == 12 and phone.startswith('91'):  # India country code
            return phone
        else:
            raise ValueError("Phone number must be 10 digits (or 11 with country code)")
        
        return phone


class UserResponse(BaseModel):
    """Schema for user data in API responses"""
    id: int
    username: str
    email: EmailStr
    phone_number: Optional[str] = None
    is_active: bool
    created_at: datetime
    
    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    """Schema for updating user profile"""
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = None
    
    @field_validator('username')
    @classmethod
    def validate_username(cls, v: Optional[str]) -> Optional[str]:
        """Validate username if provided"""
        if v is None:
            return v
        
        v = v.strip()
        if not (3 <= len(v) <= 50):
            raise ValueError("Username must be between 3-50 characters")
        
        if not re.match("^[a-zA-Z0-9_]+$", v):
            raise ValueError("Username can only contain letters, numbers, and underscores")
        
        return v.lower()
    
    @field_validator('phone_number')
    @classmethod
    def validate_phone_number(cls, v: Optional[str]) -> Optional[str]:
        """Validate phone number if provided"""
        if v is None:
            return v
        
        phone = re.sub(r'[\s\-\(\)]', '', v.strip())
        
        if not phone.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        if len(phone) not in [10, 11, 12]:
            raise ValueError("Invalid phone number length")
        
        return phone


class UserLogin(BaseModel):
    """Schema for user login"""
    username: str  # Can be username or email
    password: str
    
    @field_validator('username')
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username/email is not empty"""
        if not v or not v.strip():
            raise ValueError("Username or email is required")
        return v.strip().lower()
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password is not empty"""
        if not v:
            raise ValueError("Password is required")
        return v


class PasswordChange(BaseModel):
    """Schema for changing password"""
    current_password: str
    new_password: str
    confirm_password: str
    
    @field_validator('new_password')
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        """Validate new password strength"""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        if not re.search(r'[A-Za-z]', v):
            raise ValueError("Password must contain at least one letter")
        
        if not re.search(r'\d', v):
            raise ValueError("Password must contain at least one number")
        
        return v
    
    def validate_passwords_match(self) -> 'PasswordChange':
        """Validate that new passwords match"""
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords don't match")
        return self
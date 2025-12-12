from cryptography.fernet import Fernet
import os
import base64

ENCRYPTION_KEY = os.environ.get("ENCRYPTION_KEY", "your-32-byte-encryption-key-change-this")

def get_cipher():
    key = base64.urlsafe_b64encode(ENCRYPTION_KEY.encode().ljust(32)[:32])
    return Fernet(key)

def encrypt_data(data: str) -> str:
    cipher = get_cipher()
    return cipher.encrypt(data.encode()).decode()

def decrypt_data(encrypted_data: str) -> str:
    cipher = get_cipher()
    return cipher.decrypt(encrypted_data.encode()).decode()
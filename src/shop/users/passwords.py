from anyio import to_thread
from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()


async def hash_password(password: str) -> str:
    # Hashing is slow on purpose. In a thread, it does not stop the event loop.
    return await to_thread.run_sync(password_hash.hash, password)


async def verify_password(password: str, hashed: str) -> bool:
    return await to_thread.run_sync(password_hash.verify, password, hashed)

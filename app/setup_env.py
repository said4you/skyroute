"""Create local Compose secrets without overwriting an existing configuration."""
import secrets
from pathlib import Path

path = Path('/workspace/.env')
try:
    with path.open('x') as stream:
        stream.write(f'POSTGRES_PASSWORD={secrets.token_hex(24)}\nSECRET_KEY={secrets.token_hex(32)}\nWEB_PORT=8001\n')
    print('Created .env with local secrets.')
except FileExistsError:
    print('.env already exists; it was not changed.')

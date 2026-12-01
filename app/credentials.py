"""Show the locally generated credentials for the two primary demo accounts."""
import json
from app.seed import CREDS

if __name__ == '__main__':
    data = json.loads(CREDS.read_text())
    for email in ('admin@skyroute.test', 'traveler@skyroute.test'):
        print(f'{email}: {data[email]}')

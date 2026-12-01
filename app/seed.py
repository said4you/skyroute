"""Insert demo data once, without modifying existing records."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select, func
from app.database import SessionLocal
from app.models import Airline, Airport, Flight

def seed():
    with SessionLocal.begin() as db:
        if db.scalar(select(func.count()).select_from(Airline)) or db.scalar(select(func.count()).select_from(Airport)) or db.scalar(select(func.count()).select_from(Flight)):
            return
        airlines = [Airline(name='Air Astana', code='KC'), Airline(name='Turkish Airlines', code='TK'), Airline(name='Lufthansa', code='LH')]
        airports = [Airport(name=n, city=c, country=country, iata_code=code, timezone=tz) for n,c,country,code,tz in [
            ('Almaty International Airport','Almaty','Kazakhstan','ALA','Asia/Almaty'),
            ('Nursultan Nazarbayev International Airport','Astana','Kazakhstan','NQZ','Asia/Almaty'),
            ('Istanbul Airport','Istanbul','Türkiye','IST','Europe/Istanbul'),
            ('Frankfurt Airport','Frankfurt','Germany','FRA','Europe/Berlin'),
            ('Dubai International Airport','Dubai','United Arab Emirates','DXB','Asia/Dubai'),
            ('Heathrow Airport','London','United Kingdom','LHR','Europe/London')]]
        db.add_all(airlines + airports)
        db.flush()
        start = datetime.now(timezone.utc).replace(hour=5, minute=0, second=0, microsecond=0) + timedelta(days=1)
        routes = [(0,2),(1,0),(2,0),(0,4),(3,5),(5,3),(1,2),(4,0),(0,3),(2,4),(3,0),(0,1)]
        for i, (a,b) in enumerate(routes):
            dep = start + timedelta(days=i % 7, hours=i % 5 * 2)
            db.add(Flight(airline_id=airlines[i % 3].id, departure_airport_id=airports[a].id, arrival_airport_id=airports[b].id, flight_number=f'{airlines[i % 3].code}{101+i}', departure_at=dep, arrival_at=dep + timedelta(hours=3 + i % 4), price=Decimal(90 + i * 23), currency='USD', capacity=40 + i * 5))

if __name__ == '__main__':
    seed()

from datetime import datetime, timezone

from database import SessionLocal, Base, engine
import orm_models
from tests.seed import seed

def seedDB():
    # Recreate the tables, in case the file still has an older schema
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db, datetime.now(timezone.utc))
        print("Done.")
    finally:
        db.close()

print("Warning! This script will clear the database where all of your data is saved.")
print("Do you still want to continue? Press Ctrl+C to cancel.")
try:
    input("Press Enter to continue...")
    seedDB()
except KeyboardInterrupt:
    print("\nScript canceled successfully.")

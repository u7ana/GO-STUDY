"""Run this once to initialize and seed the database."""
import database as db

if __name__ == "__main__":
    db.init_db()
    db.seed_db()
    print("Done. Open gostudy.db to inspect tables.")
